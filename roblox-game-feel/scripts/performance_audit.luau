--[[ performance_audit: frame time, hitches, memory and scene load over a window.
Datamodel: Client (render frame time) or Server (heartbeat time), during a playtest.
Read-only. Run it while the thing you care about is happening (a fight, a big
effect, many players), and once idle for a baseline. An empty Studio session on
a development PC says little about a phone in a full server: say so in the report.
]]
local CONFIG = {
	print = false,
	duration = 8, -- seconds to sample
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

local R = GF.new("performance_audit", "sample", CONFIG)
if not R.requires("Client", "Server") then
	return R.finish()
end
local Stats = game:GetService("Stats")
local isClient = R.result.datamodel == "Client"
local signal = isClient and RunService.RenderStepped or RunService.Heartbeat

local times, frames = {}, {}
local started = os.clock()
local last = started
while os.clock() - started < CONFIG.duration do
	signal:Wait()
	local now = os.clock()
	table.insert(frames, (now - last) * 1000)
	table.insert(times, now - started)
	last = now
end

local s = GF.stats(frames)
if not s or s.n < 10 then
	R.fail("Too few frames sampled.")
	return R.finish()
end
local over33, over50 = 0, 0
for _, ms in frames do
	if ms > 33.4 then
		over33 += 1
	end
	if ms > 50 then
		over50 += 1
	end
end
R.metric("frames_sampled", s.n)
R.metric("frame_ms_p50", s.median)
R.metric("frame_ms_p95", s.p95)
R.metric("frame_ms_p99", s.p99)
R.metric("frame_ms_max", s.max)
R.metric("fps_avg", 1000 / s.mean, 1)
R.metric("hitches_over_33ms_pct", over33 / s.n * 100)
R.metric("hitches_over_50ms_pct", over50 / s.n * 100)
R.metric("players", #game:GetService("Players"):GetPlayers())

-- Engine counters. Property names are read defensively: any that this engine
-- version lacks are simply omitted.
local raw = {}
for _, name in { "FrameTime", "HeartbeatTime", "PhysicsStepTime", "RenderCPUFrameTime", "RenderGPUFrameTime", "DataSendKbps", "DataReceiveKbps", "PhysicsSendKbps", "PhysicsReceiveKbps", "InstanceCount", "PrimitivesCount", "MovingPrimitivesCount", "ContactsCount", "SceneDrawcallCount", "SceneTriangleCount" } do
	local value = GF.get(Stats, name)
	if type(value) == "number" then
		raw[name] = GF.round(value, 5)
	end
end
R.info("engine_stats_raw", raw)
R.metric("instance_count", raw.InstanceCount)
R.metric("moving_primitives", raw.MovingPrimitivesCount)
R.metric("contacts", raw.ContactsCount)
R.metric("drawcalls", raw.SceneDrawcallCount)
R.metric("triangles", raw.SceneTriangleCount)
R.metric("data_send_kbps", raw.DataSendKbps)
R.metric("data_receive_kbps", raw.DataReceiveKbps)

local okMemory, memory = pcall(function()
	return Stats:GetTotalMemoryUsageMb()
end)
if okMemory then
	R.metric("memory_mb", memory, 0)
end
local tags = {}
for _, name in { "Instances", "Signals", "LuaHeap", "Script", "PhysicsParts", "PhysicsCollision", "GraphicsParticles", "GraphicsTexture", "GraphicsMeshParts", "Sounds", "Animation", "Gui" } do
	local ok, mb = pcall(function()
		return Stats:GetMemoryUsageMbForTag(Enum.DeveloperMemoryTag[name])
	end)
	if ok and type(mb) == "number" then
		tags[name] = GF.round(mb, 1)
	end
end
R.info("memory_by_tag_mb", tags)

R.line("frame_time", (isClient and "Client render" or "Server heartbeat") .. " frame time", "seconds", "ms per frame", times, frames)
R.hist("frame_time_dist", "Frame time distribution", "ms per frame", frames)

if s.p99 > 33.4 and s.p99 > s.median * 3 then
	R.finding({
		id = "FRAME_TIME_SPIKES",
		category = "performance",
		severity = s.p99 > 66 and "major" or "minor",
		title = string.format("Frame-time spikes: p99 %.0f ms against a %.1f ms median", s.p99, s.median),
		detail = "Individual long frames interrupt input sampling and make hit feedback land late. Spikes that line up with effects or spawns usually come from instance creation, large Clone calls or garbage collection.",
		evidence = string.format("median %.1f ms, p95 %.1f ms, p99 %.1f ms, max %.1f ms over %d frames", s.median, s.p95, s.p99, s.max, s.n),
		fix = "Capture the MicroProfiler around a spike (Studio skill rbx-perf-profiling) to name the cause; pool effect instances and spread spawning across frames.",
		effort = "M",
	})
end
local inStudio = game:GetService("RunService"):IsStudio()
if inStudio and okMemory then
	R.limit("Total memory in a Studio playtest includes the Studio editor itself (several GB on an empty place), so it is reported but not judged. Use info.memory_by_tag_mb for relative comparisons and measure the total on a device.")
end
if isClient and okMemory and memory > 1300 and not inStudio then
	R.finding({
		id = "CLIENT_MEMORY_HIGH",
		category = "performance",
		severity = "minor",
		confidence = "low",
		title = string.format("Client memory is %.0f MB", memory),
		detail = "Low-memory phones are terminated well below this. Confirm on a target device.",
		evidence = string.format("Stats:GetTotalMemoryUsageMb() = %.0f", memory),
		fix = "Check memory on a target phone with the Developer Console; look at textures, meshes and sounds by tag (info.memory_by_tag_mb).",
		effort = "M",
	})
end

R.limit("Measured in a Studio playtest on a development machine with " .. #game:GetService("Players"):GetPlayers() .. " player(s). It does not represent target phones or a full server.")
if not isClient then
	R.limit("Server heartbeat only; client render time needs a run in the Client datamodel.")
end
return R.finish()
