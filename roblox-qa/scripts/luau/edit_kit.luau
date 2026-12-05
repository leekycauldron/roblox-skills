-- edit_kit: the entry point in the Edit datamodel (`shared.RobloxQA`). Runs the static audits,
-- installs and removes the in-session kit, applies and reverts test instrumentation, launches
-- test sessions through StudioTestService, and sends results to the local bridge.
return function(import)
	local U = import("util")
	local env = shared.__RobloxQA_env or {}
	local HttpService = game:GetService("HttpService")
	local ServerStorage = game:GetService("ServerStorage")
	local ReplicatedStorage = game:GetService("ReplicatedStorage")
	local ServerScriptService = game:GetService("ServerScriptService")
	local StarterPlayer = game:GetService("StarterPlayer")

	local QA = { version = U.VERSION }
	local state = shared.__RobloxQA_state or { run = nil, history = {} }
	shared.__RobloxQA_state = state

	local EDIT_ONLY = { edit_kit = true, project_inspector = true, static_analysis = true, remote_audit = true }
	local CLIENT_MODULES = { "util", "runtime_monitor", "ui_audit", "client_agent" }

	-- Bridge --------------------------------------------------------------------------------
	function QA.post(name, value)
		if not env.bridge then
			return false
		end
		local body = type(value) == "string" and value or U.json(value)
		local ok = pcall(function()
			HttpService:RequestAsync({ Url = env.bridge .. "/results/" .. name, Method = "POST",
				Headers = { ["Content-Type"] = "application/json" }, Body = body })
		end)
		return ok
	end

	function QA.fetch(path)
		if not env.bridge then
			return nil
		end
		local ok, res = pcall(function()
			return HttpService:RequestAsync({ Url = env.bridge .. path, Method = "GET" })
		end)
		if ok and res.StatusCode == 200 then
			return res.Body
		end
		return nil
	end

	local function saved(name, ok)
		return ok and ("saved: qa/out/" .. name) or "bridge not connected: full output was not saved, use the returned text"
	end

	local function editOnly()
		local okE, editing = pcall(function()
			return game:GetService("StudioTestService").EditModeActive
		end)
		if okE and editing == false then
			error("a playtest is running; stop it first", 3)
		end
	end

	-- Static audits -------------------------------------------------------------------------
	function QA.inspect()
		local profile = import("project_inspector").inspect()
		local audit = import("remote_audit").run()
		local byPath = {}
		for _, r in audit.remotes do
			byPath[r.path] = r
		end
		for _, r in profile.remotes do
			local a = byPath[r.path]
			if a then
				r.handlers, r.note = a.handlers, a.note
			end
		end
		-- developer product id candidates: long integers in the scripts that handle receipts
		local ids, seen = {}, {}
		for _, s in U.scripts() do
			if s.side ~= "client" and (s.source:find("ProcessReceipt", 1, true) or s.source:find("BindReceiptHandler", 1, true)) then
				local code = U.lex(s.source)
				for id in code:gmatch("%f[%w_](%d%d%d%d%d+)%f[^%w_%.]") do
					if not seen[id] then
						seen[id] = true
						table.insert(ids, tonumber(id))
					end
				end
			end
		end
		profile.monetization = { productIdCandidates = ids, note = "numbers found in receipt-handling scripts; confirm against the Creator Hub" }
		local ok = QA.post("profile_draft.json", profile)
		local sys = {}
		for name, v in profile.systems do
			if v.present then
				table.insert(sys, name)
			end
		end
		table.sort(sys)
		local genre = profile.genreGuess.candidates[1]
		return string.format("%s\nscripts: %d (%d lines first-party), remotes: %d, max players: %d\nsystems detected: %s\ngenre guess: %s\ntest infrastructure: %s",
			saved("profile_draft.json", ok), profile.scripts.total, profile.scripts.linesOfCode, #profile.remotes, profile.server.maxPlayers,
			#sys > 0 and table.concat(sys, ", ") or "none", genre and (genre.genre .. " (keyword score " .. genre.score .. ")") or "unknown",
			profile.testInfrastructure.framework or (#profile.testInfrastructure.robloxQaTests > 0 and "roblox-qa project tests" or "none found")), profile
	end

	local function findingLines(findings, limit)
		local order = { defect = 1, risk = 2, style = 3 }
		table.sort(findings, function(a, b)
			local oa, ob = order[a.class] or 9, order[b.class] or 9
			if oa ~= ob then
				return oa < ob
			end
			return (a.severityHint or "P9") < (b.severityHint or "P9")
		end)
		local lines = {}
		for i = 1, math.min(#findings, limit) do
			local f = findings[i]
			table.insert(lines, string.format("[%s %s %s] %s%s - %s", f.class, f.severityHint or "?", f.rule or "", f.script or f.remote or "(project)",
				f.line and (":" .. f.line) or "", f.detail or f.title))
		end
		if #findings > limit then
			table.insert(lines, "... " .. (#findings - limit) .. " more in the saved file")
		end
		return table.concat(lines, "\n")
	end

	function QA.static(opts)
		local result = import("static_analysis").run(opts)
		local ok = QA.post("static_analysis.json", result)
		return string.format("%s\nscripts analyzed: %d (third-party skipped: %d)\ndefects: %d, risks: %d, style: %d (static only; nothing was executed)\n%s",
			saved("static_analysis.json", ok), result.scriptsAnalyzed, result.thirdPartySkipped, result.counts.defect, result.counts.risk,
			result.counts.style, findingLines(result.findings, (opts and opts.limit) or 40)), result
	end

	function QA.remotes(opts)
		local result = import("remote_audit").run(opts)
		local ok = QA.post("remote_audit.json", result)
		local withHandler = 0
		for _, r in result.remotes do
			if #r.handlers > 0 then
				withHandler += 1
			end
		end
		return string.format("%s\nremotes: %d (%d with a server handler located)\nrisk findings: %d (static only; review the server handlers)\n%s",
			saved("remote_audit.json", ok), #result.remotes, withHandler, #result.findings, findingLines(result.findings, (opts and opts.limit) or 40)), result
	end

	function QA.ui(opts)
		editOnly()
		local result = import("ui_audit").sweep(opts)
		local ok = QA.post("ui_audit.json", result)
		local lines = {}
		for _, d in result.devices do
			table.insert(lines, string.format("%s viewport %dx%d: %s", d.device, d.viewport[1], d.viewport[2],
				d.ok and ((d.issueCount or 0) .. " issues") or ("FAILED " .. tostring(d.error))))
		end
		local seen = {}
		for _, i in result.issues do
			local key = i.kind .. "|" .. tostring(i.element)
			if not seen[key] then
				seen[key] = { issue = i, devices = {} }
				table.insert(seen, seen[key])
			end
			table.insert(seen[key].devices, i.device)
		end
		for idx = 1, math.min(#seen, 30) do
			local e = seen[idx]
			table.insert(lines, string.format("[%s %s] %s - %s (on %d device views)", e.issue.class, e.issue.kind, tostring(e.issue.element),
				e.issue.detail, #e.devices))
		end
		if result.restoredDefaultViewport == false then
			table.insert(lines, "WARNING: device simulation could not be reset; call StudioDeviceSimulatorService:StopSimulationAsync()")
		end
		return saved("ui_audit.json", ok) .. "\n" .. (result.blocked and ("BLOCKED: " .. result.blocked) or table.concat(lines, "\n")), result
	end

	-- Sources for selene / luau-lsp, written to qa/out/src by the bridge.
	function QA.exportSources()
		local batch, count, bytes = {}, 0, 0
		local sent = 0
		local function flush()
			if next(batch) == nil then
				return
			end
			local ok = pcall(function()
				HttpService:RequestAsync({ Url = env.bridge .. "/sources", Method = "POST",
					Headers = { ["Content-Type"] = "application/json" }, Body = HttpService:JSONEncode(batch) })
			end)
			if ok then
				sent += count
			end
			batch, count, bytes = {}, 0, 0
		end
		if not env.bridge then
			return "bridge not connected: cannot export sources"
		end
		-- A Rojo-style sourcemap of the scripts and their ancestors lets luau-lsp resolve
		-- requires between exported scripts. File names follow the bridge's sanitising rule.
		local function safe(name)
			local s = name:gsub("[^%w_ %-]", "_"):gsub("^%s+", ""):gsub("%s+$", "")
			return s == "" and "_" or s
		end
		local root = { name = "game", className = "DataModel", children = {} }
		local nodes = { [game] = root }
		local function nodeFor(inst)
			local n = nodes[inst]
			if not n then
				n = { name = inst.Name, className = inst.ClassName, children = {} }
				table.insert(nodeFor(inst.Parent).children, n)
				nodes[inst] = n
			end
			return n
		end
		for _, s in U.scripts() do
			local suffix = s.class == "LocalScript" and ".client.luau" or s.class == "Script" and ".server.luau" or ".luau"
			if utf8.len(s.source) then
				local segs = {}
				for seg in s.path:gmatch("[^%.]+") do
					table.insert(segs, safe(seg))
				end
				nodeFor(s.inst).filePaths = { table.concat(segs, "/") .. suffix }
				batch[s.path .. suffix] = s.source
				count += 1
				bytes += #s.source
				if bytes > 400000 then
					flush()
				end
			end
		end
		flush()
		local mapped = pcall(function()
			HttpService:RequestAsync({ Url = env.bridge .. "/sourcemap", Method = "POST",
				Headers = { ["Content-Type"] = "application/json" }, Body = HttpService:JSONEncode(root) })
		end)
		return "exported " .. sent .. " scripts to qa/out/src" .. (mapped and " with sourcemap.json" or " (sourcemap not written)")
			.. " (run scripts/static_tools.py on that folder)"
	end

	-- Install / uninstall ---------------------------------------------------------------------
	local function locations()
		local found = {}
		local sps = StarterPlayer:FindFirstChild("StarterPlayerScripts")
		for _, pair in { { ServerStorage, U.KIT }, { ReplicatedStorage, U.KIT .. "_Client" }, { ReplicatedStorage, U.NET },
			{ ServerScriptService, U.KIT .. "_Driver" }, { sps, U.KIT .. "_ClientAgent" } } do
			local inst = pair[1] and pair[1]:FindFirstChild(pair[2])
			if inst then
				table.insert(found, inst)
			end
		end
		return found
	end

	local LOADER = [[
local Loader = {}
local cache = {}
function Loader.import(name)
	local c = cache[name]
	if c then
		return c.value
	end
	local m = script.Parent:WaitForChild(name, 15)
	assert(m, "RobloxQA module missing: " .. name)
	c = {}
	cache[name] = c
	c.value = require(m)(Loader.import)
	return c.value
end
return Loader
]]

	local DRIVER = [[
-- roblox-qa test driver. Inert unless this session was started by the QA kit.
local Loader = require(game:GetService("ServerStorage"):WaitForChild("__RobloxQA"):WaitForChild("Loader"))
local U = Loader.import("util")
local cfg = U.config()
if not cfg then
	return
end
Loader.import("runtime_monitor").start()
if cfg.mode == "manual" then
	return
end
local STS = game:GetService("StudioTestService")
local finished = false
task.delay((cfg.timeout or 600) + 45, function()
	if not finished then
		finished = true
		pcall(STS.EndTest, STS, '{"error":"watchdog: the run exceeded its time budget and was stopped"}')
	end
end)
local ok, result = xpcall(function()
	return Loader.import("regression_runner").execute(cfg)
end, function(err)
	return tostring(err) .. "\n" .. debug.traceback()
end)
if finished then
	return
end
finished = true
if not ok then
	result = game:GetService("HttpService"):JSONEncode({ error = "runner crashed: " .. tostring(result) })
end
STS:EndTest(result)
]]

	local CLIENT = [[
-- roblox-qa client agent. Inert unless the server driver activates the kit.
local folder = game:GetService("ReplicatedStorage"):WaitForChild("__RobloxQA_Client", 30)
if folder then
	require(folder:WaitForChild("Loader")).import("client_agent").start()
end
]]

	local SHIM = [[
return require(script.Parent.Loader).import("%s").service
]]

	local function patchExpr(shim, service)
		return '(function() local k = game:GetService("ServerStorage"):FindFirstChild("__RobloxQA") local m = k and k:FindFirstChild("'
			.. shim .. '") if m then return require(m) end return game:GetService("' .. service .. '") end)()'
	end

	local function instrument(kitFolder, which)
		local backups = Instance.new("Folder")
		backups.Name = "Backups"
		backups.Parent = kitFolder
		local targets = {}
		if which.datastore then
			table.insert(targets, { "DataStoreService", "MockDataStoreService" })
		end
		if which.marketplace then
			table.insert(targets, { "MarketplaceService", "MockMarketplaceService" })
		end
		local patched = {}
		for _, s in U.scripts() do
			if s.side == "client" or s.thirdParty and false then
				continue
			end
			local src, total = s.source, 0
			for _, target in targets do
				local expr = patchExpr(target[2], target[1])
				local n
				src, n = src:gsub("game:GetService%(%s*[\"']" .. target[1] .. "[\"']%s*%)", function()
					return expr
				end)
				total += n
				src, n = src:gsub("game%." .. target[1] .. "%f[^%w_]", function()
					return expr
				end)
				total += n
			end
			if total > 0 then
				local b = Instance.new("ModuleScript")
				b.Name = "Backup" .. (#patched + 1)
				b.Source = s.source
				local ref = Instance.new("ObjectValue")
				ref.Name = "Target"
				ref.Value = s.inst
				ref.Parent = b
				b.Parent = backups
				s.inst.Source = src
				table.insert(patched, s.path .. " (" .. total .. ")")
			end
		end
		kitFolder:SetAttribute("Instrumented", U.json(which))
		return patched
	end

	local function restoreSources(kitFolder)
		local backups = kitFolder:FindFirstChild("Backups")
		local restored, lost = 0, {}
		if backups then
			for _, b in backups:GetChildren() do
				local ref = b:FindFirstChild("Target")
				local target = ref and ref.Value
				if target and target.Parent then
					target.Source = b.Source
					restored += 1
				else
					table.insert(lost, b.Name)
				end
			end
		end
		return restored, lost
	end

	function QA.installed()
		local folder = ServerStorage:FindFirstChild(U.KIT)
		if not folder then
			return false
		end
		return true, U.unjson(folder:GetAttribute("Instrumented") or "") or {}
	end

	-- opts: { instrument = true | { datastore = bool, marketplace = bool }, allowCloudPlace = bool }
	function QA.install(opts)
		opts = opts or {}
		editOnly()
		if QA.installed() then
			QA.uninstall()
		end
		local which = opts.instrument == true and { datastore = true, marketplace = true } or (opts.instrument or {})
		local wantsPatch = which.datastore or which.marketplace
		if wantsPatch and game.PlaceId ~= 0 and not opts.allowCloudPlace then
			error("refusing to instrument a cloud-saved place (PlaceId " .. game.PlaceId .. "): instrumentation rewrites script sources "
				.. "until uninstall. Work on a local copy (File > Save to File As) or pass allowCloudPlace = true.", 2)
		end
		local sources = env.sources
		local folder = Instance.new("Folder")
		folder.Name = U.KIT
		local function module(name, source, parent)
			local m = Instance.new("ModuleScript")
			m.Name = name
			m.Source = source
			m.Parent = parent
			return m
		end
		module("Loader", LOADER, folder)
		for name, source in sources do
			if not EDIT_ONLY[name] then
				module(name, source, folder)
			end
		end
		module("MockDataStoreService", SHIM:format("mock_datastore"), folder)
		module("MockMarketplaceService", SHIM:format("mock_marketplace"), folder)
		folder.Parent = ServerStorage

		local clientFolder = Instance.new("Folder")
		clientFolder.Name = U.KIT .. "_Client"
		module("Loader", LOADER, clientFolder)
		for _, name in CLIENT_MODULES do
			module(name, sources[name], clientFolder)
		end
		clientFolder.Parent = ReplicatedStorage

		local net = Instance.new("RemoteEvent")
		net.Name = U.NET
		net.Parent = ReplicatedStorage

		local driver = Instance.new("Script")
		driver.Name = U.KIT .. "_Driver"
		driver.Source = DRIVER
		driver.Parent = ServerScriptService

		local agent = Instance.new("LocalScript")
		agent.Name = U.KIT .. "_ClientAgent"
		agent.Source = CLIENT
		agent.Parent = StarterPlayer:WaitForChild("StarterPlayerScripts")

		local patched = {}
		if wantsPatch then
			patched = instrument(folder, which)
		end
		local lines = { "installed roblox-qa " .. U.VERSION .. " into the place (5 containers named __RobloxQA*)" }
		if wantsPatch then
			table.insert(lines, "instrumented " .. #patched .. " server scripts (service lookups redirected to mocks during QA runs only):")
			for _, p in patched do
				table.insert(lines, "  " .. p)
			end
			if #patched == 0 then
				table.insert(lines, "  none: no server script references the selected services by name")
			end
			table.insert(lines, "Do not save or publish until QA.uninstall() has restored the sources.")
		end
		if game.PlaceId ~= 0 then
			table.insert(lines, "WARNING: this place is saved to Roblox (PlaceId " .. game.PlaceId .. "). Run QA.uninstall() before saving or publishing.")
		end
		return table.concat(lines, "\n")
	end

	function QA.uninstall()
		editOnly()
		local folder = ServerStorage:FindFirstChild(U.KIT)
		local restored, lost = 0, {}
		if folder then
			restored, lost = restoreSources(folder)
		end
		local removed = 0
		for _ = 1, 3 do
			for _, inst in locations() do
				inst:Destroy()
				removed += 1
			end
		end
		local leftovers = 0
		for _, rootName in U.SCRIPT_ROOTS do
			for _, d in game:GetService(rootName):GetDescendants() do
				if d.Name:sub(1, #U.KIT) == U.KIT then
					leftovers += 1
				end
			end
		end
		return string.format("removed %d kit containers, restored %d instrumented scripts%s; kit instances remaining: %d", removed, restored,
			#lost > 0 and (" (" .. #lost .. " backups had no target: " .. table.concat(lost, ", ") .. ")") or "", leftovers)
	end

	-- Running -------------------------------------------------------------------------------
	local function summarize(result, runId)
		if result.error then
			return "RUN FAILED: " .. tostring(result.error)
		end
		local s = result.summary
		local lines = {
			string.format("run %s: %s", tostring(runId), result.run.verification),
			string.format("tests %d | passed %d | failed %d | error %d | timeout %d | skipped %d | blocked %d | xfail %d | xpass %d",
				s.total, s.passed, s.failed, s.error, s.timeout, s.skipped, s.blocked, s.xfail, s.xpass),
		}
		for _, t in result.tests do
			if t.status ~= "passed" then
				table.insert(lines, string.format("  %-8s %s%s", t.status, t.id, t.message and (" - " .. t.message:sub(1, 160)) or ""))
			end
		end
		if #result.findings > 0 then
			table.insert(lines, "findings:")
			for _, f in result.findings do
				table.insert(lines, string.format("  %s [%s %s] %s", f.id, f.severityHint or "?", f.confidence, f.title))
			end
		end
		local c = result.logs.serverCounts
		table.insert(lines, string.format("server log: %d script errors, %d warnings", c.scriptErrors, c.warnings))
		for _, l in result.limitations or {} do
			table.insert(lines, "limitation: " .. l)
		end
		return table.concat(lines, "\n")
	end
	QA.summarize = summarize

	local NET_PROPS = { "InboundNetworkMinDelayMs", "OutboundNetworkMinDelayMs", "InboundNetworkJitterMs", "OutboundNetworkJitterMs",
		"InboundNetworkLossPercent", "OutboundNetworkLossPercent" }

	-- cfg: { players, suites, tests, exclude, seed, timeout, testTimeout, profile, options, network = { delayMs, jitterMs, lossPercent } }
	function QA.run(cfg)
		cfg = cfg or {}
		editOnly()
		local isInstalled, instrumented = QA.installed()
		if not isInstalled then
			error("kit is not installed; call QA.install() first", 2)
		end
		if state.run and state.run.status == "running" then
			-- editOnly() passed, so no session is live: the earlier launch was cut off
			state.run.status, state.run.error = "aborted", "the session ended without returning a result"
		end
		cfg.runId = cfg.runId or os.date("!%Y%m%dT%H%M%SZ")
		cfg.players = math.clamp(cfg.players or 1, 1, 8)
		cfg.seed = cfg.seed or 1
		cfg.placeName = game.Name -- inside a session the DataModel is just called "Server"
		cfg.options = cfg.options or {}
		if not instrumented.datastore then
			cfg.options.datastore = false
		end
		if not instrumented.marketplace then
			cfg.options.marketplace = false
		end
		if cfg.profile == nil then
			local body = QA.fetch("/project/game_profile.json")
			cfg.profile = body and U.unjson(body) or nil
		end
		local run = { id = cfg.runId, status = "running", startedAt = os.clock(), players = cfg.players, budget = cfg.timeout or 600,
			profileLoaded = cfg.profile ~= nil }
		state.run = run
		local net, previous = nil, {}
		if cfg.network then
			net = settings().Network
			for _, p in NET_PROPS do
				previous[p] = (net :: any)[p]
			end
			local n = cfg.network
			pcall(function()
				net.InboundNetworkMinDelayMs = n.delayMs or 0
				net.OutboundNetworkMinDelayMs = n.delayMs or 0
				net.InboundNetworkJitterMs = n.jitterMs or 0
				net.OutboundNetworkJitterMs = n.jitterMs or 0
				net.InboundNetworkLossPercent = math.min(n.lossPercent or 0, 0.5)
				net.OutboundNetworkLossPercent = math.min(n.lossPercent or 0, 0.5)
			end)
		end
		local payload = U.json(cfg)
		local kitFolder = ServerStorage:FindFirstChild(U.KIT)
		task.spawn(function()
			local STS = game:GetService("StudioTestService")
			-- The token marks this launch only; see util.config.
			kitFolder:SetAttribute("RunToken", cfg.runId)
			task.delay(20, function()
				if kitFolder.Parent then
					kitFolder:SetAttribute("RunToken", nil)
				end
			end)
			local ok, res = pcall(function()
				return STS:ExecuteMultiplayerTestAsync(cfg.players, { robloxQA = payload })
			end)
			if kitFolder.Parent then
				kitFolder:SetAttribute("RunToken", nil)
			end
			if net then
				for p, v in previous do
					pcall(function()
						(net :: any)[p] = v
					end)
				end
			end
			run.durationSec = os.clock() - run.startedAt
			if not ok then
				run.status, run.error = "failed", tostring(res)
			elseif type(res) ~= "string" then
				run.status, run.error = "aborted", "the session ended without a result (stopped manually, or the driver did not start)"
			else
				local result = U.unjson(res)
				run.result = result or { error = "result was not valid JSON" }
				run.status = "finished"
				if cfg.network and result and result.run then
					result.run.network = cfg.network
					res = U.json(result)
				end
				run.saved = QA.post("results_" .. run.id .. ".json", res)
			end
			table.insert(state.history, run.id)
		end)
		return string.format("started run %s with %d client(s)%s%s; call shared.RobloxQA.wait(25) until it reports finished", run.id, cfg.players,
			run.profileLoaded and ", game profile loaded" or ", no game profile (generic tests only)",
			(instrumented.datastore or instrumented.marketplace) and ", mocks active" or "")
	end

	function QA.wait(seconds)
		local run = state.run
		if not run then
			return "no run started"
		end
		local t0 = os.clock()
		while run.status == "running" and os.clock() - t0 < (seconds or 20) do
			task.wait(0.25)
		end
		-- A session stopped from outside (Stop button, another tool) never returns a result and
		-- cannot be told apart from a live one here: EditModeActive stays true during a
		-- multi-client test. The budget is the only signal.
		if run.status == "running" and os.clock() - run.startedAt > (run.budget or 600) + 90 then
			run.status, run.error = "aborted", "no result within the run's time budget; the session was probably stopped from outside. "
				.. "If the next launch says a previous test is still in progress, start and stop a normal Play session once."
		end
		if run.status == "running" then
			return string.format("running (%.0fs elapsed)", os.clock() - run.startedAt)
		elseif run.status ~= "finished" then
			return run.status .. ": " .. tostring(run.error)
		end
		return string.format("finished in %.0fs; %s\n%s", run.durationSec, saved("results_" .. run.id .. ".json", run.saved), summarize(run.result, run.id))
	end

	function QA.result()
		return state.run and state.run.result or nil
	end

	-- For sessions started with the normal Play button: monitor and mocks on, no automatic tests.
	-- From the Server datamodel: require(game.ServerStorage.__RobloxQA.Loader).import("runtime_monitor").summary()
	function QA.manual(enable, options)
		local folder = ServerStorage:FindFirstChild(U.KIT)
		if not folder then
			error("kit is not installed", 2)
		end
		local _, instrumented = QA.installed()
		options = options or {}
		if not instrumented.datastore then
			options.datastore = false
		end
		if not instrumented.marketplace then
			options.marketplace = false
		end
		folder:SetAttribute("ManualConfig", enable ~= false and U.json({ mode = "manual", options = options }) or nil)
		return enable ~= false and "manual mode on: the next Play session records errors and uses any installed mocks" or "manual mode off"
	end

	-- Name prefixes of tooling to leave out of every audit (other skills' kits, debug folders).
	function QA.ignore(prefixes)
		shared.__RobloxQA_ignore = prefixes
		return "ignoring instances whose name starts with: " .. table.concat(U.IGNORE, ", ") .. (#prefixes > 0 and (", " .. table.concat(prefixes, ", ")) or "")
	end

	function QA.banner()
		local isInstalled, instrumented = QA.installed()
		return string.format("roblox-qa %s ready as shared.RobloxQA | bridge: %s | place: %s (PlaceId %d) | kit installed: %s%s",
			U.VERSION, env.bridge or "not connected", game.Name, game.PlaceId, tostring(isInstalled),
			isInstalled and (instrumented.datastore or instrumented.marketplace) and " (instrumented)" or "")
	end

	return QA
end
