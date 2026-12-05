local Players = game:GetService("Players")
local stats = {}
local history = {}
local MAX_HISTORY = 200

Players.PlayerAdded:Connect(function(player)
	stats[player.UserId] = { kills = 0, joined = os.time() }
end)
Players.PlayerRemoving:Connect(function(player)
	stats[player.UserId] = nil
end)

game.ReplicatedStorage.Remotes.Kill.OnServerEvent:Connect(function(player)
	stats[player.UserId].kills += 1
	table.insert(history, { who = player.Name, at = os.clock() })
	if #history > MAX_HISTORY then
		table.remove(history, 1)
	end
end)
