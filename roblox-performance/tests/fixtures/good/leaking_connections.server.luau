local Players = game:GetService("Players")

Players.PlayerAdded:Connect(function(player)
	player.CharacterAdded:Connect(function(character)
		local humanoid = character:WaitForChild("Humanoid")
		local conn
		conn = humanoid.Died:Connect(function()
			character:SetAttribute("Alive", false)
			conn:Disconnect()
		end)
		character:SetAttribute("Alive", true)
	end)
end)
