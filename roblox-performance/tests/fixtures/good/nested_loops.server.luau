local SpatialHash = require(script.Parent.SpatialHash)
local Players = game:GetService("Players")

local grid = SpatialHash.new(64)

local function refreshPlayers()
	for _, player in Players:GetPlayers() do
		local root = player.Character and player.Character.PrimaryPart
		if root then
			grid:set(player.UserId, root.Position)
		end
	end
end

local function retarget(npc)
	local target = grid:nearest(npc.PrimaryPart.Position, 60)
	npc:SetAttribute("Target", target)
end

return { refreshPlayers = refreshPlayers, retarget = retarget }
