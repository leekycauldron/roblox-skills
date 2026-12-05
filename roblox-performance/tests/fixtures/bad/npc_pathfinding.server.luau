-- BUG: every NPC recomputes a brand-new path every pass.
local PathfindingService = game:GetService("PathfindingService")

while task.wait(0.05) do
	for _, npc in workspace.Enemies:GetChildren() do
		local path = PathfindingService:CreatePath()
		path:ComputeAsync(npc.PrimaryPart.Position, workspace.Goal.Position)
		local waypoints = path:GetWaypoints()
		if waypoints[2] then
			npc.Humanoid:MoveTo(waypoints[2].Position)
		end
	end
end
