local PathfindingService = game:GetService("PathfindingService")

local Npc = {}
Npc.__index = Npc

function Npc.new(model)
	local self = setmetatable({ model = model, path = PathfindingService:CreatePath(), stale = true }, Npc)
	self.path.Blocked:Connect(function()
		self.stale = true
	end)
	return self
end

function Npc:think(goal)
	if self.stale then
		self.stale = false
		self.path:ComputeAsync(self.model.PrimaryPart.Position, goal)
	end
end

return Npc
