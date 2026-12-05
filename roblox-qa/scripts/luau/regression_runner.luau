-- regression_runner: the in-session test runner (server datamodel). Suites group tests by
-- gameplay system; each test gets setup/teardown, a timeout, assertions, and an explicit
-- status: passed, failed, error, timeout, skipped, blocked, xfail or xpass.
return function(import)
	local U = import("util")
	local Monitor = import("runtime_monitor")
	local Probe = import("state_probe")
	local MockDS = import("mock_datastore")
	local MockMP = import("mock_marketplace")
	local Players = game:GetService("Players")
	local ReplicatedStorage = game:GetService("ReplicatedStorage")
	local ServerStorage = game:GetService("ServerStorage")

	local R = {}
	local suites, suiteByName = {}, {}
	local findings = {}
	local limitations = {}

	R.BUILTIN = { "lifecycle_tests", "respawn_tests", "datastore_tests", "purchase_tests",
		"economy_tests", "multiplayer_tests", "physics_tests", "state_machine_tests", "memory_monitor" }

	-- Registration --------------------------------------------------------------------------
	function R.suite(name, opts, body)
		if type(opts) == "function" then
			opts, body = {}, opts
		end
		local s = suiteByName[name]
		if not s then
			s = { name = name, opts = opts or {}, tests = {} }
			suiteByName[name] = s
			table.insert(suites, s)
		end
		local api = {}
		function api.test(id, title, topts, fn)
			if type(topts) == "function" then
				topts, fn = {}, topts
			end
			table.insert(s.tests, { id = id, name = title, opts = topts or {}, fn = fn })
		end
		function api.setup(fn)
			s.setup = fn
		end
		function api.teardown(fn)
			s.teardown = fn
		end
		body(api)
		return s
	end

	function R.limitation(text)
		if not table.find(limitations, text) then
			table.insert(limitations, text)
		end
	end

	-- Client control ------------------------------------------------------------------------
	local net
	local pending, nextId = {}, 0
	local ready = {}

	local function startNet()
		net = ReplicatedStorage:FindFirstChild(U.NET)
		if not net then
			net = Instance.new("RemoteEvent")
			net.Name = U.NET
			net.Parent = ReplicatedStorage
		end
		net.OnServerEvent:Connect(function(player, id, ok, result)
			if id == "ready" then
				ready[player] = true
				return
			end
			local p = pending[id]
			if p and p.player == player then
				p.ok, p.result, p.done = ok, result, true
			end
		end)
		Players.PlayerRemoving:Connect(function(player)
			ready[player] = nil
		end)
		net:SetAttribute("Active", true)
	end

	local function call(player, op, payload, timeout)
		if not ready[player] then
			U.waitFor(function()
				return ready[player]
			end, 10)
		end
		if not ready[player] then
			return false, "client agent for " .. player.Name .. " is not connected"
		end
		nextId += 1
		local id = nextId
		local p = { player = player }
		pending[id] = p
		net:FireClient(player, id, op, payload)
		local t0 = os.clock()
		while not p.done and os.clock() - t0 < (timeout or 10) and player.Parent do
			task.wait()
		end
		pending[id] = nil
		if not p.done then
			return false, "no reply from " .. player.Name .. " for '" .. op .. "'"
		end
		return p.ok, p.result
	end

	local function clientOf(player)
		local c = { player = player }
		function c:fire(path, args, count)
			return call(player, "fire", { path = U.resolve(path) and U.resolve(path):GetFullName() or path, args = args or {}, count = count })
		end
		function c:invoke(path, args, count, timeout)
			return call(player, "invoke", { path = U.resolve(path) and U.resolve(path):GetFullName() or path, args = args or {},
				count = count, timeout = timeout }, (timeout or 5) + 3)
		end
		function c:reset()
			return call(player, "reset")
		end
		function c:gui()
			return call(player, "gui")
		end
		function c:uiAudit()
			return call(player, "uiAudit")
		end
		function c:logs(mark)
			return call(player, "logs", { mark = mark })
		end
		function c:info()
			return call(player, "info")
		end
		function c:leave()
			local ok, res = call(player, "leave")
			if ok and res.leaving then
				U.waitFor(function()
					return player.Parent == nil
				end, 10)
				return player.Parent == nil, res
			end
			return false, res
		end
		return c
	end

	-- Context -------------------------------------------------------------------------------
	local function makeContext(cfg)
		local ctx = { config = cfg, profile = cfg.profile or {}, options = cfg.options or {}, rng = Random.new(cfg.seed or 1),
			probe = Probe, monitor = Monitor, util = U }
		ctx.datastore = MockDS.isActive() and MockDS or nil
		ctx.market = MockMP.isActive() and MockMP or nil
		local confirmed = ctx.profile.confirmed or ctx.profile
		ctx.confirmed = confirmed

		function ctx.players()
			local list = Players:GetPlayers()
			table.sort(list, function(a, b)
				return a.Name < b.Name
			end)
			return list
		end
		function ctx.player(i)
			return ctx.players()[i or 1]
		end
		ctx.client = clientOf
		function ctx.settle(seconds)
			task.wait(seconds or 0.4)
		end
		ctx.waitFor = U.waitFor

		function ctx.ensurePlayers(n)
			local have = #Players:GetPlayers()
			if have < n then
				local STS = game:GetService("StudioTestService")
				local ok, err = pcall(STS.AddPlayers, STS, n - have)
				if not ok then
					return false, "cannot add players in this session: " .. tostring(err)
				end
			end
			local okCount = U.waitFor(function()
				if #Players:GetPlayers() < n then
					return false
				end
				for _, p in Players:GetPlayers() do
					if not ready[p] then
						return false
					end
				end
				return true
			end, 45, 0.2)
			if not okCount then
				return false, "only " .. #Players:GetPlayers() .. " of " .. n .. " players connected"
			end
			return true
		end

		function ctx.waitForCharacter(player, timeout)
			return U.waitFor(function()
				local c = player.Character
				local h = c and c.Parent and c:FindFirstChildOfClass("Humanoid")
				return h and h.Health > 0 and c:FindFirstChild("HumanoidRootPart") and c or nil
			end, timeout or 15)
		end

		-- Kill the character on the server and wait for the replacement.
		function ctx.respawn(player, timeout)
			local old = ctx.waitForCharacter(player, 10)
			if not old then
				return nil, "no living character to respawn"
			end
			old:FindFirstChildOfClass("Humanoid").Health = 0
			if not Players.CharacterAutoLoads then
				R.limitation("CharacterAutoLoads is off; respawn tests wait for the game to call LoadCharacter itself")
			end
			local new = U.waitFor(function()
				local c = player.Character
				local h = c and c ~= old and c.Parent and c:FindFirstChildOfClass("Humanoid")
				return h and h.Health > 0 and c:FindFirstChild("HumanoidRootPart") and c or nil
			end, timeout or (Players.RespawnTime + 15))
			if not new then
				return nil, "no new character within " .. (timeout or (Players.RespawnTime + 15)) .. "s of death"
			end
			return new
		end

		-- Remote probes declared in the confirmed game profile: { [name] = { path, validArgs, ... } }
		function ctx.remoteSpec(nameOrPath)
			for _, spec in confirmed.remotes or {} do
				if spec.path == nameOrPath or spec.name == nameOrPath or (spec.path and spec.path:match("([^%.]+)$") == nameOrPath) then
					return spec
				end
			end
			return nil
		end

		function ctx.currencies()
			local names = {}
			for _, c in confirmed.currencies or {} do
				table.insert(names, type(c) == "table" and c.name or c)
			end
			return names
		end
		return ctx
	end

	-- Running -------------------------------------------------------------------------------
	local ASSERT, SKIP = {}, {}

	local function makeT(rec)
		local t = {}
		local function fail(msg)
			error({ kind = ASSERT, message = msg }, 0)
		end
		function t.fail(msg)
			fail(msg or "failed")
		end
		function t.equal(actual, expected, msg)
			if actual ~= expected then
				fail(string.format("%sexpected %s, got %s", msg and (msg .. ": ") or "", tostring(expected), tostring(actual)))
			end
		end
		function t.notEqual(actual, unexpected, msg)
			if actual == unexpected then
				fail(string.format("%sdid not expect %s", msg and (msg .. ": ") or "", tostring(unexpected)))
			end
		end
		function t.truthy(v, msg)
			if not v then
				fail(msg or ("expected a truthy value, got " .. tostring(v)))
			end
		end
		function t.falsy(v, msg)
			if v then
				fail(msg or ("expected a falsy value, got " .. tostring(v)))
			end
		end
		function t.near(actual, expected, tolerance, msg)
			tolerance = tolerance or 1e-6
			if type(actual) ~= "number" or math.abs(actual - expected) > tolerance then
				fail(string.format("%sexpected %s within %s of %s", msg and (msg .. ": ") or "", tostring(actual), tostring(tolerance), tostring(expected)))
			end
		end
		function t.unchanged(changes, msg)
			if #changes > 0 then
				fail((msg and (msg .. ": ") or "") .. "state changed: " .. Probe.describe(changes))
			end
		end
		function t.throws(fn, msg)
			if pcall(fn) then
				fail(msg or "expected the function to throw")
			end
		end
		function t.skip(reason)
			error({ kind = SKIP, status = "skipped", message = reason }, 0)
		end
		function t.blocked(reason)
			error({ kind = SKIP, status = "blocked", message = reason }, 0)
		end
		function t.note(text)
			if #rec.notes < 40 then
				table.insert(rec.notes, tostring(text))
			end
		end
		-- f: { title, severityHint, confidence = "confirmed"|"suspected"|"info", system, evidence, recommendation, files }
		function t.finding(f)
			f.id = "F-" .. string.format("%03d", #findings + 1)
			f.test = rec.id
			f.confidence = f.confidence or "suspected"
			f.verification = rec.verification
			table.insert(findings, f)
			table.insert(rec.findings, f.id)
			if f.confidence == "confirmed" then
				rec.confirmedFinding = true
			end
			return f.id
		end
		return t
	end

	local function matches(list, value)
		for _, pattern in list do
			if value == pattern or value:find(pattern, 1, true) then
				return true
			end
		end
		return false
	end

	local function runTest(suite, test, ctx, cfg)
		local rec = { id = suite.name .. "." .. test.id, suite = suite.name, name = test.name, notes = {}, findings = {},
			verification = ctx.verification, seed = cfg.seed or 1 }
		local t0 = os.clock()
		local need = test.opts.players or suite.opts.players
		if need and #Players:GetPlayers() < need then
			local ok, why = ctx.ensurePlayers(need)
			if not ok then
				rec.status, rec.message = "blocked", "needs " .. need .. " players: " .. tostring(why)
				rec.durationSec = os.clock() - t0
				return rec
			end
		end
		local t = makeT(rec)
		local timeout = test.opts.timeout or suite.opts.timeout or cfg.testTimeout or 60
		local done, ok, err = false, false, nil
		local mark = Monitor.mark()
		local thread = task.spawn(function()
			ok, err = pcall(function()
				if suite.setup then
					suite.setup(ctx, t)
				end
				test.fn(t, ctx)
			end)
			done = true
		end)
		while not done and os.clock() - t0 < timeout do
			task.wait()
		end
		if not done then
			pcall(task.cancel, thread)
			rec.status, rec.message = "timeout", "exceeded " .. timeout .. "s"
		elseif ok then
			rec.status = "passed"
		elseif type(err) == "table" and err.kind == SKIP then
			rec.status, rec.message = err.status, err.message
		elseif type(err) == "table" and err.kind == ASSERT then
			rec.status, rec.message = "failed", err.message
		else
			rec.status, rec.message = "error", tostring(err)
		end
		if suite.teardown then
			local okT, errT = pcall(suite.teardown, ctx)
			if not okT then
				table.insert(rec.notes, "teardown error: " .. tostring(errT))
			end
		end
		if rec.status == "passed" and rec.confirmedFinding then
			rec.status, rec.message = "failed", "confirmed defect: see findings " .. table.concat(rec.findings, ", ")
		end
		rec.confirmedFinding = nil
		local expectFail = test.opts.expectFail
		if expectFail then
			if rec.status == "failed" or rec.status == "error" then
				rec.status = "xfail"
				rec.message = "expected failure (" .. tostring(expectFail) .. "): " .. tostring(rec.message)
			elseif rec.status == "passed" then
				rec.status, rec.message = "xpass", "marked expectFail (" .. tostring(expectFail) .. ") but passed; remove the marker"
			end
		end
		rec.serverScriptErrors = #Monitor.errorsSince(mark)
		rec.durationSec = math.floor((os.clock() - t0) * 1000) / 1000
		return rec
	end

	function R.execute(cfg)
		local startedAt = os.time()
		local t0 = os.clock()
		Monitor.start()
		startNet()
		local ctx = makeContext(cfg)
		local wanted = cfg.players or 1
		local okPlayers, whyPlayers = ctx.ensurePlayers(wanted)
		local nPlayers = #Players:GetPlayers()
		ctx.verification = nPlayers >= 2 and ("executed in Studio with " .. nPlayers .. " real clients")
			or (nPlayers == 1 and "executed in Studio with 1 client" or "executed in Studio with no clients")
		if not okPlayers then
			R.limitation("requested " .. wanted .. " players: " .. tostring(whyPlayers))
		end
		if cfg.warmup ~= 0 then
			task.wait(cfg.warmup or 2)
		end

		-- built-in suites
		for _, name in R.BUILTIN do
			local ok, mod = pcall(import, name)
			if ok and type(mod) == "table" and mod.register then
				local okReg, err = pcall(mod.register, R)
				if not okReg then
					R.limitation("suite module " .. name .. " failed to register: " .. tostring(err))
				end
			elseif not ok then
				R.limitation("suite module " .. name .. " failed to load: " .. tostring(mod))
			end
		end
		-- project suites: ModuleScripts under a folder named QATests, each returning function(QA)
		local QA = { suite = R.suite, probe = Probe, util = U, limitation = R.limitation, datastore = ctx.datastore, market = ctx.market }
		for _, parent in { ServerStorage, game:GetService("ServerScriptService") } do
			local folder = parent:FindFirstChild("QATests")
			if folder then
				for _, m in folder:GetDescendants() do
					if m:IsA("ModuleScript") then
						local ok, fn = pcall(require, m)
						if ok and type(fn) == "function" then
							local okReg, err = pcall(fn, QA)
							if not okReg then
								R.limitation("project test module " .. m:GetFullName() .. " failed: " .. tostring(err))
							end
						else
							R.limitation("project test module " .. m:GetFullName() .. " did not return a function: " .. tostring(fn))
						end
					end
				end
			end
		end

		local results = {}
		local deadline = t0 + (cfg.timeout or 600)
		for _, suite in suites do
			if cfg.suites and not matches(cfg.suites, suite.name) then
				continue
			end
			for _, test in suite.tests do
				local id = suite.name .. "." .. test.id
				if cfg.tests and not matches(cfg.tests, id) then
					continue
				end
				if cfg.exclude and matches(cfg.exclude, id) then
					table.insert(results, { id = id, suite = suite.name, name = test.name, status = "skipped",
						message = "excluded by run configuration", notes = {}, findings = {} })
					continue
				end
				if os.clock() > deadline then
					table.insert(results, { id = id, suite = suite.name, name = test.name, status = "blocked",
						message = "run time budget exhausted before this test started", notes = {}, findings = {} })
					continue
				end
				table.insert(results, runTest(suite, test, ctx, cfg))
				task.wait(0.1)
			end
		end

		local summary = { total = #results, passed = 0, failed = 0, error = 0, timeout = 0, skipped = 0, blocked = 0, xfail = 0, xpass = 0 }
		for _, r in results do
			summary[r.status] = (summary[r.status] or 0) + 1
		end
		local clients = {}
		for _, p in Players:GetPlayers() do
			local ok, res = call(p, "logs", {}, 5)
			clients[p.Name] = ok and res or { error = tostring(res) }
		end
		local known = {}
		for _, s in suites do
			table.insert(known, { suite = s.name, tests = #s.tests })
		end
		return U.json({
			schema = "roblox-qa/test-results@1",
			run = {
				id = cfg.runId, kitVersion = U.VERSION, startedAt = startedAt, durationSec = math.floor((os.clock() - t0) * 10) / 10,
				seed = cfg.seed or 1, place = { name = cfg.placeName or game.Name, placeId = game.PlaceId, version = game.PlaceVersion },
				environment = "Roblox Studio playtest (StudioTestService)", playersRequested = wanted, playersAtEnd = #Players:GetPlayers(),
				verification = ctx.verification, suitesFilter = cfg.suites, testsFilter = cfg.tests,
				instrumentation = { datastoreMock = MockDS.isActive(), marketplaceMock = MockMP.isActive() },
			},
			summary = summary, tests = results, findings = findings,
			logs = { server = Monitor.summary(), serverCounts = Monitor.counts(), clients = clients },
			datastore = MockDS.isActive() and { operations = MockDS.mark(), keys = MockDS.keys() } or nil,
			marketplace = MockMP.isActive() and MockMP.info() or nil,
			suitesAvailable = known, limitations = limitations,
		})
	end

	return R
end
