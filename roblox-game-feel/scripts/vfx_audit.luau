--[[ vfx_audit: particle and effect load, and effect churn during play.
Datamodel: Edit for the static part; Client during a playtest adds the runtime part.
Read-only.

Static: every ParticleEmitter's steady-state particle estimate (Rate times the
longest Lifetime), emitters above the documented per-emitter caps, long-lived
particles, Highlight count, shadow-casting lights.
Runtime (Client): how many emitters are switched on at once and how many effect
instances are created per second over CONFIG.duration seconds. Trigger the
heaviest moments (abilities, explosions, many players) while it samples.

Whether effects are readable, team-coded and well timed is a visual judgement:
capture screenshots or video and use references/vfx-design.md.
]]
local CONFIG = {
	print = false,
	duration = 8, -- runtime sampling window (Client only)
	steadyParticlesMinor = 4000,
	steadyParticlesMajor = 8000,
}

--#region prelude
-- Shared helpers. Source of truth: scripts/_prelude.luau. Copied into every
-- tool by scripts/sync_embeds.py; edit it there, never in a tool file.
local HttpService = game:GetService("HttpService")
local RunService = game:GetService("RunService")
local GF = {}

-- When the tool is loaded through the bridge (loadstring(source)(overrides)),
-- the table passed in overrides CONFIG. Pasted directly, there is nothing to apply.
local OVERRIDES = ...
if type(OVERRIDES) == "table" then
	for key, value in OVERRIDES do
		CONFIG[key] = value
	end
end

function GF.round(n, places)
	if type(n) ~= "number" or n ~= n or n == math.huge or n == -math.huge then
		return nil
	end
	local m = 10 ^ (places or 2)
	return math.floor(n * m + 0.5) / m
end

-- n, min, max, mean, median, p95, p99, stdev of a list of numbers (nil when empty).
function GF.stats(values)
	local n = #values
	if n == 0 then
		return nil
	end
	local sorted = table.clone(values)
	table.sort(sorted)
	local sum = 0
	for _, v in sorted do
		sum += v
	end
	local mean = sum / n
	local var = 0
	for _, v in sorted do
		var += (v - mean) ^ 2
	end
	local function pct(p)
		local k = (n - 1) * p + 1
		local lo = math.floor(k)
		local hi = math.min(n, lo + 1)
		return sorted[lo] + (sorted[hi] - sorted[lo]) * (k - lo)
	end
	return { n = n, min = sorted[1], max = sorted[n], mean = mean, median = pct(0.5), p95 = pct(0.95), p99 = pct(0.99), stdev = math.sqrt(var / n) }
end

function GF.median(values)
	local s = GF.stats(values)
	return s and s.median or nil
end

