-- BUG: every NPC checks the distance to every player, every 0.1 s, via full scans.
local Players = game:GetService("Players")

while true do
	for _, npc in workspace.Enemies:GetChildren() do
		for _, player in Players:GetPlayers() do
			local character = player.Character
			if character and (character.PrimaryPart.Position - npc.PrimaryPart.Position).Magnitude < 60 then
				npc:SetAttribute("Target", player.UserId)
			end
		end
	end
	task.wait(0.1)
end
