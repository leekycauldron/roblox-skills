--!nonstrict
-- PerfKit entry point: one command table shared by every way of driving the
-- kit (execute_luau, the host scripts, or a game's own debug tooling).
--
--   PerfKit.run("rendering", { top = 10 })            -- direct, any context
--   PerfKit.invoke("Server", "start", "profile", { seconds = 30 })  -- via host
--
-- The host scripts (host_server / host_client) call PerfKit.serve(), which
-- exposes the commands through a BindableFunction so that long measurements
-- run inside the game's own script context and survive across separate
-- execute_luau calls.

local HttpService = game:GetService("HttpService")
local RunService = game:GetService("RunService")

local PerfKit = {}
PerfKit.VERSION = "1.0.0"

local function mod(name: string)
	return require(script.Parent:WaitForChild(name))
end

local profilers = {}
local taps = {}

local commands = {}
PerfKit.commands = commands

commands["version"] = function()
	return { version = PerfKit.VERSION, context = mod("Util").contextName(), isStudio = RunService:IsStudio() }
end

-- Profiling --------------------------------------------------------------
commands["profile"] = function(args)
	local Profiler = mod("RuntimeProfiler")
	local p = Profiler.new(args)
	p:start()
	task.wait(args.seconds or 10)
	local report = p:stop()
	if args.samples then
		report.frameSamplesMs = p:frameSamples(args.samples)
	end
	return report
end

commands["profile.start"] = function(args)
	local Profiler = mod("RuntimeProfiler")
	local label = args.label or "default"
	if profilers[label] then
		profilers[label]:stop()
	end
	local p = Profiler.new(args)
	profilers[label] = p
	p:start()
	return { started = label }
end

commands["profile.mark"] = function(args)
	local p = profilers[args.label or "default"]
	if not p then
		error("no running profile with that label")
	end
	p:mark(args.name or "mark")
	return { marked = args.name or "mark" }
end

commands["profile.stop"] = function(args)
	local label = args.label or "default"
	local p = profilers[label]
	if not p then
		error("no running profile with label " .. label)
	end
	profilers[label] = nil
	local report = p:stop()
	if args.samples then
		report.frameSamplesMs = p:frameSamples(args.samples)
	end
	return report
end

commands["scopes"] = function(args)
	local Profiler = mod("RuntimeProfiler")
	local report = Profiler.scopeReport()
	if args.reset then
		Profiler.resetScopes()
	end
	return { scopes = report }
end

-- Static / runtime audits --------------------------------------------------
commands["game_profile"] = function(args)
	return mod("GameProfile").run(args)
end
commands["instances"] = function(args)
	return mod("InstanceAudit").run(args)
end
commands["rendering"] = function(args)
	return mod("RenderingAudit").run(args)
end
commands["physics"] = function(args)
	return mod("PhysicsAudit").run(args)
end
commands["npc"] = function(args)
	return mod("NpcAudit").run(args)
end
commands["ui"] = function(args)
	return mod("UiAudit").run(args)
end
commands["streaming"] = function(args)
	return mod("StreamingAudit").run(args)
end

commands["audit"] = function(args)
	local out = { schema = "perfkit.audit/1", context = mod("Util").contextName(), sections = {} }
	for _, name in args.sections or { "game_profile", "instances", "rendering", "physics", "npc", "ui", "streaming", "network.census" } do
		local ok, result = pcall(commands[name], args)
		out.sections[name] = if ok then result else { error = tostring(result) }
		task.wait()
	end
	return out
end

-- Studio's SceneAnalysisService (measured triangles/draw calls per pass,
-- per-script Luau memory, unparented instances, animation/audio memory).
-- Play mode only; each query is guarded because availability varies.
commands["scene"] = function(args)
	local sas = game:GetService("SceneAnalysisService")
	local out = { schema = "perfkit.scene/1", context = mod("Util").contextName(), queries = {}, provenance = "measured" }
	local wanted = args.queries
		or { "InstanceComposition", "TriangleComposition", "ScriptMemory", "UnparentedInstances", "AnimationMemory", "AudioMemory" }
	for _, name in wanted do
		local ok, result = pcall(function()
			return (sas :: any)["Get" .. name .. "Async"](sas)
		end)
		out.queries[name] = if ok then result else { error = tostring(result) }
	end
	return out
