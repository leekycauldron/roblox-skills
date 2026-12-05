-- Deliberately vulnerable example for exploit_analyzer.py. Do not copy into a game.
local ReplicatedStorage = game:GetService("ReplicatedStorage")
local Players = game:GetService("Players")

local Remotes = ReplicatedStorage:WaitForChild("Remotes")
local Config = require(ReplicatedStorage.Shared.Config)

local AddCoins = Remotes:WaitForChild("AddCoins")
local BuyItem = Remotes:WaitForChild("BuyItem")
local SellItem = Remotes:WaitForChild("SellItem")
local ClaimDaily = Remotes:WaitForChild("ClaimDaily")
local ClaimOffline = Remotes:WaitForChild("ClaimOffline")
local AdminGive = Remotes:WaitForChild("AdminGive")
local TradeRequest = Remotes:WaitForChild("TradeRequest")

-- Currency duplication: the client says how many coins it earned.
AddCoins.OnServerEvent:Connect(function(player, amount)
	local stats = player:FindFirstChild("leaderstats")
	stats.Coins.Value += amount
end)

-- Negative quantity turns a purchase into a payout.
BuyItem.OnServerEvent:Connect(function(player, itemName, quantity)
	local item = Config.Items[itemName]
	if not item then
		return
	end
	if quantity > 99 then
		return
	end
	local total = item.Price * quantity
	local coins = player.leaderstats.Coins
	if coins.Value >= total then
		coins.Value -= total
		player.Inventory[itemName].Value += quantity
	end
end)

-- The client supplies the sale price.
SellItem.OnServerEvent:Connect(function(player, itemName, price)
	local owned = player.Inventory:FindFirstChild(itemName)
	if owned and owned.Value > 0 then
		owned.Value -= 1
		player.leaderstats.Coins.Value += price
	end
end)

-- Can be fired repeatedly: nothing records the claim.
ClaimDaily.OnServerEvent:Connect(function(player)
	player.leaderstats.Coins.Value += Config.DailyReward
end)

-- Offline income from a client-supplied duration.
ClaimOffline.OnServerEvent:Connect(function(player, elapsedSeconds)
	local income = player:GetAttribute("IncomePerSecond") or 1
	player.leaderstats.Coins.Value += income * elapsedSeconds * Config.OfflineRate
end)

-- No permission check at all.
AdminGive.OnServerEvent:Connect(function(player, targetName, coins)
	local target = Players:FindFirstChild(targetName)
	if target then
		target.leaderstats.Coins.Value += coins
	end
end)

-- One-step trade with no confirmation.
TradeRequest.OnServerEvent:Connect(function(player, otherName, itemName)
	local other = Players:FindFirstChild(otherName)
	if other and player.Inventory[itemName].Value > 0 then
		player.Inventory[itemName].Value -= 1
		other.Inventory[itemName].Value += 1
	end
end)
