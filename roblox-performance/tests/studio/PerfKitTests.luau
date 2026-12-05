--!nonstrict
-- PerfKit self-tests. Run on the server during a Studio playtest:
--   PerfKit.invoke("Server", "start", "selftest", {})  then poll.
-- Each detection test runs a deliberately broken fixture AND its healthy
-- control, so both missed detections and false positives fail the suite.

local CollectionService = game:GetService("CollectionService")

local kit = script.Parent
local Util = require(kit.Util)
local Fixtures = require(kit.PerfKitFixtures)
local RuntimeProfiler = require(kit.RuntimeProfiler)
local MemoryAudit = require(kit.MemoryAudit)
local Tracker = require(kit.ConnectionTracker)
local RenderingAudit = require(kit.RenderingAudit)
local PhysicsAudit = require(kit.PhysicsAudit)
local NpcAudit = require(kit.NpcAudit)
local StressTest = require(kit.StressTest)
local BenchmarkRunner = require(kit.BenchmarkRunner)
local QualityManager = require(kit.QualityManager)
local ObjectPool = require(kit.ObjectPool)
local UpdateScheduler = require(kit.UpdateScheduler)
local SpatialHash = require(kit.SpatialHash)

local Tests = {}

local function check(cond: any, message: string)
	if not cond then
		error(message, 2)
	end
end

local function near(a: number, b: number, tol: number, message: string)
	if math.abs(a - b) > tol then
		error(string.format("%s: expected %s within %s of %s", message, tostring(a), tostring(tol), tostring(b)), 2)
	end
end

local function hasFinding(result, id: string): boolean
	for _, f in result.findings do
		if f.id == id then
			return true
		end
	end
	return false
end

local function verdictOf(result, metric: string): string
	for _, r in result.results do
		if r.metric == metric then
			return r.verdict
		end
	end
	return "stable" -- stable metrics are omitted from results
end

local cases = {}
local function test(name: string, fn: () -> any)
	table.insert(cases, { name = name, fn = fn })
end

-- Pure helpers ------------------------------------------------------------------
test("util: percentiles interpolate", function()
	local sorted = {}
	for i = 1, 101 do
		sorted[i] = i - 1
	end
	near(Util.percentile(sorted, 50), 50, 1e-9, "p50")
	near(Util.percentile(sorted, 95), 95, 1e-9, "p95")
	near(Util.percentile(sorted, 99), 99, 1e-9, "p99")
	near(Util.percentile({ 10, 20 }, 50), 15, 1e-9, "two-point median")
	local s = Util.summarize({ 16, 16, 16, 16, 100 })
	near(s.median, 16, 1e-9, "median ignores one spike")
	check(s.mean > 30, "mean is pulled by the spike")
end)

test("util: linear fit slope and r2", function()
	local slope, r2 = Util.linearFit({ 1, 2, 3, 4, 5 }, { 3, 5, 7, 9, 11 })
	near(slope, 2, 1e-9, "slope")
	near(r2, 1, 1e-9, "r2")
	local flat = Util.linearFit({ 1, 2, 3, 4 }, { 5, 5, 5, 5 })
	near(flat, 0, 1e-9, "flat slope")
end)

test("util: payload size estimate grows with content", function()
	local small = Util.estimateArgsSize(1, "ab")
	local big = Util.estimateArgsSize(1, string.rep("a", 500), { x = Vector3.zero, list = { 1, 2, 3 } })
	check(small < 20, "small payload estimate " .. small)
	check(big > 500, "large payload estimate " .. big)
end)

-- Runtime libraries -----------------------------------------------------------------
test("pool: reuses objects and rejects double release", function()
	local created = 0
	local pool = ObjectPool.new({
		create = function()
			created += 1
			return { id = created }
		end,
		max = 2,
	})
	local a, b, c = pool:acquire(), pool:acquire(), pool:acquire()
	check(created == 3, "three created")
	check(pool:release(a) and pool:release(b) and pool:release(c), "release")
	check(not pool:release(a), "double release rejected")
	local stats = pool:stats()
	check(stats.idle == 2 and stats.destroyed == 1, "max idle enforced")
	pool:acquire()
	check(created == 3 and pool:stats().reused == 1, "reused instead of created")
end)

