--!nonstrict
-- Memory and lifecycle diagnostics.
--
--   snapshot()      one reading of every memory signal scripts can see
--   runCycles()     repeat a gameplay action N times and classify growth
--   watchSeries()   passive sampling over time (endurance runs)
--   watch()/watched()  weak-reference liveness probe for objects you register
--
-- Limits worth knowing before trusting a result:
--   * Luau cannot force a garbage collection. Readings are taken after a
--     settle delay and use the minimum of several samples, so short runs carry
--     GC noise. Classification needs enough cycles (20+ recommended).
--   * Class counts cover Workspace and, on a client, PlayerGui. Instances held
--     only by script references (unparented) are NOT counted by
--     Stats.InstanceCount; in Studio they are read from
--     SceneAnalysisService:GetUnparentedInstancesAsync ("Unparented.*" metrics).
--     Outside Studio there is no direct signal for them.

local Players = game:GetService("Players")
local RunService = game:GetService("RunService")
local Stats = game:GetService("Stats")

local Util = require(script.Parent.Util)

local MemoryAudit = {}

local weakRegistry = setmetatable({}, { __mode = "k" })

-- Register any table/userdata to check later whether it was collected.
-- For Instances this tells you whether Luau still references the wrapper, which
-- is a hint, not proof; prefer SceneAnalysisService for instances.
function MemoryAudit.watch(object: any, tag: string)
	weakRegistry[object] = tag
end

function MemoryAudit.watched(): { [string]: number }
	local counts = {}
	for _, tag in weakRegistry do
		counts[tag] = (counts[tag] or 0) + 1
	end
	return counts
end

local function countClasses(root: Instance, into: { [string]: number }, prefix: string)
	local ok, list = pcall(function()
		return root:GetDescendants()
	end)
	if not ok then
		return
	end
	for i, inst in list do
		if not Util.isPerfKit(inst) then
			local key = prefix .. inst.ClassName
			into[key] = (into[key] or 0) + 1
		end
		if i % 5000 == 0 then
			task.wait()
		end
	end
end

function MemoryAudit.snapshot(args)
	args = args or {}
	local snap = { t = os.clock(), metrics = {}, unavailable = {} }
	local m = snap.metrics

	local settle = args.settleS or 0
	local samples = math.max(1, args.samples or (if settle > 0 then 4 else 1))
	local heapMin = math.huge
	local totalMin = math.huge
	for i = 1, samples do
		heapMin = math.min(heapMin, gcinfo())
		local ok, total = pcall(function()
			return Stats:GetTotalMemoryUsageMb()
		end)
		if ok then
			totalMin = math.min(totalMin, total)
		end
		if i < samples then
			task.wait(settle / samples)
		end
	end
	m["LuaHeapKb"] = heapMin
	if totalMin < math.huge then
		m["TotalMemoryMb"] = totalMin
	else
		table.insert(snap.unavailable, "Stats:GetTotalMemoryUsageMb")
	end
	local count, okCount = Util.safeGet(Stats, "InstanceCount")
	if okCount then
		m["InstanceCount"] = count
	end
	if Util.safeGet(Stats, "MemoryTrackingEnabled") ~= false then
		for _, tag in Enum.DeveloperMemoryTag:GetEnumItems() do
			local ok, v = pcall(function()
				return Stats:GetMemoryUsageMbForTag(tag)
			end)
			if ok and type(v) == "number" then
				m["Mem." .. tag.Name] = v
			end
		end
	else
		table.insert(snap.unavailable, "per-tag memory (MemoryTrackingEnabled is false)")
	end

	if args.classes ~= false then
		countClasses(workspace, m, "Workspace.")
		if RunService:IsRunning() and RunService:IsClient() and Players.LocalPlayer then
			local gui = Players.LocalPlayer:FindFirstChildOfClass("PlayerGui")
			if gui then
				countClasses(gui, m, "PlayerGui.")
			end
		end
	end

	-- Studio only: instances kept alive by script references but not in the
	-- DataModel, attributed to the script holding them. This is the only signal
	-- that sees unparented leaks (Stats.InstanceCount does not count them).
	local wantUnparented = args.unparented
	if wantUnparented == nil then
		wantUnparented = RunService:IsStudio() and RunService:IsRunning()
	end
	if wantUnparented then
		local ok, result = pcall(function()
			return game:GetService("SceneAnalysisService"):GetUnparentedInstancesAsync()
		end)
		if ok and type(result) == "table" then
			m["Unparented.total"] = result.Size or 0
			for _, host in result.Children or {} do
				m["Unparented." .. tostring(host.Name)] = host.Size or 0
			end
		else
			table.insert(snap.unavailable, "SceneAnalysisService:GetUnparentedInstancesAsync (" .. tostring(result) .. ")")
		end
	end

	for tag, n in MemoryAudit.watched() do
		m["Watched." .. tag] = n
	end
	local okTracker, tracker = pcall(function()
		return require(script.Parent.ConnectionTracker).counts()
	end)
	if okTracker then
		for key, n in tracker do
			m["Tracked." .. key] = n
		end
	end
	return snap