-- Evenly thin two parallel lists to at most maxPoints, rounded for transport.
function GF.downsample(xs, ys, maxPoints)
	local n = math.min(#xs, #ys)
	local ox, oy = {}, {}
	if n == 0 then
		return ox, oy
	end
	local step = math.max(1, n / maxPoints)
	local i = 1
	while math.floor(i + 0.5) <= n do
		local k = math.floor(i + 0.5)
		table.insert(ox, GF.round(xs[k], 3) or 0)
		table.insert(oy, GF.round(ys[k], 3) or 0)
		i += step
	end
	return ox, oy
end

function GF.datamodel()
	if not RunService:IsRunning() then
		return "Edit"
	end
	return RunService:IsClient() and "Client" or "Server"
end

function GF.path(inst)
	local ok, name = pcall(function()
		return inst:GetFullName()
	end)
	return ok and name or "?"
end

function GF.get(inst, property)
	local ok, value = pcall(function()
		return inst[property]
	end)
	if ok then
		return value
	end
	return nil
end

-- Script source, or nil when this context is not allowed to read it.
function GF.source(inst)
	local src = GF.get(inst, "Source")
	if type(src) == "string" and src ~= "" then
		return src
	end
	local ok, edited = pcall(function()
		return game:GetService("ScriptEditorService"):GetEditorSource(inst)
	end)
	if ok and type(edited) == "string" and edited ~= "" then
		return edited
	end
	return nil
end

GF.ROOTS = { "Workspace", "ReplicatedFirst", "ReplicatedStorage", "ServerScriptService", "ServerStorage", "StarterGui", "StarterPack", "StarterPlayer", "SoundService", "Lighting" }

-- Visit every descendant of the named services, yielding now and then so a
-- large place does not freeze Studio.
function GF.each(rootNames, fn)
	local count = 0
	for _, name in rootNames do
		local ok, service = pcall(function()
			return game:GetService(name)
		end)
		if ok and service then
			for _, inst in service:GetDescendants() do
				count += 1
				if count % 5000 == 0 then
					task.wait()
				end
				fn(inst, name)
			end
		end
	end
	return count
end

-- Result builder. Every tool returns R.finish(): one JSON string shaped like
-- 'tool_result' in schemas/audit_results.json.
function GF.new(tool, mode, config)
	local result = { tool = tool, version = 1, ok = true, datamodel = GF.datamodel(), mode = mode, config = config, metrics = {}, info = {}, findings = {}, series = {}, limitations = {} }
	local R = { result = result }
	function R.metric(key, value, places)
		if type(value) == "number" then
			value = GF.round(value, places or 2)
		end
		result.metrics[key] = value
	end
	function R.info(key, value)
		result.info[key] = value
	end
	function R.finding(f)
		f.confidence = f.confidence or "medium"
		f.basis = f.basis or "measured"
		table.insert(result.findings, f)
	end
	function R.line(name, title, xlabel, ylabel, xs, ys)
		local dx, dy = GF.downsample(xs, ys, 90)
		if #dx > 1 then
			result.series[name] = { kind = "line", title = title, xlabel = xlabel, ylabel = ylabel, x = dx, y = dy }
		end
	end
	function R.hist(name, title, xlabel, values)
		local out = {}
		local step = math.max(1, #values / 300)
		local i = 1
		while math.floor(i + 0.5) <= #values do
			table.insert(out, GF.round(values[math.floor(i + 0.5)], 2) or 0)
			i += step
		end
		if #out > 1 then
			result.series[name] = { kind = "hist", title = title, xlabel = xlabel, values = out }
		end
	end
	function R.timeline(name, title, xlabel, events)
		local out = {}
		for i = 1, math.min(#events, 160) do
			local e = events[i]
			table.insert(out, { t = GF.round(e.t, 3), t2 = e.t2 and GF.round(e.t2, 3) or nil, lane = e.lane, label = e.label })
		end
		if #out > 0 then
			result.series[name] = { kind = "timeline", title = title, xlabel = xlabel, events = out }
		end
	end
	function R.limit(text)
		table.insert(result.limitations, text)
	end
	function R.fail(message)
		result.ok = false
		result.error = message
	end
	function R.finish()
		local ok, json = pcall(function()
			return HttpService:JSONEncode(result)
		end)
		if not ok then
			json = HttpService:JSONEncode({ tool = tool, version = 1, ok = false, error = "could not encode result: " .. tostring(json), metrics = {}, findings = {} })
		end
		if config and config.print then
			print("GAMEFEEL_RESULT " .. json)
		end
		return json
	end
	-- Guard: returns true when the tool may continue in this datamodel.
	function R.requires(...)
		local here = result.datamodel
		for _, wanted in { ... } do
			if wanted == here then
				return true
			end
		end
		R.fail(tool .. " must run in the " .. table.concat({ ... }, " or ") .. " datamodel (start a playtest first); this call ran in " .. here .. ".")
		return false
	end
	return R
end

-- Local player's character once it is fully spawned: character, humanoid, root, player.
function GF.character(timeout)
	local player = game:GetService("Players").LocalPlayer
	if not player then
		return nil
	end
	local started = os.clock()
	while true do
		local character = player.Character
		if character and character.Parent then
			local humanoid = character:FindFirstChildOfClass("Humanoid")
			local root = character:FindFirstChild("HumanoidRootPart")
			if humanoid and root and humanoid.Health > 0 then
				return character, humanoid, root, player
			end
		end
		if os.clock() - started > (timeout or 10) then
			return nil
		end
		task.wait(0.1)
	end
end

-- Recorder lifecycle shared by the tools that observe play over time.
--   action "run":   record for config.duration seconds, then return the result.
--   action "start": begin recording and return at once; play, then call again with
--   action "stop":  to end the recording and get the result.
-- Recording state lives in a BindableFunction inside the running playtest, so
-- nothing is written to the place file.
function GF.record(tool, config, begin)
	local store = game:GetService("ReplicatedStorage")
	local key = "__GameFeel_" .. tool
	local existing = store:FindFirstChild(key)
	local function plain(tbl)
		return HttpService:JSONEncode(tbl)
	end
	if GF.datamodel() == "Edit" then
		return plain({ tool = tool, version = 1, ok = false, error = tool .. " records live play; start a playtest and run it in the Client or Server datamodel.", metrics = {}, findings = {} })
	end
	if config.action == "stop" then
		if not existing then
			return plain({ tool = tool, version = 1, ok = false, error = "no recording in progress; call with action = 'start' first.", metrics = {}, findings = {} })
		end
		local ok, json = pcall(function()
			return existing:Invoke()
		end)
		existing:Destroy()
		if ok then
			return json
		end
		return plain({ tool = tool, version = 1, ok = false, error = "recording failed: " .. tostring(json), metrics = {}, findings = {} })
	end
	if existing then
		pcall(function()
			existing:Invoke()
		end)
		existing:Destroy()
	end
	local finish = begin()
	if type(finish) ~= "function" then
		return finish -- begin() already produced a failure result
	end
	if config.action == "start" then
		local fn = Instance.new("BindableFunction")
		fn.Name = key
		fn.OnInvoke = finish
		fn.Parent = store
		return plain({ tool = tool, version = 1, ok = true, started = true, note = "recording; call again with action = 'stop' to collect the result", metrics = {}, findings = {} })
	end
	task.wait(config.duration or 10)
	return finish()
end
--#endregion

local R = GF.new("vfx_audit", GF.datamodel() == "Client" and "static+runtime" or "static", CONFIG)

local emitters = {}
local counts = { ParticleEmitter = 0, Beam = 0, Trail = 0, Highlight = 0, Light = 0, ShadowLight = 0, Explosion = 0, Fire = 0, Smoke = 0, Sparkles = 0 }
local overCap, overMobileCap, longLived, enabledHighlights = {}, 0, {}, 0
local steady, enabledEmitters = 0, 0
local scanRoots = GF.datamodel() == "Edit" and GF.ROOTS or { "Workspace", "ReplicatedStorage", "ReplicatedFirst", "Lighting" }
GF.each(scanRoots, function(inst, rootName)
	local class = inst.ClassName
	if class == "ParticleEmitter" then
		counts.ParticleEmitter += 1
		local estimate = inst.Rate * inst.Lifetime.Max
		table.insert(emitters, { inst = inst, estimate = estimate, live = rootName == "Workspace" })
		if inst.Enabled and rootName == "Workspace" then
			steady += estimate
			enabledEmitters += 1
		end
		if inst.Rate > 400 then
			table.insert(overCap, GF.path(inst) .. " (" .. math.floor(inst.Rate) .. "/s)")
		elseif inst.Rate > 100 then
			overMobileCap += 1
		end
		if inst.Lifetime.Max > 10 and inst.Rate > 5 then
			table.insert(longLived, GF.path(inst))
		end
	elseif counts[class] ~= nil then
		counts[class] += 1
		if class == "Highlight" and inst.Enabled and rootName == "Workspace" then
			enabledHighlights += 1
		end
	elseif inst:IsA("Light") then
		counts.Light += 1
		if inst.Shadows and inst.Enabled then
			counts.ShadowLight += 1
		end
	end
end)

table.sort(emitters, function(a, b)
	return a.estimate > b.estimate
end)
local heaviest = {}
for index = 1, math.min(10, #emitters) do
	local e = emitters[index]
	table.insert(heaviest, { path = GF.path(e.inst), rate = GF.round(e.inst.Rate, 1), lifetime_max = GF.round(e.inst.Lifetime.Max, 2), steady_particles = math.floor(e.estimate), enabled = e.inst.Enabled })
end
R.info("heaviest_emitters", heaviest)
R.info("counts", counts)
R.metric("emitters_total", counts.ParticleEmitter)
R.metric("emitters_enabled_in_workspace", enabledEmitters)
R.metric("particles_steady_estimate", steady, 0)
R.metric("emitters_over_400_per_s", #overCap)
R.metric("emitters_over_100_per_s", overMobileCap + #overCap)
R.metric("highlights_enabled", enabledHighlights)
R.metric("shadow_casting_lights", counts.ShadowLight)
R.metric("beams", counts.Beam)
R.metric("trails", counts.Trail)

if steady > CONFIG.steadyParticlesMinor then
	R.finding({
		id = "PARTICLES_EXCESSIVE",
		category = "visual",
		severity = steady > CONFIG.steadyParticlesMajor and "major" or "minor",
		basis = "static",
		confidence = "medium",
		title = string.format("About %d particles alive at all times from always-on emitters", steady),
		detail = "Always-on emitters set the floor that every gameplay effect is added to. A high floor costs fill rate on phones and buries the effects that carry information.",
		evidence = heaviest[1] and string.format("heaviest: %s (%d particles)", heaviest[1].path, heaviest[1].steady_particles) or "",
		system = heaviest[1] and heaviest[1].path or nil,
		fix = "Cut Rate or Lifetime on the heaviest ambient emitters (info.heaviest_emitters), disable distant ones, and scale Rate by quality level.",
		effort = "M",
	})
end
if #overCap > 0 then
	R.finding({
		id = "EMITTER_RATE_OVER_CAP",
		category = "visual",
		severity = "minor",
		basis = "static",
		confidence = "high",
		title = #overCap .. " emitter(s) set above 400 particles per second",
		detail = "Roblox documents a per-emitter ceiling of 400 particles per second (100 on mobile), so the extra rate is never drawn and the effect looks different across devices.",
		evidence = table.concat(overCap, "; ", 1, math.min(#overCap, 5)),
		fix = "Use fewer, larger particles, or a flipbook texture, to get the same density under the cap. Design to 100 per second for mobile-first games.",
		effort = "S",
	})
end
if enabledHighlights > 31 then
	R.finding({
		id = "HIGHLIGHT_LIMIT",
		category = "visual",
		severity = "major",
		basis = "static",
		confidence = "medium",
		title = enabledHighlights .. " Highlights enabled; only 31 render at once",
		detail = "Beyond the limit, which Highlights appear is not under the game's control, so an outline that carries gameplay meaning (enemy, objective) can vanish.",
		evidence = enabledHighlights .. " enabled Highlight instances in Workspace",
		fix = "Reserve Highlights for the few things that need them at any moment and toggle them by distance or relevance.",
		effort = "M",
	})
end
if #longLived > 0 then
	R.finding({
		id = "PARTICLES_LONG_LIVED",
		category = "visual",
		severity = "info",
		basis = "static",
		title = #longLived .. " emitter(s) with particles living over 10 seconds",
		evidence = table.concat(longLived, "; ", 1, math.min(#longLived, 5)),
		fix = "Confirm these are ambient effects on purpose; long lifetimes multiply particle counts.",
	})
end

if GF.datamodel() == "Client" then
	local FX = { ParticleEmitter = true, Beam = true, Trail = true, Highlight = true, Explosion = true, PointLight = true, SpotLight = true, SurfaceLight = true, BillboardGui = true, Sound = true, Attachment = true }
	local created, createdByClass = 0, {}
	local connection = workspace.DescendantAdded:Connect(function(inst)
		if FX[inst.ClassName] then
			created += 1
			createdByClass[inst.ClassName] = (createdByClass[inst.ClassName] or 0) + 1
		end
	end)
	local live = {}
	for index, inst in workspace:GetDescendants() do
		if index % 5000 == 0 then
			task.wait()
		end
		if inst:IsA("ParticleEmitter") then
			table.insert(live, inst)
		end
	end
	local added = workspace.DescendantAdded:Connect(function(inst)
		if inst:IsA("ParticleEmitter") and #live < 20000 then
			table.insert(live, inst)
		end
	end)
	local xs, ys, peakEnabled, peakParticles = {}, {}, 0, 0
	local started = os.clock()
	while os.clock() - started < CONFIG.duration do
		local enabled, particles = 0, 0
		for _, emitter in live do
			if emitter.Parent and emitter.Enabled and emitter:IsDescendantOf(workspace) then
				enabled += 1
				particles += emitter.Rate * emitter.Lifetime.Max
			end
		end
		peakEnabled = math.max(peakEnabled, enabled)
		peakParticles = math.max(peakParticles, particles)
		table.insert(xs, os.clock() - started)
		table.insert(ys, particles)
		task.wait(0.2)
	end
	connection:Disconnect()
	added:Disconnect()
	local perSecond = created / CONFIG.duration
	R.metric("emitters_enabled_peak", peakEnabled)
	R.metric("particles_estimate_peak", peakParticles, 0)
	R.metric("fx_instances_created_per_s", perSecond, 1)
	R.info("fx_created_by_class", createdByClass)
	R.line("particles", "Estimated live particles from enabled emitters", "seconds", "particles", xs, ys)
	if perSecond > 30 then
		R.finding({
			id = "FX_INSTANCE_CHURN",
			category = "performance",
			severity = perSecond > 100 and "major" or "minor",
			title = string.format("%.0f effect instances created per second", perSecond),
			detail = "Effects are being built from new instances as they fire. Creation, replication (if server-made) and later destruction all cost frame time, in bursts, exactly when the screen is busiest.",
			evidence = string.format("%d instances in %.0f s", created, CONFIG.duration),
			fix = "Pool effects and reuse them (see modules/EffectPool.luau); trigger bursts with Emit() on pooled emitters.",
			effort = "M",
		})
	end
	R.limit("Runtime particle figures are estimates from Rate and Lifetime of enabled emitters; bursts fired with Emit() are not counted.")
else
	R.limit("Static pass only: concurrent effects and effect churn need a run in the Client datamodel during play.")
end
R.limit("Readability, colour coding of friendly and enemy effects, telegraph clarity and flashing are not measured; review captures against references/vfx-design.md.")
return R.finish()
