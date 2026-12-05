--!nonstrict
-- Reproducible benchmark runs (schemas/benchmark_results.json).
--
--   BenchmarkRunner.run({
--       name = "combat-16p", trials = 3, warmupS = 5,
--       stages = { ...StressTest stages... },   -- or omit and set seconds = 30
--       build = "git:abc123", map = "Arena", device = "Studio, desktop",
--       graphicsQuality = "auto",
--   })
--
-- One call measures ONE context (server or client). For a full picture start
-- the same benchmark name on both hosts and give both files to
-- compare_benchmarks.py / generate_report.py.

local GuiService = game:GetService("GuiService")
local Players = game:GetService("Players")
local RunService = game:GetService("RunService")
local UserInputService = game:GetService("UserInputService")

local Util = require(script.Parent.Util)
local RuntimeProfiler = require(script.Parent.RuntimeProfiler)
local StressTest = require(script.Parent.StressTest)

local BenchmarkRunner = {}

local function environment(args)
	local isClient = RunService:IsClient()
	local env = {
		context = Util.contextName(),
		isStudio = RunService:IsStudio(),
		placeId = game.PlaceId,
		placeVersion = game.PlaceVersion,
		players = #Players:GetPlayers(),
		maxPlayers = Players.MaxPlayers,
		streamingEnabled = Util.safeGet(workspace, "StreamingEnabled"),
		kitVersion = "1.0.0",
		-- Supplied by whoever runs the benchmark; not verifiable from scripts.
		build = args.build,
		map = args.map,
		device = args.device,
		graphicsQuality = args.graphicsQuality,
		networkSimulation = args.networkSimulation,
		notes = args.notes,
	}
	if isClient then
		local okQ, q = pcall(function()
			return UserSettings():GetService("UserGameSettings").SavedQualityLevel.Name
		end)
		env.savedQualityLevel = if okQ then q else nil
		local cam = workspace.CurrentCamera
		if cam then
			env.viewport = { math.round(cam.ViewportSize.X), math.round(cam.ViewportSize.Y) }
		end
		env.input = {
			touch = UserInputService.TouchEnabled,
			keyboard = UserInputService.KeyboardEnabled,
			gamepad = UserInputService.GamepadEnabled,
			tenFoot = GuiService:IsTenFootInterface(),
		}
	end
	return env
end

local function confounders(env, args)
	local list = {}
	if env.isStudio then
		table.insert(list, "Studio playtest: client and server share one machine and process; Luau runs at optimization level 1 (live games use 2).")
		table.insert(list, "Studio device emulation changes viewport and input only; it does not emulate device CPU, GPU or memory.")
	end
	if not args.device then
		table.insert(list, "Hardware/device not recorded: pass `device` so runs can be matched.")
	end
	if env.context == "client" and env.savedQualityLevel == "Automatic" then
		table.insert(list, "Graphics quality is Automatic: the engine may change quality between runs. Fix the quality level for comparable results.")
	end
	if env.players <= 1 then
		table.insert(list, "Single player: per-player replication and character costs are not represented.")
	end
	for _, extra in args.confounders or {} do
		table.insert(list, extra)
	end
	return list
end

-- Flattens one stage profile into the metric names used for comparison.
local function metricsOf(profile)
	if not profile then
		return {}
	end
	local m = {
		fpsMean = profile.fps and profile.fps.mean,
		frameMedianMs = profile.frameTimeMs and profile.frameTimeMs.median,
		frameP95Ms = profile.frameTimeMs and profile.frameTimeMs.p95,
		frameP99Ms = profile.frameTimeMs and profile.frameTimeMs.p99,
		frameMaxMs = profile.frameTimeMs and profile.frameTimeMs.max,
		spikesOverBudget = profile.spikes and profile.spikes.overBudget,
		spikesOver50ms = profile.spikes and profile.spikes.over50ms,
		frames = profile.frames,
	}
	if profile.frames and profile.frames > 0 and profile.spikes then
		m.overBudgetPct = Util.round(profile.spikes.overBudget / profile.frames * 100, 2)
	end
	local stats = profile.stats or {}
	local function stat(name, key, field)
		local s = stats[name]
		if s then
			m[key] = s[field or "mean"]
		end
	end
	stat("HeartbeatTimeMs", "heartbeatTimeMs")
	stat("PhysicsStepTimeMs", "physicsStepMs")
	stat("RenderCPUFrameTimeMs", "renderCpuMs")
	stat("RenderGPUFrameTimeMs", "renderGpuMs")
	stat("DataSendKbps", "dataSendKbps")
	stat("DataReceiveKbps", "dataReceiveKbps")
	stat("PhysicsSendKbps", "physicsSendKbps")
	stat("PhysicsReceiveKbps", "physicsReceiveKbps")
	stat("InstanceCount", "instanceCount", "max")
	stat("MovingPrimitivesCount", "movingPrimitives", "max")
	stat("ContactsCount", "contacts", "max")
	stat("SceneDrawcallCount", "sceneDrawcalls")
	stat("SceneTriangleCount", "sceneTriangles")
	local mem = profile.memory or {}
	if mem.TotalMemoryMb then
		m.totalMemoryMb = mem.TotalMemoryMb.last
		m.totalMemoryGrowthMb = Util.round(mem.TotalMemoryMb.last - mem.TotalMemoryMb.first, 3)
	end
	if mem.LuaHeapKb then
		m.luaHeapKb = mem.LuaHeapKb.max
	end
	if profile.overhead then
		m.profilerOverheadPct = profile.overhead.pctOfFrameTime
	end
	return m
