-- Deliberately vulnerable example for exploit_analyzer.py. Do not copy into a game.
local DataStoreService = game:GetService("DataStoreService")
local Players = game:GetService("Players")

local store = DataStoreService:GetDataStore("PlayerData")
local DEFAULT_DATA = { Coins = 0, Gems = 0, Rebirths = 0 }

Players.PlayerAdded:Connect(function(player)
	-- A failed request and a brand-new player look the same here.
	local data = store:GetAsync("player_" .. player.UserId) or DEFAULT_DATA

	local leaderstats = Instance.new("Folder")
	leaderstats.Name = "leaderstats"
	leaderstats.Parent = player

	local coins = Instance.new("IntValue")
	coins.Name = "Coins"
	coins.Value = data.Coins
	coins.Parent = leaderstats

	local rebirths = Instance.new("IntValue")
	rebirths.Name = "Rebirths"
	rebirths.Value = data.Rebirths
	rebirths.Parent = leaderstats
end)

Players.PlayerRemoving:Connect(function(player)
	-- Overwrites whatever another server may have written.
	store:SetAsync("player_" .. player.UserId, {
		Coins = player.leaderstats.Coins.Value,
		Rebirths = player.leaderstats.Rebirths.Value,
	})
end)

local function rebirthCost(count)
	return math.floor(1000000 * 5 ^ count)
end

return rebirthCost