end

-- Thresholds are per cycle (or per minute for watchSeries).
local function minGrowth(metric: string, th): number
	if metric == "TotalMemoryMb" or string.sub(metric, 1, 4) == "Mem." then
		return th.mbPerStep
	elseif metric == "LuaHeapKb" then
		return th.kbPerStep
	end
	return th.countPerStep
end

local DEFAULT_TH = { mbPerStep = 0.02, kbPerStep = 8, countPerStep = 0.5 }

-- Classifies a series of readings taken once per step.
local function classify(metric: string, xs: { number }, ys: { number }, th, warmup: number)
	local n = #ys
	local start = math.min(warmup + 1, n)
	local px, py = {}, {}
	for i = start, n do
		table.insert(px, xs[i])
		table.insert(py, ys[i])
	end
	local m = #py
	if m < 4 then
		return { metric = metric, verdict = "insufficient-data", first = ys[1], last = ys[n] }
	end
	local slope, r2 = Util.linearFit(px, py)
	local mid = math.floor((m + 1) / 2)
	local growthFirst = py[mid] - py[1]
	local growthSecond = py[m] - py[mid]
	local total = py[m] - py[1]
	local span = px[m] - px[1]
	local needed = minGrowth(metric, th) * span

	local verdict
	if total < needed or slope <= 0 then
		verdict = "stable"
	elseif r2 >= 0.6 and growthSecond > 0.5 * math.max(growthFirst, 0) and growthSecond >= needed * 0.3 then
		verdict = "leak-suspected"
	elseif growthSecond <= 0.25 * growthFirst then
		verdict = "plateau"
	else
		verdict = "inconclusive"
	end
	return {
		metric = metric,
		verdict = verdict,
		first = Util.round(ys[1], 3),
		afterWarmup = Util.round(py[1], 3),
		last = Util.round(py[m], 3),
		growth = Util.round(total, 3),
		slopePerStep = Util.round(slope, 4),
		r2 = Util.round(r2, 3),
		growthFirstHalf = Util.round(growthFirst, 3),
		growthSecondHalf = Util.round(growthSecond, 3),
	}
end

local VERDICT_ORDER = { ["leak-suspected"] = 1, inconclusive = 2, plateau = 3, ["insufficient-data"] = 4, stable = 5 }

local function analyse(snaps, xs, th, warmup: number, unit: string)
	local metrics = {}
	for _, snap in snaps do
		for name in snap.metrics do
			metrics[name] = true
		end
	end
	local results = {}
	local stable = 0
	for name in metrics do
		local ys = {}
		for i, snap in snaps do
			ys[i] = snap.metrics[name] or 0
		end
		local r = classify(name, xs, ys, th, warmup)
		if r.verdict == "stable" then
			stable += 1
			-- Keep headline metrics even when stable so the report shows them.
			if name == "TotalMemoryMb" or name == "LuaHeapKb" or name == "InstanceCount" then
				table.insert(results, r)
			end
		else
			table.insert(results, r)
		end
	end
	table.sort(results, function(a, b)
		local oa, ob = VERDICT_ORDER[a.verdict], VERDICT_ORDER[b.verdict]
		if oa ~= ob then
			return oa < ob
		end
		return math.abs(a.growth or 0) > math.abs(b.growth or 0)
	end)
	local suspected = {}
	for _, r in results do
		if r.verdict == "leak-suspected" then
			table.insert(suspected, r.metric)
		end
	end
	return {
		unit = unit,
		metricsTracked = stable + #results,
		stableMetrics = stable,
		results = results,
		leakSuspected = suspected,
		howToRead = {
			["leak-suspected"] = "keeps growing through the second half of the run at a steady rate",
			plateau = "grew early then flattened: consistent with caching or warm-up",
			inconclusive = "grew, but not steadily: run more cycles before concluding",
			stable = "no growth above the noise threshold",
		},
	}