test("scheduler: honours budget, intervals and real elapsed time", function()
	local now = 0
	local scheduler = UpdateScheduler.new({
		budgetMs = 1,
		clock = function()
			return now
		end,
	})
	local updates, elapsedSum = 0, 0
	for i = 1, 100 do
		scheduler:add(i, function(_, dt)
			updates += 1
			elapsedSum += dt
			now += 0.0002 -- each update "costs" 0.2 ms
		end, 0)
	end
	scheduler:step(1 / 60)
	check(updates >= 5 and updates <= 6, "about 5 updates fit in a 1 ms budget, got " .. updates)
	for _ = 1, 40 do
		scheduler:step(1 / 60)
	end
	check(updates >= 100, "every item eventually updated, got " .. updates)
	check(scheduler:stats().budgetExhausted > 0, "budget exhaustion is reported")

	local slow = UpdateScheduler.new({ budgetMs = 50 })
	local calls, total = 0, 0
	slow:add("x", function(_, dt)
		calls += 1
		total += dt
	end, 0.5)
	for _ = 1, 120 do
		slow:step(1 / 60)
	end
	check(calls >= 3 and calls <= 5, "0.5 s interval over 2 s gives ~4 calls, got " .. calls)
	near(total, 2, 0.55, "elapsed time passed to the item adds up")
end)

