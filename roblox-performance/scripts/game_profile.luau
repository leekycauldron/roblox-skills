--!nonstrict
-- Builds the game-specific performance profile (schemas/performance_profile.json).
-- Everything it can read is filled in with a provenance label. Fields that only
-- a human or a code read-through can answer are emitted as
-- { value = null, provenance = "assumption" } for the agent to complete.

local Players = game:GetService("Players")
local RunService = game:GetService("RunService")
local StarterPlayer = game:GetService("StarterPlayer")

local Util = require(script.Parent.Util)

local GameProfile = {}

local function field(value, provenance, note)
	return { value = value, provenance = provenance, note = note }
end

local function read(inst, prop)
	local v, ok = Util.safeGet(inst, prop)
	if not ok then
		return field(nil, Util.Provenance.Unavailable)
	end
	return field(if typeof(v) == "EnumItem" then v.Name else v, Util.Provenance.Config)
end

function GameProfile.run(args)
	args = args or {}
	local running = RunService:IsRunning()

	local remotes = { RemoteEvent = 0, UnreliableRemoteEvent = 0, RemoteFunction = 0, BindableEvent = 0 }
	local scripts = { Script = 0, LocalScript = 0, ModuleScript = 0 }
	local humanoids, tools, sounds, seats, proximityPrompts = 0, 0, 0, 0, 0
	local actors = 0
	Util.forEachDescendant(Util.defaultRoots(), function(inst)
		if Util.isPerfKit(inst) then
			return
		end
		local cn = inst.ClassName
		if remotes[cn] ~= nil then
			remotes[cn] += 1
		elseif scripts[cn] ~= nil then
			scripts[cn] += 1
		elseif cn == "Humanoid" then
			humanoids += 1
		elseif cn == "Tool" then
			tools += 1
		elseif cn == "Sound" then
			sounds += 1
		elseif cn == "VehicleSeat" then
			seats += 1
		elseif cn == "ProximityPrompt" then
			proximityPrompts += 1
		elseif cn == "Actor" then
			actors += 1
		end
	end)

	local streaming = require(script.Parent.StreamingAudit).run({ top = 5 })

	local lighting = {}
	local Lighting = game:GetService("Lighting")
	for _, prop in { "Technology", "LightingStyle", "PrioritizeLightingQuality", "GlobalShadows", "EnvironmentDiffuseScale", "EnvironmentSpecularScale" } do
		lighting[prop] = read(Lighting, prop)
	end

	local movement = {}
	for _, prop in
		{
			"CharacterWalkSpeed",
			"CharacterJumpHeight",
			"CharacterJumpPower",
			"CharacterUseJumpPower",
			"CameraMaxZoomDistance",
			"CameraMode",
			"DevComputerCameraMovementMode",
			"DevTouchCameraMovementMode",
			"DevComputerMovementMode",
			"DevTouchMovementMode",
			"LoadCharacterAppearance",
			"EnableDynamicHeads",
		}
	do
		movement[prop] = read(StarterPlayer, prop)
	end
	movement.customStarterCharacter = field(StarterPlayer:FindFirstChild("StarterCharacter") ~= nil, Util.Provenance.Static)
	local characterScripts = StarterPlayer:FindFirstChildOfClass("StarterCharacterScripts")
	local playerScripts = StarterPlayer:FindFirstChildOfClass("StarterPlayerScripts")
	movement.starterCharacterScripts = field(if characterScripts then #characterScripts:GetDescendants() else 0, Util.Provenance.Static)
	movement.starterPlayerScripts = field(if playerScripts then #playerScripts:GetDescendants() else 0, Util.Provenance.Static)
	movement.customPlayerModule = field(
		playerScripts ~= nil and playerScripts:FindFirstChild("PlayerModule") ~= nil,
		Util.Provenance.Static,
		"true means the default control/camera scripts are overridden in StarterPlayerScripts"
	)

	local env = {
		context = field(Util.contextName(), Util.Provenance.Measured),
		isStudio = field(RunService:IsStudio(), Util.Provenance.Measured),
		placeId = field(game.PlaceId, Util.Provenance.Config),
		placeVersion = field(game.PlaceVersion, Util.Provenance.Config),
		gameId = field(game.GameId, Util.Provenance.Config),
		playersNow = field(if running then #Players:GetPlayers() else nil, if running then Util.Provenance.Measured else Util.Provenance.Unavailable),
	}

	local assumption = Util.Provenance.Assumption
	local profile = {
		schema = "perfkit.performance_profile/1",
		genre = field(args.genre, assumption, "one of the genre presets in assets/budgets/presets.json"),
		environment = env,
		population = {
			maxPlayers = field(Players.MaxPlayers, Util.Provenance.Config),
			respawnTime = read(Players, "RespawnTime"),
			characterAutoLoads = read(Players, "CharacterAutoLoads"),
		},
		targetDevices = field(args.targetDevices, assumption, "e.g. low-end mobile, mid mobile, desktop, console"),
		expected = {
			concurrentNpcs = field(args.concurrentNpcs, assumption, string.format("%d Humanoids exist in authored services now (templates included)", humanoids)),
			concurrentProjectiles = field(args.concurrentProjectiles, assumption),
			simultaneousAbilities = field(args.simultaneousAbilities, assumption),
			visibleInstances = field(args.visibleInstances, assumption),
			sessionMinutes = field(args.sessionMinutes, assumption),
			latencyCriticalActions = field(args.latencyCriticalActions, assumption, "inputs that must feel instant: e.g. firing, dodge, movement"),
		},
		world = {
			mapExtent = streaming.mapExtent,
			workspaceParts = field(streaming.workspaceParts, Util.Provenance.Static),
			spawnLocations = field(#streaming.spawnLocations, Util.Provenance.Static),
			gravity = field(workspace.Gravity, Util.Provenance.Config),
			physicsSteppingMethod = read(workspace, "PhysicsSteppingMethod"),
			terrain = field(workspace:FindFirstChildOfClass("Terrain") ~= nil, Util.Provenance.Static),
		},
		streaming = streaming.config,
		streamingUnavailable = streaming.unavailable,
		lighting = lighting,
		network = {
			remoteEvents = field(remotes.RemoteEvent, Util.Provenance.Static),
			unreliableRemoteEvents = field(remotes.UnreliableRemoteEvent, Util.Provenance.Static),
			remoteFunctions = field(remotes.RemoteFunction, Util.Provenance.Static),
			architecture = field(args.networkArchitecture, assumption, "describe after reading the code: authority model, replication approach, networking library"),
		},
		characters = movement,
		code = {
			serverScripts = field(scripts.Script, Util.Provenance.Static),
			localScripts = field(scripts.LocalScript, Util.Provenance.Static),
			moduleScripts = field(scripts.ModuleScript, Util.Provenance.Static),
			actors = field(actors, Util.Provenance.Static, "Actor instances indicate Parallel Luau use"),
		},
		content = {
			humanoids = field(humanoids, Util.Provenance.Static),
			tools = field(tools, Util.Provenance.Static),
			sounds = field(sounds, Util.Provenance.Static),
			vehicleSeats = field(seats, Util.Provenance.Static),
			proximityPrompts = field(proximityPrompts, Util.Provenance.Static),
		},
		physicsComplexity = field(args.physicsComplexity, assumption, "low / medium / high; see the physics audit for counts"),
		camera = field(args.camera, assumption, "describe custom camera systems found in code"),
		todo = {
			"Fill every field whose provenance is 'assumption' from the code, the design docs or the developer.",
			"Run the audits and a baseline profile before judging any of these numbers.",
		},
	}
	return profile
end

return GameProfile
