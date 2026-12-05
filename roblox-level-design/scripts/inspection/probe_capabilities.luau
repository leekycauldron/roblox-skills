--!rld probe: READ-ONLY. What this Studio session supports, plus measured game settings for the game profile.
--#include ../studio/common.luau
-- Config: root (default "Workspace")
local RunService = game:GetService("RunService")
local Lighting = game:GetService("Lighting")
local StarterPlayer = game:GetService("StarterPlayer")
local Teams = game:GetService("Teams")
local PathfindingService = game:GetService("PathfindingService")

local out = { capabilities = {}, settings = {}, structure = {}, tags = {}, profile_fragment = {} }
local cap = out.capabilities

cap.is_edit = RunService:IsEdit()
cap.is_running = RunService:IsRunning()
cap.is_server = RunService:IsServer()
cap.loadstring = pcall(function()
	return loadstring("return 1")()
end)
shared.__RLD_probe = (shared.__RLD_probe or 0) + 1
cap.shared_persists_between_calls = shared.__RLD_probe > 1 -- true from the second run onwards
cap.http_enabled = HttpService.HttpEnabled
do
	local ok, err = pcall(function()
		local path = PathfindingService:CreatePath({ AgentRadius = 2, AgentHeight = 5 })
		local origin = Vector3.new(0, 5, 0)
		path:ComputeAsync(origin, origin + Vector3.new(8, 0, 0))
		return path.Status.Name
	end)
	cap.pathfinding_callable = ok
	cap.pathfinding_note = ok and "ComputeAsync ran (status depends on geometry at the origin)" or tostring(err)
end

local function prop(inst, name)
	local ok, v = pcall(function()
		return inst[name]
	end)
	if not ok then
		return nil
	end
	if typeof(v) == "EnumItem" then
		return v.Name
	elseif typeof(v) == "Color3" then
		return { math.round(v.R * 255), math.round(v.G * 255), math.round(v.B * 255) }
	elseif typeof(v) == "number" then
		return RLD.round(v, 3)
	end
	return v
end

out.settings.workspace = {
	Gravity = prop(workspace, "Gravity"), StreamingEnabled = prop(workspace, "StreamingEnabled"),
	StreamingMinRadius = prop(workspace, "StreamingMinRadius"), StreamingTargetRadius = prop(workspace, "StreamingTargetRadius"),
	StreamOutBehavior = prop(workspace, "StreamOutBehavior"), ModelStreamingBehavior = prop(workspace, "ModelStreamingBehavior"),
	FallenPartsDestroyHeight = prop(workspace, "FallenPartsDestroyHeight"),
}
out.settings.character = {
	CharacterWalkSpeed = prop(StarterPlayer, "CharacterWalkSpeed"), CharacterJumpHeight = prop(StarterPlayer, "CharacterJumpHeight"),
	CharacterJumpPower = prop(StarterPlayer, "CharacterJumpPower"), CharacterUseJumpPower = prop(StarterPlayer, "CharacterUseJumpPower"),
	CharacterMaxSlopeAngle = prop(StarterPlayer, "CharacterMaxSlopeAngle"), CameraMode = prop(StarterPlayer, "CameraMode"),
	CameraMaxZoomDistance = prop(StarterPlayer, "CameraMaxZoomDistance"), DevTouchMovementMode = prop(StarterPlayer, "DevTouchMovementMode"),
	has_starter_character = StarterPlayer:FindFirstChild("StarterCharacter") ~= nil,
}
out.settings.camera = { FieldOfView = workspace.CurrentCamera and prop(workspace.CurrentCamera, "FieldOfView") or nil }
out.settings.lighting = {
	LightingStyle = prop(Lighting, "LightingStyle"), Technology = prop(Lighting, "Technology"), Brightness = prop(Lighting, "Brightness"),
	ClockTime = prop(Lighting, "ClockTime"), Ambient = prop(Lighting, "Ambient"), OutdoorAmbient = prop(Lighting, "OutdoorAmbient"),
	GlobalShadows = prop(Lighting, "GlobalShadows"), ExposureCompensation = prop(Lighting, "ExposureCompensation"),
	EnvironmentDiffuseScale = prop(Lighting, "EnvironmentDiffuseScale"), EnvironmentSpecularScale = prop(Lighting, "EnvironmentSpecularScale"),
	effects = {},
}
for _, ch in Lighting:GetChildren() do
	table.insert(out.settings.lighting.effects, ch.ClassName)
