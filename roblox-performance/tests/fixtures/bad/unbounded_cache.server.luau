-- BUG: per-player stats are never removed when the player leaves.
local Players = game:GetService("Players")
local stats = {}
local history = {}

Players.PlayerAdded:Connect(function(player)
	stats[player.UserId] = { kills = 0, joined = os.time() }
end)

game.ReplicatedStorage.Remotes.Kill.OnServerEvent:Connect(function(player)
	stats[player.UserId].kills += 1
	table.insert(history, { who = player.Name, at = os.clock() })
end)