end

function BenchmarkRunner.run(args)
	args = args or {}
	if not RunService:IsRunning() then
		error("benchmarks need a running playtest")
	end
	local trials = math.max(1, args.trials or 3)
	local warmup = args.warmupS or 5
	local cooldown = args.cooldownS or 2
	local stageList = args.stages
	if not stageList then
		stageList = { { type = "idle", name = "observe", seconds = args.seconds or 30, rampS = 0 } }
	end

	-- detail = true keeps every trial's metrics and full profiles (large).
	-- The default output is compact: aggregates plus one line per trial stage.
	local detail = args.detail == true

	local env = environment(args)
	local out = {
		schema = "perfkit.benchmark/1",
		name = args.name or "benchmark",
		startedUtc = os.date("!%Y-%m-%dT%H:%M:%SZ"),
		environment = env,
		config = {
			trials = trials,
			warmupS = warmup,
			cooldownS = cooldown,
			budgetMs = args.budgetMs,
			stages = stageList,
			profiler = { statInterval = 0.5, frameSource = if env.context == "client" then "PreRender delta" else "Heartbeat delta" },
		},
		trials = {},
		confounders = confounders(env, args),
	}

	task.wait(warmup)
	for t = 1, trials do
		local result = StressTest.run({
			stages = stageList,
			settleS = args.settleS or 1,
			origin = args.origin,
			budgetMs = args.budgetMs,
			allowLive = args.allowLive,
		})
		local trial = { index = t, stages = {} }
		for _, stage in result.stages do
			local entry = {
				name = stage.name,
				type = stage.type,
				synthetic = stage.synthetic,
				error = stage.error or stage.stepError,
				workload = stage.workload,
				metrics = metricsOf(stage.profile),
			}
			if detail then
				entry.profile = stage.profile
			elseif stage.profile then
				entry.worstFrameMs = stage.profile.worstFrames[1] and stage.profile.worstFrames[1].ms
				entry.scopes = if #stage.profile.scopes > 0 then stage.profile.scopes else nil
				entry.confidence = if #stage.profile.confidence > 0 then stage.profile.confidence else nil
			end
			table.insert(trial.stages, entry)
		end
		table.insert(out.trials, trial)
		task.wait(cooldown)
	end

	-- Aggregate each stage metric across trials.
	local aggregate = {}
	for stageIndex, stageSpec in stageList do
		local name = stageSpec.name or stageSpec.type
		local series = {}
		for _, trial in out.trials do
			local stage = trial.stages[stageIndex]
			if stage and stage.metrics then
				for key, value in stage.metrics do
					if type(value) == "number" then
						series[key] = series[key] or {}
						table.insert(series[key], value)
					end
				end
			end
		end
		local metrics = {}
		for key, values in series do
			local s = Util.summarize(values)
			if s.max ~= 0 or s.min ~= 0 then
				metrics[key] = {
					mean = Util.round(s.mean, 3),
					min = if detail then Util.round(s.min, 3) else nil,
					max = if detail then Util.round(s.max, 3) else nil,
					stdev = Util.round(s.stdev, 3),
					trials = s.n,
				}
			end
		end
		table.insert(aggregate, { name = name, type = stageSpec.type, metrics = metrics })
	end
	out.aggregate = aggregate
	if not detail then
		-- Per-trial metrics are folded into the aggregates above.
		for _, trial in out.trials do
			for _, stage in trial.stages do
				stage.metrics = nil
			end
		end
	end
	out.finishedUtc = os.date("!%Y-%m-%dT%H:%M:%SZ")
	if trials < 3 then
		table.insert(out.confounders, "Fewer than 3 trials: run-to-run noise cannot be estimated.")
	end
	return out
end

BenchmarkRunner.metricsOf = metricsOf

return BenchmarkRunner