end

-- Memory -------------------------------------------------------------------
commands["memory.snapshot"] = function(args)
	return mod("MemoryAudit").snapshot(args)
end
commands["memory.watch"] = function(args)
	return mod("MemoryAudit").watchSeries(args)
end
commands["memory.cycles"] = function(args)
	return mod("MemoryAudit").runCycles(args)
end
commands["tracker.report"] = function(args)
	return mod("ConnectionTracker").report(args)
end

-- Network ------------------------------------------------------------------
commands["network.census"] = function(args)
	return mod("NetworkAudit").census(args)
end
commands["network.tap.start"] = function(args)
	local label = args.label or "default"
	if taps[label] then
		taps[label]:stop()
	end
	taps[label] = mod("NetworkAudit").startTap(args)
	return { started = label }
end
commands["network.tap.stop"] = function(args)
	local label = args.label or "default"
	local tap = taps[label]
	if not tap then
		error("no running network tap with label " .. label)
	end
	taps[label] = nil
	return tap:stop()
end
commands["network.tap"] = function(args)
	local tap = mod("NetworkAudit").startTap(args)
	task.wait(args.seconds or 10)
	return tap:stop()
end

-- Workloads ----------------------------------------------------------------
commands["stress"] = function(args)
	return mod("StressTest").run(args)
end
commands["stress.cleanup"] = function()
	return mod("StressTest").cleanup()
end
commands["benchmark"] = function(args)
	return mod("BenchmarkRunner").run(args)
end

-- Self-tests (present only when the kit was installed with tests).
commands["selftest"] = function(args)
	local tests = script.Parent:FindFirstChild("PerfKitTests")
	if not tests then
		error("PerfKitTests is not installed: install the bundle with ?runtime=1&tests=1")
	end
	return require(tests).run(args)
end

function PerfKit.run(name: string, args: any?): any
	local fn = commands[name]
	if not fn then
		local names = {}
		for k in commands do
			table.insert(names, k)
		end
		table.sort(names)
		error(string.format("unknown PerfKit command %q. Available: %s", tostring(name), table.concat(names, ", ")))
	end
	return fn(args or {})
end

-- JSON cannot carry NaN/inf; replace them so one bad stat does not lose a run.
local function sanitize(value: any, depth: number): any
	local t = type(value)
	if t == "number" then
		if value ~= value or value == math.huge or value == -math.huge then
			return nil
		end
		return value
	elseif t == "table" then
		if depth > 24 then
			return "(too deep)"
		end
		local out = {}
		for k, v in value do
			out[k] = sanitize(v, depth + 1)
		end
		return out
	elseif t == "string" or t == "boolean" or t == "nil" then
		return value
	end
	return tostring(value)
end

function PerfKit.encode(value: any): string
	return HttpService:JSONEncode(sanitize(value, 0))
end

function PerfKit.runJson(name: string, args: any?): string
	return PerfKit.encode(PerfKit.run(name, args))
end

-- Getting results out of a playtest -------------------------------------------
-- During a playtest execute_luau cannot reach the bridge (HTTP is only allowed
-- from the Edit datamodel), and returning a large JSON string costs the agent
-- tokens. PerfKit.log prints the JSON to the Studio log in marked chunks;
-- scripts/collect_results.py reassembles it into perf-out/<name>.json.
local LOG_CHUNK = 700 -- Studio truncates long log lines

