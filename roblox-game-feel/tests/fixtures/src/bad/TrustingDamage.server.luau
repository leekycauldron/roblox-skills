-- FIXTURE (deliberately broken): the server applies whatever damage the client sends.
local ReplicatedStorage = game:GetService("ReplicatedStorage")
local hitRemote = ReplicatedStorage:WaitForChild("Hit")

hitRemote.OnServerEvent:Connect(function(player, targetHumanoid, damage)
	if targetHumanoid then
		targetHumanoid:TakeDamage(damage)
	end
end)