end

local function resolveAction(action: any): (() -> ())?
	if type(action) == "function" then
		return action
	elseif type(action) == "table" and action.module then
		local inst: any = game
		for part in string.gmatch(action.module, "[^%.]+") do
			if part ~= "game" then
				local nextInst = inst:FindFirstChild(part)
				if not nextInst and inst == game then
					local ok, svc = pcall(game.GetService, game, part)
					nextInst = if ok then svc else nil
				end
				if not nextInst then
					error("memory.cycles: cannot resolve module path " .. action.module)
				end
				inst = nextInst
			end
		end
		local m = require(inst)
		local fn = if action.fn then m[action.fn] else m
		if type(fn) ~= "function" then
			error("memory.cycles: " .. tostring(action.fn) .. " is not a function on " .. action.module)
		end
		local callArgs = action.args or {}
		return function()
			fn(table.unpack(callArgs))
		end
	elseif action == "respawn" then
		if not RunService:IsServer() then
			error("the respawn action runs on the server")
		end
		return function()
			for _, player in Players:GetPlayers() do
				player:LoadCharacter()
			end
			task.wait(0.5)
		end
	end
	return nil
end

-- args: { cycles = 30, warmup = 3, settleS = 1, action = fn | "respawn" |
--         { module = "ReplicatedStorage.X", fn = "name", args = {...} },
--         thresholds = { mbPerStep, kbPerStep, countPerStep } }
function MemoryAudit.runCycles(args)
	args = args or {}
	local action = resolveAction(args.action)
	if not action then
		error("memory.cycles needs an action: a function, \"respawn\", or { module = path, fn = name }")
	end
	local cycles = args.cycles or 30
	local warmup = args.warmup or 3
	local settle = args.settleS or 1
	local th = setmetatable(args.thresholds or {}, { __index = DEFAULT_TH })

	local snaps, xs = {}, {}
	local errors = {}
	local function take()
		return MemoryAudit.snapshot({ settleS = settle, classes = args.classes, unparented = args.unparented })
	end
	table.insert(snaps, take())
	table.insert(xs, 0)
	local t0 = os.clock()
	for i = 1, cycles do
		local ok, err = pcall(action)
		if not ok and #errors < 5 then
			table.insert(errors, string.format("cycle %d: %s", i, tostring(err)))
		end
		table.insert(snaps, take())
		table.insert(xs, i)
	end
	local out = analyse(snaps, xs, th, warmup, "per cycle")
	out.schema = "perfkit.memory_cycles/1"
	out.context = Util.contextName()
	out.cycles = cycles
	out.warmupCycles = warmup
	out.settleS = settle
	out.durationS = Util.round(os.clock() - t0, 2)
	out.actionErrors = errors
	out.caveats = {
		"Luau has no forced GC: readings are post-settle minimums and still include collector timing noise.",
		"A verdict of leak-suspected is evidence to investigate, not proof. Confirm with a longer run and, in Studio, SceneAnalysisService:GetUnparentedInstancesAsync.",
		"Class counts cover Workspace (and PlayerGui on clients) only. Unparented.* metrics need Studio.",
	}
	out.provenance = Util.Provenance.Measured
	return out
end

-- args: { seconds = 120, interval = 5 }
function MemoryAudit.watchSeries(args)
	args = args or {}
	local seconds = args.seconds or 120
	local interval = math.max(args.interval or 5, 0.5)
	local th = setmetatable(args.thresholds or {}, { __index = { mbPerStep = 0.5, kbPerStep = 256, countPerStep = 20 } })
	local snaps, xs = {}, {}
	local t0 = os.clock()
	repeat
		table.insert(snaps, MemoryAudit.snapshot({ classes = args.classes }))
		table.insert(xs, (os.clock() - t0) / 60)
		task.wait(interval)
	until os.clock() - t0 >= seconds
	local out = analyse(snaps, xs, th, args.warmup or 1, "per minute")
	out.schema = "perfkit.memory_series/1"
	out.context = Util.contextName()
	out.durationS = Util.round(os.clock() - t0, 2)
	out.samples = #snaps
	out.provenance = Util.Provenance.Measured
	return out
end

return MemoryAudit
