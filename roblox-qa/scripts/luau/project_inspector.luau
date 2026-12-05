-- project_inspector: builds a draft game profile from the place open in Studio (Edit datamodel).
-- Everything here is evidence gathered from the tree and script sources; genre and system
-- guesses are labelled as guesses for the agent to confirm before planning tests.
return function(import)
	local U = import("util")
	local M = {}

	local SERVICES = {
		"DataStoreService", "MemoryStoreService", "MessagingService", "MarketplaceService", "TeleportService",
		"HttpService", "BadgeService", "TextChatService", "PathfindingService", "PhysicsService",
		"CollectionService", "PolicyService", "AnalyticsService", "SocialService", "GroupService",
		"ContextActionService", "UserInputService", "TweenService", "ProximityPromptService",
	}

	local LIBRARIES = {
		ProfileStore = "ProfileStore", ProfileService = "ProfileService", DataStore2 = "DataStore2",
		Knit = "Knit", TestEZ = "TestEZ", JestGlobals = "Jest", Jest = "Jest", Promise = "Promise",
		Signal = "Signal", Roact = "Roact", React = "React", Fusion = "Fusion", Rodux = "Rodux",
		Replica = "Replica", ReplicaService = "ReplicaService", Zap = "Zap", BridgeNet2 = "BridgeNet2",
		ByteNet = "ByteNet", Matter = "Matter", jecs = "jecs", Trove = "Trove", Janitor = "Janitor",
		Maid = "Maid", t = "t", Cmdr = "Cmdr", SimplePath = "SimplePath", FastCast = "FastCast",
	}

	local GENRES = {
		racing = { "checkpoint", "lap", "finishline", "race", "vehicleseat", "kart" },
		obby = { "obby", "checkpoint", "stage", "killbrick", "kill brick", "lava" },
		tycoon = { "tycoon", "dropper", "conveyor", "collector", "rebirth" },
		simulator = { "rebirth", "pets", "egg", "hatch", "multiplier", "backpack", "sell" },
		combat = { "takedamage", "weapon", "hitbox", "raycast", "ammo", "killstreak", "sword", "gun" },
		roundBased = { "intermission", "roundstart", "roundend", "lobby", "spectat", "mapvote", "votemap" },
		rpg = { "quest", "experience", "levelup", "inventory", "npc", "dialogue" },
		towerDefense = { "tower", "wave", "enemy", "placement", "upgrade" },
		horror = { "flashlight", "jumpscare", "monster", "sanity" },
		social = { "roleplay", "emote", "house", "job", "avatar" },
	}

	local STATE_WORDS = { "Intermission", "Lobby", "Voting", "Loading", "InProgress", "Playing", "RoundEnd",
		"GameOver", "Spectating", "Countdown", "Waiting" }

	local function count(haystack, needle)
		local n, pos = 0, 1
		while true do
			local s, e = haystack:find(needle, pos, true)
			if not s then
				return n
			end
			n += 1
			pos = e + 1
		end
	end

	function M.inspect(opts)
		opts = opts or {}
		local Players = game:GetService("Players")
		local StarterGui = game:GetService("StarterGui")
		local StarterPlayer = game:GetService("StarterPlayer")
		local scripts = U.scripts()

		local profile = {
			schema = "roblox-qa/game-profile@1",
			generatedBy = "project_inspector " .. U.VERSION,
			status = "draft-unconfirmed",
			place = { name = game.Name, placeId = game.PlaceId, universeId = game.GameId, creatorId = game.CreatorId },
		}

		-- Scripts ----------------------------------------------------------------------------
		local byClass, bySide, loc, third, allLower = {}, {}, 0, 0, {}
		local codes = {}
		for _, s in scripts do
			byClass[s.class] = (byClass[s.class] or 0) + 1
			bySide[s.side] = (bySide[s.side] or 0) + 1
			if s.thirdParty then
				third += 1
			else
				local _, n = s.source:gsub("\n", "\n")
				loc += n + 1
				local code = U.lex(s.source)
				codes[s] = code
				table.insert(allLower, code:lower())
			end
		end
		local corpus = table.concat(allLower, "\n")
		profile.scripts = { total = #scripts, byClass = byClass, bySide = bySide, linesOfCode = loc, thirdPartyScripts = third }

		-- Services and libraries ----------------------------------------------------------------
		local services = {}
		for _, svc in SERVICES do
			local users = {}
			for s, code in codes do
				if code:find(svc, 1, true) then
					table.insert(users, s.path)
				end
			end
			if #users > 0 then
				table.sort(users)
				services[svc] = { scriptCount = #users, scripts = { table.unpack(users, 1, 8) } }
			end
		end
		profile.services = services

		local libs = {}
		for _, s in scripts do
			local lib = LIBRARIES[s.inst.Name]
			if lib and s.class == "ModuleScript" then
				libs[lib] = libs[lib] or s.path
			end
		end
		profile.libraries = libs

		-- Platform and player settings ----------------------------------------------------------
		local function prop(inst, name)
			local ok, v = pcall(function()
				return inst[name]
			end)
			return ok and tostring(v) or nil
		end
		profile.server = {
			maxPlayers = Players.MaxPlayers,
			respawnTime = Players.RespawnTime,
			characterAutoLoads = Players.CharacterAutoLoads,
			streamingEnabled = prop(workspace, "StreamingEnabled"),
			signalBehavior = prop(workspace, "SignalBehavior"),
			rejectCharacterDeletions = prop(workspace, "RejectCharacterDeletions"),
			loadStringEnabled = prop(game:GetService("ServerScriptService"), "LoadStringEnabled"),
		}
		profile.platforms = {
			note = "Device availability is set on the Creator Hub and is not readable from Studio; "
				.. "these are in-place hints only.",
			screenOrientation = prop(StarterGui, "ScreenOrientation"),
			devTouchMovementMode = prop(StarterPlayer, "DevTouchMovementMode"),
			devComputerMovementMode = prop(StarterPlayer, "DevComputerMovementMode"),
			devTouchCameraMode = prop(StarterPlayer, "DevTouchCameraMovementMode"),
			usesTouchApis = corpus:find("touchenabled", 1, true) ~= nil or corpus:find("touchtap", 1, true) ~= nil,
			usesGamepadApis = corpus:find("gamepad", 1, true) ~= nil,
			usesContextActionService = services.ContextActionService ~= nil,
		}

		-- Remotes ------------------------------------------------------------------------------
		local remotes = {}
		for _, rootName in U.SCRIPT_ROOTS do
			local ok, root = pcall(game.GetService, game, rootName)
			if ok and root then
				for _, d in root:GetDescendants() do
					if (d:IsA("BaseRemoteEvent") or d:IsA("RemoteFunction")) and not U.isKit(d) then
						table.insert(remotes, { path = d:GetFullName(), class = d.ClassName, name = d.Name })
					end
				end
			end
		end
		table.sort(remotes, function(a, b)
			return a.path < b.path
		end)
		profile.remotes = remotes
		profile.remotesCreatedAtRuntime = count(corpus, 'instance.new("remoteevent"') + count(corpus, 'instance.new("remotefunction"')
			+ count(corpus, "instance.new('remoteevent'") + count(corpus, "instance.new('remotefunction'")

		-- World ---------------------------------------------------------------------------------
		local spawns, teams, seats, tools, npcs = 0, {}, 0, {}, 0
		for _, d in workspace:GetDescendants() do
			if d:IsA("SpawnLocation") then
				spawns += 1
			elseif d:IsA("VehicleSeat") then
				seats += 1
			elseif d:IsA("Humanoid") then
				npcs += 1
			end
		end
		for _, t in game:GetService("Teams"):GetChildren() do
			if t:IsA("Team") then
				table.insert(teams, { name = t.Name, autoAssignable = t.AutoAssignable })
			end
		end
		for _, t in game:GetService("StarterPack"):GetChildren() do
			table.insert(tools, t.Name)
		end
		profile.world = { spawnLocations = spawns, teams = teams, vehicleSeats = seats, starterPackTools = tools, humanoidsInWorkspace = npcs }

		-- UI -----------------------------------------------------------------------------------
		local guis = {}
		for _, g in StarterGui:GetChildren() do
			if g:IsA("ScreenGui") then
				local buttons = 0
				for _, d in g:GetDescendants() do
					if d:IsA("GuiButton") then
						buttons += 1
					end
				end
				table.insert(guis, {
					name = g.Name, enabled = g.Enabled, resetOnSpawn = g.ResetOnSpawn,
					ignoreGuiInset = g.IgnoreGuiInset, screenInsets = prop(g, "ScreenInsets"), buttons = buttons,
				})
			end
		end
		profile.ui = { screenGuis = guis, guiBuiltAtRuntime = corpus:find('instance.new("screengui"', 1, true) ~= nil }

		-- Systems (evidence = keyword hits in first-party code) ----------------------------------
		local function hits(words)
			local total, found = 0, {}
			for _, w in words do
				local c = count(corpus, w)
				if c > 0 then
					total += c
					table.insert(found, w .. "x" .. c)
				end
			end
			return total, found
		end
		local systems = {}
		local function system(name, present, evidence)
			systems[name] = { present = present, evidence = evidence }
		end
		system("persistence", services.DataStoreService ~= nil or libs.ProfileStore ~= nil or libs.ProfileService ~= nil
			or libs.DataStore2 ~= nil, { dataStoreScripts = services.DataStoreService and services.DataStoreService.scripts,
			usesUpdateAsync = corpus:find("updateasync", 1, true) ~= nil, usesSetAsync = corpus:find(":setasync", 1, true) ~= nil,
			usesBindToClose = corpus:find("bindtoclose", 1, true) ~= nil,
			library = libs.ProfileStore and "ProfileStore" or libs.ProfileService and "ProfileService" or libs.DataStore2 and "DataStore2" or nil })
		system("monetization", services.MarketplaceService ~= nil, {
			processReceipt = corpus:find("processreceipt", 1, true) ~= nil,
			bindReceiptHandler = corpus:find("bindreceipthandler", 1, true) ~= nil,
			gamePasses = corpus:find("userownsgamepassasync", 1, true) ~= nil,
			subscriptions = corpus:find("subscription", 1, true) ~= nil,
			promptCalls = count(corpus, "promptproductpurchase") + count(corpus, "promptgamepasspurchase") + count(corpus, "promptbulkpurchase"),
		})
		for name, words in {
			economy = { "leaderstats", "coins", "cash", "gems", "currency", "money" },
			inventory = { "inventory", "backpack", "equip", "unequip" },
			combat = { "takedamage", "damage", "hitbox", "cooldown", "weapon" },
			rounds = { "intermission", "roundstart", "round", "lobby", "spectat" },
			progression = { "level", "experience", "xp", "rebirth", "quest", "dailyreward", "daily" },
			trading = { "trade", "tradeoffer" },
			racing = { "checkpoint", "lap", "finish" },
			vehicles = { "vehicleseat", "throttle", "steer" },
			teleport = { "teleportservice", "teleportasync", "reserveserver" },
		} do
			local total, found = hits(words)
			system(name, total >= 3, found)
		end
		profile.systems = systems

		local genreScores = {}
		for genre, words in GENRES do
			local total, found = hits(words)
			if total > 0 then
				table.insert(genreScores, { genre = genre, score = total, evidence = found })
			end
		end
		table.sort(genreScores, function(a, b)
			return a.score > b.score
		end)
		profile.genreGuess = { note = "keyword frequency only; confirm by reading the core loop", candidates = { table.unpack(genreScores, 1, 4) } }

		-- State machine candidates ---------------------------------------------------------------
		local states = {}
		for _, rootName in { "ReplicatedStorage", "Workspace", "ServerStorage" } do
			for _, d in game:GetService(rootName):GetDescendants() do
				if d:IsA("StringValue") and not U.isKit(d) then
					local lower = d.Name:lower()
					if lower:find("state") or lower:find("status") or lower:find("phase") or lower:find("round") then
						table.insert(states, { path = d:GetFullName(), kind = "StringValue", value = d.Value })
					end
				end
			end
		end
		local words = {}
		for _, w in STATE_WORDS do
			if corpus:find('"' .. w:lower() .. '"', 1, true) then
				table.insert(words, w)
			end
		end
		profile.stateMachineCandidates = { instances = states, stateStringsInCode = words,
			attributesNamedState = corpus:find('setattribute("state"', 1, true) ~= nil or corpus:find('setattribute("gamestate"', 1, true) ~= nil }

		-- External dependencies ------------------------------------------------------------------
		local externals = {}
		for s, code in codes do
			for id in code:gmatch("require%(%s*(%d+)%s*%)") do
				table.insert(externals, { kind = "require-by-asset-id", id = id, script = s.path })
			end
			for url in code:gmatch("[\"'](https?://[^\"']+)[\"']") do
				table.insert(externals, { kind = "http-url", url = url, script = s.path })
			end
		end
		profile.externalDependencies = externals

		-- Existing test infrastructure -----------------------------------------------------------
		local specs = {}
		for _, s in scripts do
			local n = s.inst.Name
			if n:match("%.spec$") or n:match("_spec$") or n:match("%.test$") or n:match("_Test$") then
				table.insert(specs, s.path)
			end
		end
		local qaTests = {}
		for _, parent in { game:GetService("ServerStorage"), game:GetService("ServerScriptService") } do
			local f = parent:FindFirstChild("QATests")
			if f then
				for _, d in f:GetDescendants() do
					if d:IsA("ModuleScript") then
						table.insert(qaTests, d:GetFullName())
					end
				end
			end
		end
		profile.testInfrastructure = {
			framework = libs.Jest and "Jest" or libs.TestEZ and "TestEZ" or nil,
			specModules = specs,
			builtInUnitTestHarness = game:GetService("ServerStorage"):FindFirstChild("UnitTest") ~= nil,
			robloxQaTests = qaTests,
		}

		-- Fields the agent fills in after reading the code (see schemas/game_profile.json) --------
		profile.confirmed = {
			genre = nil, coreLoop = nil, remotes = {}, stateMachines = {}, currencies = {}, racing = nil,
			temporaryState = {}, notes = {},
		}
		return profile
	end

	return M
end