test("spatial hash: matches brute force", function()
	local rng = Random.new(7)
	local grid = SpatialHash.new(16)
	local points = {}
	for i = 1, 400 do
		local p = Vector3.new(rng:NextNumber(-200, 200), 0, rng:NextNumber(-200, 200))
		points[i] = p
		grid:set(i, p)
	end
	for i = 1, 100 do
		points[i] = points[i] + Vector3.new(30, 0, -30)
		grid:set(i, points[i])
	end
	grid:remove(400)
	points[400] = nil
	for _ = 1, 20 do
		local center = Vector3.new(rng:NextNumber(-150, 150), 0, rng:NextNumber(-150, 150))
		local expected = 0
		for _, p in points do
			if (p - center).Magnitude <= 40 then
				expected += 1
			end
		end
		check(#grid:queryRadius(center, 40) == expected, "query count matches brute force")
	end
	check(grid.count == 399, "count tracks removals")
end)

-- Adaptive quality ---------------------------------------------------------------------
local function feed(qm, clock, seconds: number, frameMs: number)
	local t = 0
	while t < seconds do
		clock.t += frameMs / 1000
		t += frameMs / 1000
		qm:pushFrame(frameMs / 1000)
	end
end

local function newQm(options)
	local clock = { t = 0 }
	options = options or {}
	options.clock = function()
		return clock.t
	end
	options.applyTags = options.applyTags == true
	return QualityManager.new(options), clock
end

test("quality: isolated spikes do not change quality", function()
	local qm, clock = newQm()
	for _ = 1, 12 do
		feed(qm, clock, 4.8, 16.6)
		feed(qm, clock, 0.2, 120) -- one long hitch per window, under 5% of frames
	end
	check(qm:getLevel() == "High", "stayed at High, got " .. qm:getLevel())
	check(#qm:debugInfo().history == 0, "no changes recorded")
end)

test("quality: sustained slowdown steps down once per cooldown", function()
	local qm, clock = newQm()
	feed(qm, clock, 11, 30)
	check(qm:getLevel() == "Medium", "one step down after two bad windows, got " .. qm:getLevel())
	feed(qm, clock, 11, 30)
	check(qm:getLevel() == "Medium", "cooldown holds the level, got " .. qm:getLevel())
	feed(qm, clock, 15, 30)
	check(qm:getLevel() == "Low", "steps down again after cooldown, got " .. qm:getLevel())
	feed(qm, clock, 60, 30)
	check(qm:getLevel() == "Low", "never goes below Low")
end)

test("quality: recovers slowly and backs off after a failed probe", function()
	local qm, clock = newQm()
	feed(qm, clock, 11, 30)
	check(qm:getLevel() == "Medium", "setup: at Medium")
	feed(qm, clock, 20, 16.6)
	check(qm:getLevel() == "Medium", "does not step up on a short good spell")
	feed(qm, clock, 25, 16.6)
	check(qm:getLevel() == "High", "steps up after sustained headroom, got " .. qm:getLevel())
	-- High immediately fails again: step down and lock High out.
	feed(qm, clock, 22, 30)
	check(qm:getLevel() == "Medium", "failed probe steps back down, got " .. qm:getLevel())
	feed(qm, clock, 5, 16.6)
	local changesBefore = #qm:debugInfo().history
	feed(qm, clock, 50, 16.6)
	check(qm:getLevel() == "Medium", "locked out of High after the failed probe")
	check(#qm:debugInfo().history == changesBefore, "no flip-flopping during lockout")
	feed(qm, clock, 60, 16.6)
	check(qm:getLevel() == "High", "retries High after the lockout expires, got " .. qm:getLevel())
	check(qm:getLevel() ~= "Ultra", "Auto never exceeds maxAutoLevel")
end)

test("quality: player override wins over Auto", function()
	local qm, clock = newQm()
	qm:setMode("Ultra")
	feed(qm, clock, 60, 40)
	check(qm:getLevel() == "Ultra" and qm:getMode() == "Ultra", "override is not changed by bad frames")
	qm:setMode("Auto")
	feed(qm, clock, 11, 40)
	check(qm:getLevel() == "High", "Auto resumes control, got " .. qm:getLevel())
	near(qm:scale("particles"), 1, 1e-9, "scale reflects level")
end)

test("quality: only tagged cosmetics change; critical and colliding parts are refused", function()
	local folder = Fixtures.folder()
	local host = Instance.new("Part")
	host.Anchored = true
	host.Parent = folder
	local cosmetic = Instance.new("ParticleEmitter")
	cosmetic.Rate = 100
	cosmetic.Parent = host
	local critical = Instance.new("ParticleEmitter")
	critical.Rate = 100
	critical.Parent = host
	local untagged = Instance.new("ParticleEmitter")
	untagged.Rate = 100
	untagged.Parent = host
	local cover = Instance.new("Part")
	cover.Anchored = true
	cover.CanCollide = true
	cover.Parent = folder
	local shrub = Instance.new("Part")
	shrub.Anchored = true
	shrub.CanCollide = false
	shrub.CanQuery = false
	shrub.Parent = folder
	CollectionService:AddTag(cosmetic, "PerfCosmeticParticles")
	CollectionService:AddTag(critical, "PerfCosmeticParticles")
	CollectionService:AddTag(critical, "PerfGameplayCritical")
	CollectionService:AddTag(cover, "PerfCosmeticDetail")
	CollectionService:AddTag(shrub, "PerfCosmeticDetail")

	local qm = newQm({ applyTags = true })
	qm:setMode("Low")
	near(cosmetic.Rate, 25, 1e-6, "cosmetic emitter scaled to 25%")
	near(critical.Rate, 100, 1e-6, "gameplay-critical emitter untouched")
	near(untagged.Rate, 100, 1e-6, "untagged emitter untouched")
	check(cover.LocalTransparencyModifier == 0 and cover.Transparency == 0, "colliding part is never hidden")
	check(shrub.LocalTransparencyModifier == 1, "non-colliding detail hidden at Low")
	check(#qm:debugInfo().skipped == 1, "refusal is recorded")
	qm:setMode("High")
	near(cosmetic.Rate, 100, 1e-6, "base rate restored at High")
	check(shrub.LocalTransparencyModifier == 0, "detail shown again at High")
	Fixtures.reset()
end)

-- Lifecycle and memory ---------------------------------------------------------------
test("tracker: counts live connections, tasks and scopes", function()
	Tracker.reset()
	local ev = Instance.new("BindableEvent")
	local a = Tracker.connect(ev.Event, function() end, "T.a")
	Tracker.connect(ev.Event, function() end, "T.a")
	local scope = Tracker.scope("T.scope")
	scope:connect(ev.Event, function() end)
	local part = scope:add(Instance.new("Part"))
	Tracker.instance(part, "T.part")
	Tracker.spawn("T.task", function()
		task.wait(0.2)
	end)
	local report = Tracker.report()
	check(report.live.connections == 3, "3 live connections, got " .. report.live.connections)
	check(report.live.tasks == 1 and report.live.instances == 1, "task and instance tracked")
	a:Disconnect()
	scope:cleanup()
	task.wait(0.4)
	report = Tracker.report()
	check(report.live.connections == 1, "1 connection left (the leak), got " .. report.live.connections)
	check(report.live.tasks == 0, "finished task no longer live")
	check(report.live.instances == 0, "destroyed instance no longer live")
	check(report.connections[1].tag == "T.a", "leak is attributed to its tag")
	check(string.find(report.connections[1].site, "PerfKitTests", 1, true) ~= nil, "creation site recorded: " .. report.connections[1].site)
	Tracker.reset()
	ev:Destroy()
end)

local CYCLE = { cycles = 16, warmup = 2, settleS = 0.15 }

local function cycles(action)
	Fixtures.reset()
	local result = MemoryAudit.runCycles({ cycles = CYCLE.cycles, warmup = CYCLE.warmup, settleS = CYCLE.settleS, action = action })
	return result
end

test("memory: accumulating projectiles detected, healthy control clean", function()
	local bad = cycles(Fixtures.leakyProjectiles)
	check(verdictOf(bad, "Workspace.Part") == "leak-suspected", "leaky projectiles: Workspace.Part is " .. verdictOf(bad, "Workspace.Part"))
	local good = cycles(Fixtures.healthyProjectiles)
	check(verdictOf(good, "Workspace.Part") == "stable", "healthy projectiles: Workspace.Part is " .. verdictOf(good, "Workspace.Part"))
	Fixtures.reset()
end)

test("memory: leaking connections detected, healthy control clean", function()
	local bad = cycles(Fixtures.leakyConnections)
	local key = "Tracked.Connections.Fixture.leakyConn"
	check(verdictOf(bad, key) == "leak-suspected", "leaky connections: " .. verdictOf(bad, key))
	local good = cycles(Fixtures.healthyConnections)
	check(verdictOf(good, "Tracked.Connections.Fixture.healthyConn") == "stable", "healthy connections flagged")
	Fixtures.reset()
end)

test("memory: unbounded cache grows the Luau heap, bounded cache does not leak", function()
	local bad = cycles(Fixtures.unboundedCache)
	check(verdictOf(bad, "LuaHeapKb") == "leak-suspected", "unbounded cache: LuaHeapKb is " .. verdictOf(bad, "LuaHeapKb"))
	local good = cycles(Fixtures.boundedCache)
	check(verdictOf(good, "LuaHeapKb") ~= "leak-suspected", "bounded cache: LuaHeapKb is " .. verdictOf(good, "LuaHeapKb"))
	Fixtures.reset()
end)

test("memory: round-transition leak of unparented instances is traced to its script", function()
	local probe = MemoryAudit.snapshot({ classes = false })
	if probe.metrics["Unparented.total"] == nil then
		return "SKIPPED: SceneAnalysisService unavailable here (" .. table.concat(probe.unavailable, "; ") .. ")"
	end
	local key = "Unparented.ReplicatedStorage.__PerfKit.PerfKitFixtures"
	local bad = cycles(Fixtures.leakyRound)
	check(verdictOf(bad, key) == "leak-suspected", "leaky rounds: " .. key .. " is " .. verdictOf(bad, key))
	check(verdictOf(bad, "Workspace.Part") == "stable", "the leak is invisible in Workspace counts")
	check(verdictOf(bad, "InstanceCount") == "stable", "and invisible to Stats.InstanceCount")
	local good = cycles(Fixtures.healthyRound)
	check(verdictOf(good, key) ~= "leak-suspected", "healthy rounds: " .. key .. " is " .. verdictOf(good, key))
	Fixtures.reset()
end)

-- Scene audits ---------------------------------------------------------------------------
test("rendering: excessive particle emission flagged, clean scene not", function()
	Fixtures.reset()
	check(not hasFinding(RenderingAudit.run({}), "render.particles.total"), "control scene has no particle finding")
	Fixtures.spawnParticleStorm(30, 400)
	local result = RenderingAudit.run({})
	check(hasFinding(result, "render.particles.total"), "particle storm flagged")
	check(hasFinding(result, "render.particles.emitter"), "individual high-rate emitter flagged")
	check(result.counts.estLiveParticles >= 30 * 400 * 3, "estimate = rate x lifetime")
	Fixtures.reset()
end)

test("physics: unanchored props flagged, anchored control not", function()
	Fixtures.reset()
	Fixtures.spawnLooseParts(700, true)
	check(not hasFinding(PhysicsAudit.run({}), "physics.unanchored"), "anchored props are not flagged")
	Fixtures.reset()
	Fixtures.spawnLooseParts(700, false)
	local result = PhysicsAudit.run({})
	check(hasFinding(result, "physics.unanchored"), "unanchored props flagged")
	check(result.counts.unanchored >= 700, "unanchored count")
	Fixtures.reset()
end)

test("npc: large scripted population flagged, small one not", function()
	Fixtures.reset()
	Fixtures.spawnNpcs(6, false)
	local small = NpcAudit.run({ includeStorage = false })
	check(not hasFinding(small, "npc.population"), "six NPCs are not a finding")
	Fixtures.reset()
	Fixtures.spawnNpcs(60, true)
	local big = NpcAudit.run({ includeStorage = false })
	check(big.totals.inWorkspace == 60, "counted 60 NPCs, got " .. big.totals.inWorkspace)
	check(hasFinding(big, "npc.population"), "population flagged")
	check(hasFinding(big, "npc.per_npc_scripts"), "per-NPC scripts flagged")
	Fixtures.reset()
end)

-- Profiling, stress, benchmark ---------------------------------------------------------
test("profiler: low overhead and detects per-frame work", function()
	local idle = RuntimeProfiler.run(2, { label = "idle" })
	check(idle.frames > 60, "collected frames: " .. idle.frames)
	check(idle.overhead.pctOfFrameTime < 1, "profiler overhead under 1% of frame time, got " .. idle.overhead.pctOfFrameTime)
	Fixtures.startPerFrameHeavy(25)
	local heavy = RuntimeProfiler.run(2, { label = "heavy" })
	Fixtures.stopPerFrameHeavy()
	check(
		heavy.frameTimeMs.median > idle.frameTimeMs.median + 5,
		string.format("heavy median %.2f ms vs idle %.2f ms", heavy.frameTimeMs.median, idle.frameTimeMs.median)
	)
	check(heavy.spikes.overBudget > idle.spikes.overBudget, "more frames over budget under load")
	return string.format(
		"idle median %.2f ms (overhead %.4f%%), heavy median %.2f ms",
		idle.frameTimeMs.median,
		idle.overhead.pctOfFrameTime,
		heavy.frameTimeMs.median
	)
end)

test("stress: stages run, report errors, and always clean up", function()
	local result = StressTest.run({
		settleS = 0.2,
		stages = {
			{ type = "projectiles", perSecond = 200, seconds = 1.5 },
			{ type = "custom", module = "ReplicatedStorage.__PerfKit.PerfKitFixtures", fn = "castAbility", args = { 8 }, perSecond = 20, seconds = 1.5 },
			{ type = "custom", module = "ReplicatedStorage.__PerfKit.PerfKitFixtures", fn = "doesNotExist", seconds = 0.5 },
			{ type = "nope", seconds = 0.5 },
		},
	})
	local s = result.stages
	check(s[1].workload.fired > 200 and s[1].profile.frames > 30, "projectile stage ran")
	check(s[2].workload.calls >= 20 and s[2].workload.errors == 0, "custom stage called the game function")
	check(s[2].profile.scopes[1] and s[2].profile.scopes[1].count >= 20, "custom calls are timed as a named scope")
	check(s[3].error ~= nil and s[4].error ~= nil, "bad stages are reported, not thrown")
	check(workspace:FindFirstChild("__PerfKitStress") == nil, "stress folder removed")
	task.wait(0.4)
	Fixtures.reset()
end)

test("benchmark: repeated trials of the same scenario agree", function()
	local result = BenchmarkRunner.run({ name = "repro", trials = 3, warmupS = 0.5, cooldownS = 0.2, seconds = 2, device = "test" })
	local m = result.aggregate[1].metrics.frameMedianMs
	check(m.trials == 3, "three trials aggregated")
	check(m.stdev / m.mean < 0.1, string.format("median frame time varies %.1f%% between trials", m.stdev / m.mean * 100))
	check(#result.confounders > 0 and result.environment.isStudio == true, "environment and confounders recorded")
	return string.format("median %.2f ms, stdev %.3f ms over 3 trials", m.mean, m.stdev)
end)

function Tests.run(args)
	args = args or {}
	local results = {}
	local passed, failed = 0, 0
	for _, case in cases do
		if not args.filter or string.find(case.name, args.filter, 1, true) then
			local t0 = os.clock()
			local ok, detail = xpcall(case.fn, function(err)
				return tostring(err)
			end)
			pcall(Fixtures.stopPerFrameHeavy)
			if ok then
				passed += 1
			else
				failed += 1
				pcall(Fixtures.reset)
				pcall(StressTest.cleanup)
			end
			table.insert(results, { name = case.name, ok = ok, detail = if detail ~= nil then tostring(detail) else nil, seconds = Util.round(os.clock() - t0, 2) })
		end
	end
	pcall(Fixtures.reset)
	return { schema = "perfkit.selftest/1", passed = passed, failed = failed, total = passed + failed, results = results }
end

return Tests
