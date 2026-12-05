--[[ remove_fixture: delete everything build_fixture.luau created and restore Players.RespawnTime.
Datamodel: Edit. Returns what it removed, so the cleanup can be verified.
]]
local RunService = game:GetService("RunService")
if RunService:IsRunning() then
	return "remove_fixture must run in the Edit datamodel (stop the playtest first)."
end
local NAME = "GameFeelFixture"
local Players = game:GetService("Players")
local removed = {}
local restore
local worldFolder = workspace:FindFirstChild(NAME)
if worldFolder then
	restore = worldFolder:GetAttribute("OriginalRespawnTime")
end
local starterScripts = game:GetService("StarterPlayer"):FindFirstChildOfClass("StarterPlayerScripts")
for _, parent in { workspace, game:GetService("ServerScriptService"), game:GetService("ReplicatedStorage"), game:GetService("StarterGui"), game:GetService("SoundService"), starterScripts } do
	for _, child in parent:GetChildren() do
		if child.Name == NAME or child.Name == NAME .. "Client" then
			table.insert(removed, child:GetFullName())
			child:Destroy()
		end
	end
end
if type(restore) == "number" then
	Players.RespawnTime = restore
end
local left = 0
for _, service in { workspace, game:GetService("ServerScriptService"), game:GetService("ReplicatedStorage"), game:GetService("StarterGui"), game:GetService("SoundService"), game:GetService("StarterPlayer") } do
	for _, inst in service:GetDescendants() do
		if string.find(inst.Name, NAME, 1, true) then
			left += 1
		end
	end
end
return "removed " .. #removed .. " object(s): " .. table.concat(removed, ", ") .. "; remaining fixture objects: " .. left .. "; Players.RespawnTime = " .. Players.RespawnTime
