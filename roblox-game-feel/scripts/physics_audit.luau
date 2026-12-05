--[[ physics_audit: stability of simulated objects.
Datamodel: Edit for the static part; Server (preferred) or Client during a playtest
adds the runtime part. Read-only.

Static: how much of the world is simulated, thin unanchored parts that can
tunnel, constraint counts, stepping method.
Runtime: follows unanchored assemblies for CONFIG.duration seconds and reports
flings (sudden extreme speed), jitter (objects that never settle), how much is
awake, and on the server who owns what and whether ownership keeps changing.

Trigger the interactions that matter while it samples: throw, push, destroy,
collect, drive. Run it on the Server to see network ownership.
]]
local CONFIG = {
	print = false,
	duration = 8,
	flingSpeed = 250, -- studs per second treated as a fling
	maxAssemblies = 1500,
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

local here = GF.datamodel()
local R = GF.new("physics_audit", here == "Edit" and "static" or "static+runtime", CONFIG)

local parts, unanchored, thin, constraints = 0, 0, {}, 0
local roots = {}
GF.each({ "Workspace" }, function(inst)
	if inst:IsA("BasePart") then
		parts += 1
		if not inst.Anchored then
			unanchored += 1
			local size = inst.Size
			if inst.CanCollide and math.min(size.X, size.Y, size.Z) < 0.2 and #thin < 8 then
				table.insert(thin, GF.path(inst))
			end
			if here ~= "Edit" and #roots < CONFIG.maxAssemblies and inst.AssemblyRootPart == inst then
				table.insert(roots, inst)
			end
		end
	elseif inst:IsA("Constraint") then
		constraints += 1
	end
end)
R.metric("parts_total", parts)
R.metric("unanchored_parts", unanchored)
R.metric("constraints", constraints)
local stepping = GF.get(workspace, "PhysicsSteppingMethod")
R.metric("physics_stepping_method", stepping and stepping.Name or nil)
R.metric("gravity", workspace.Gravity)
if #thin > 0 then
	R.finding({
		id = "THIN_SIMULATED_PARTS",
		category = "physics",
		severity = "info",
		basis = "static",
		title = "Unanchored collidable parts thinner than 0.2 studs",
		detail = "Very thin simulated parts tunnel through surfaces at speed and are a common source of objects falling through floors.",
		evidence = table.concat(thin, "; "),
		fix = "Thicken the collision shape (an invisible collider welded to a thin visual part) if these are thrown or dropped.",
	})
end

if here == "Edit" then
	R.limit("Static pass only: flings, jitter and network ownership need a run during a playtest (Server datamodel preferred).")
	return R.finish()
end

local Players = game:GetService("Players")
local characterRoots = {}
for _, player in Players:GetPlayers() do
	local root = player.Character and player.Character:FindFirstChild("HumanoidRootPart")
	if root then
		characterRoots[root] = true
	end
end

local track = {}
for _, part in roots do
	track[part] = { start = part.Position, last = part.AssemblyLinearVelocity.Magnitude, path = 0, awake = 0, samples = 0, owner = nil, ownerChanges = 0 }
end
local flings, flingPaths, characterFlings = 0, {}, 0
local awakeSeries, times = {}, {}
local started = os.clock()
local isServer = here == "Server"
while os.clock() - started < CONFIG.duration do
	local awake = 0
	for part, state in track do
		if part.Parent then
			local velocity = part.AssemblyLinearVelocity
			local speed = velocity.Magnitude
			state.samples += 1
			if speed > 0.05 or part.AssemblyAngularVelocity.Magnitude > 0.05 then
				awake += 1
				state.awake += 1
				state.path += speed * 0.1
			end
			if speed > CONFIG.flingSpeed and state.last <= CONFIG.flingSpeed then
				flings += 1
				if characterRoots[part] then
					characterFlings += 1
				end
				if #flingPaths < 8 then
					table.insert(flingPaths, string.format("%s (%.0f studs/s)", GF.path(part), speed))
				end
			end
			state.last = speed
			if isServer then
				local ok, owner = pcall(function()
					return part:GetNetworkOwner()
				end)
				if ok then
					local key = owner and "player" .. owner.UserId or "server"
					if state.owner and state.owner ~= key then
						state.ownerChanges += 1
					end
					state.owner = key
				end
			end
		end
	end
	table.insert(times, os.clock() - started)
	table.insert(awakeSeries, awake)
	task.wait(0.1)
end

-- Jitter: awake for most of the window yet ended almost where it started.
local jitter, jitterPaths, flapping, clientOwned, owned = 0, {}, 0, 0, 0
for part, state in track do
	if part.Parent and state.samples > 10 and not characterRoots[part] then
		local displacement = (part.Position - state.start).Magnitude
		if state.awake / state.samples > 0.8 and displacement < 0.5 and state.path > 0.5 then
			jitter += 1
			if #jitterPaths < 8 then
				table.insert(jitterPaths, GF.path(part))
			end
		end
		if state.ownerChanges >= 3 then
			flapping += 1
		end
		if state.owner then
			owned += 1
			if state.owner ~= "server" then
				clientOwned += 1
			end
		end
	end
end
local awakeStats = GF.stats(awakeSeries)
R.metric("assemblies_tracked", #roots)
R.metric("awake_assemblies_avg", awakeStats and awakeStats.mean or 0, 0)
R.metric("awake_assemblies_peak", awakeStats and awakeStats.max or 0, 0)
R.metric("fling_events", flings)
R.metric("character_fling_events", characterFlings)
R.metric("jitter_parts", jitter)
if isServer and owned > 0 then
	R.metric("client_owned_pct", clientOwned / owned * 100, 0)
	R.metric("ownership_flapping_parts", flapping)
end
R.line("awake", "Awake (moving) assemblies", "seconds", "assemblies", times, awakeSeries)

if flings > 0 then
	R.finding({
		id = "PHYSICS_FLING",
		category = "physics",
		severity = "major",
		title = flings .. " fling event(s): objects jumped past " .. CONFIG.flingSpeed .. " studs per second",
		detail = "Sudden extreme velocity comes from parts spawned or moved inside each other, conflicting constraints, or very light parts pushed by heavy ones. Players read it as the game breaking.",
		evidence = table.concat(flingPaths, "; "),
		system = flingPaths[1],
		fix = "Spawn objects clear of other collision, set collision groups so held or attached objects do not collide with their holder, clamp launch velocity, and avoid CFrame-moving unanchored parts into geometry.",
		effort = "M",
	})
end
if jitter >= 3 then
	R.finding({
		id = "PHYSICS_JITTER",
		category = "physics",
		severity = "minor",
		title = jitter .. " object(s) never settle",
		detail = "They stayed awake for the whole sample while going nowhere: vibrating stacks, over-constrained assemblies, or scripts nudging them every frame. Besides looking wrong, awake parts cost simulation time for every player nearby.",
		evidence = table.concat(jitterPaths, "; "),
		system = jitterPaths[1],
		fix = "Anchor or weld what does not need to move, raise friction or damping, remove redundant constraints, and stop per-frame velocity writes on resting objects.",
		effort = "M",
	})
end
if flapping > 0 then
	R.finding({
		id = "NETWORK_OWNERSHIP_FLAPPING",
		category = "physics",
		severity = "minor",
		title = flapping .. " object(s) changed network owner three or more times in " .. CONFIG.duration .. " s",
		detail = "Each ownership change hands simulation to a different machine and shows as a hitch or snap. It happens to objects sitting between players under automatic ownership.",
		evidence = "automatic ownership handoff near multiple players",
		fix = "Call SetNetworkOwner explicitly: the interacting player while they hold or drive it, the server (nil) for anything gameplay-critical or contested.",
		effort = "S",
	})
end
if awakeStats and awakeStats.mean > 400 then
	R.finding({
		id = "PHYSICS_LOAD_HIGH",
		category = "performance",
		severity = "minor",
		title = string.format("About %.0f assemblies are simulating at once", awakeStats.mean),
		detail = "Large numbers of awake bodies cost server and client time and replication bandwidth.",
		evidence = string.format("mean %.0f, peak %.0f of %d tracked", awakeStats.mean, awakeStats.max, #roots),
		fix = "Anchor debris after it settles, replace purely visual motion with tweens or client-side effects, and despawn aggressively.",
		effort = "M",
	})
end

if not isServer then
	R.limit("Run on the Client: network ownership was not inspected, and only streamed-in parts were seen.")
end
if #roots >= CONFIG.maxAssemblies then
	R.limit("Only the first " .. CONFIG.maxAssemblies .. " assemblies were tracked.")
end
R.limit("Objects created after the scan started were not tracked. Sampling is every 0.1 s, so very brief spikes can be missed.")
R.limit("Frame-rate dependence is checked from code (source_scan FRAME_DEP_MOTION) and by repeating a run at a different frame cap, not here.")
return R.finish()