function PerfKit.log(name: string, json: string): string
	local id = string.format("%06x%03d", math.floor(os.clock() * 1000) % 0xFFFFFF, math.random(0, 999))
	local total = math.max(1, math.ceil(#json / LOG_CHUNK))
	for i = 1, total do
		print(string.format("@@PERFKIT %s %s %d/%d %s", name, id, i, total, string.sub(json, (i - 1) * LOG_CHUNK + 1, i * LOG_CHUNK)))
		if i % 40 == 0 then
			task.wait()
		end
	end
	return string.format("logged %s (%d bytes, %d lines, id %s)", name, #json, total, id)
end

-- Run a command on a host and log the result: one call from execute_luau.
--   PerfKit.runAndLog("Server", "bench_server", "benchmark", { ... })
function PerfKit.runAndLog(context: string, name: string, command: string, args: any?): string
	local json = PerfKit.invoke(context, "run", command, args or {})
	return PerfKit.log(name, json)
end

-- Log a finished job started earlier with invoke(context, "start", ...).
function PerfKit.collect(context: string, jobId: string, name: string): string
	local json = PerfKit.invoke(context, "poll", jobId)
	if string.find(json, '"status":"done"', 1, true) then
		return PerfKit.log(name, json)
	end
	return json
end

-- Job host -------------------------------------------------------------------
local jobs = {}
local nextJob = 0

local function startJob(name: string, args: any): string
	nextJob += 1
	local id = string.format("job%d", nextJob)
	local job = { id = id, name = name, status = "running", startedAt = os.clock() }
	jobs[id] = job
	task.spawn(function()
		local ok, result = xpcall(function()
			return PerfKit.run(name, args)
		end, function(err)
			return tostring(err) .. "\n" .. debug.traceback()
		end)
		job.elapsedS = os.clock() - job.startedAt
		if ok then
			local okEncode, encoded = pcall(PerfKit.encode, result)
			if okEncode then
				job.status = "done"
				job.json = encoded
			else
				job.status = "error"
				job.error = "could not encode result: " .. tostring(encoded)
			end
		else
			job.status = "error"
			job.error = result
		end
	end)
	return id
end

local function handle(action: string, a: any, b: any): any
	if action == "run" then
		return PerfKit.runJson(a, b)
	elseif action == "start" then
		return startJob(a, b or {})
	elseif action == "poll" then
		local job = jobs[a]
		if not job then
			return PerfKit.encode({ status = "unknown" })
		end
		if job.status == "running" then
			return PerfKit.encode({ status = "running", name = job.name, elapsedS = os.clock() - job.startedAt })
		end
		jobs[a] = nil
		if job.status == "error" then
			return PerfKit.encode({ status = "error", name = job.name, error = job.error })
		end
		-- Splice the already-encoded result in to avoid a decode/encode round trip.
		return string.format('{"status":"done","name":%q,"elapsedS":%.3f,"result":%s}', job.name, job.elapsedS, job.json)
	elseif action == "post" then
		-- Optional: have the server host POST a finished job straight to the
		-- bridge. Works only when the place has HttpService.HttpEnabled = true;
		-- otherwise poll and save the returned JSON instead.
		local job = jobs[a]
		if not job or job.status ~= "done" then
			return PerfKit.encode({ status = if job then job.status else "unknown" })
		end
		local ok, response = pcall(HttpService.PostAsync, HttpService, b, job.json)
		if ok then
			jobs[a] = nil
		end
		return PerfKit.encode({ status = if ok then "posted" else "post-failed", response = tostring(response), bytes = #job.json })
	elseif action == "jobs" then
		local list = {}
		for id, job in jobs do
			table.insert(list, { id = id, name = job.name, status = job.status })
		end
		return PerfKit.encode(list)
	end
	error("unknown host action " .. tostring(action))
end

local function bindableName(context: string): string
	return "__PerfKitCmd_" .. context
end

-- Called by the host scripts. `context` is "Server" or "Client".
function PerfKit.serve(context: string)
	local kit = script.Parent
	local existing = kit:FindFirstChild(bindableName(context))
	if existing then
		existing:Destroy()
	end
	local fn = Instance.new("BindableFunction")
	fn.Name = bindableName(context)
	fn.OnInvoke = function(action, a, b)
		local ok, result = pcall(handle, action, a, b)
		if ok then
			return result
		end
		return PerfKit.encode({ status = "error", error = tostring(result) })
	end
	fn.Parent = kit
	if context == "Client" then
		pcall(function()
			mod("StressTest").listen()
		end)
	end
	return fn
end

-- Used from execute_luau: PerfKit.invoke("Server", "start", "profile", {...}).
function PerfKit.invoke(context: string, action: string, a: any, b: any): any
	local fn = script.Parent:FindFirstChild(bindableName(context))
	if not fn then
		error(
			string.format(
				"PerfKit %s host is not running. Install the kit in Edit mode before starting the playtest.",
				context
			)
		)
	end
	return fn:Invoke(action, a, b)
end

return PerfKit
