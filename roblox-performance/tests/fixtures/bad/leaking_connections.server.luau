-- BUG: a Heartbeat connection per character, never disconnected.
local Players = game:GetService("Players")
local RunService = game:GetService("RunService")

Players.PlayerAdded:Connect(function(player)
	player.CharacterAdded:Connect(function(character)
		RunService.Heartbeat:Connect(function(dt)
			local humanoid = character:FindFirstChildOfClass("Humanoid")
			if humanoid then
				humanoid:SetAttribute("Alive", humanoid.Health > 0)
			end
		end)
	end)
end)