end
out.settings.teams = {}
for _, t in Teams:GetTeams() do
	table.insert(out.settings.teams, { name = t.Name, color = t.TeamColor.Name, auto_assignable = t.AutoAssignable })
end
out.settings.max_players = game:GetService("Players").MaxPlayers

-- measured rig, when a StarterCharacter or a live character exists
local rig = StarterPlayer:FindFirstChild("StarterCharacter")
if not rig then
	for _, plr in game:GetService("Players"):GetPlayers() do
		rig = plr.Character or rig
	end
end
if rig and rig:IsA("Model") then
	local _, size = rig:GetBoundingBox()
	local hum = rig:FindFirstChildOfClass("Humanoid")
	out.settings.rig = {
		source = rig:GetFullName(), bounding_height = RLD.round(size.Y), bounding_width = RLD.round(size.X), bounding_depth = RLD.round(size.Z),
		HipHeight = hum and RLD.round(hum.HipHeight) or nil, WalkSpeed = hum and hum.WalkSpeed or nil,
		JumpHeight = hum and hum.JumpHeight or nil, JumpPower = hum and hum.JumpPower or nil, UseJumpPower = hum and hum.UseJumpPower or nil,
		RigType = hum and hum.RigType.Name or nil,
	}
end

-- structure: top-level children of the root with part counts
local root = RLD.resolve(RLD.cfg("root", "Workspace")) or workspace
for _, ch in root:GetChildren() do
	local parts = 0
	if not ch:IsA("Terrain") and not ch:IsA("Camera") then
		for _, d in ch:GetDescendants() do
			if d:IsA("BasePart") then
				parts += 1
			end
		end
		if ch:IsA("BasePart") then
			parts += 1
		end
		table.insert(out.structure, { name = ch.Name, class = ch.ClassName, baseparts = parts })
	end
end
table.sort(out.structure, function(a, b)
	return a.baseparts > b.baseparts
end)
while #out.structure > 40 do
	table.remove(out.structure)
end
for _, tag in CollectionService:GetAllTags() do
	out.tags[tag] = #CollectionService:GetTagged(tag)
end
local spawns = 0
for _, d in workspace:GetDescendants() do
	if d:IsA("SpawnLocation") then
		spawns += 1
	end
end
out.settings.spawn_locations = spawns
do
	local okT, cells = pcall(function()
		return workspace.Terrain:CountCells()
	end)
	out.settings.terrain_cells = okT and cells or nil
end

-- profile fragment with provenance (merge into your game profile JSON)
local ch = out.settings.character
local useJP = ch.CharacterUseJumpPower
local g = workspace.Gravity
local jumpH = ch.CharacterJumpHeight
if useJP and ch.CharacterJumpPower then
	jumpH = RLD.round(ch.CharacterJumpPower ^ 2 / (2 * g), 2)
end
local function measured(v, evidence)
	return { value = v, source = "measured", evidence = evidence }
end
out.profile_fragment = {
	world = { gravity = measured(g, "Workspace.Gravity") },
	players = { max = measured(out.settings.max_players, "Players.MaxPlayers") },
	camera = { fov = measured(out.settings.camera.FieldOfView, "Workspace.CurrentCamera.FieldOfView") },
	archetypes = { {
		name = "default",
		walk_speed = measured(ch.CharacterWalkSpeed, "StarterPlayer.CharacterWalkSpeed"),
		jump_height = measured(jumpH, useJP and "JumpPower^2 / (2*Gravity) because CharacterUseJumpPower is true" or "StarterPlayer.CharacterJumpHeight"),
		max_slope = measured(ch.CharacterMaxSlopeAngle, "StarterPlayer.CharacterMaxSlopeAngle"),
		height = out.settings.rig and measured(out.settings.rig.bounding_height, "bounding box of " .. out.settings.rig.source) or nil,
	} },
	note = "Scripts may override these at runtime (sprint, custom controllers). Search the code for WalkSpeed / JumpPower / JumpHeight and confirm in Play mode with the playtest probe.",
}
return RLD.emit("probe", out)
