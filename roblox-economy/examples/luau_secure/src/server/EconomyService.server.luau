-- Secure counterpart to examples/luau_vulnerable, used as a false-positive control.
-- Shows the patterns the exploit audit looks for: server-derived amounts, bounded
-- integer quantities, recorded claims, server time, permission checks.
local ReplicatedStorage = game:GetService("ReplicatedStorage")
local MarketplaceService = game:GetService("MarketplaceService")
local Players = game:GetService("Players")

local Remotes = ReplicatedStorage:WaitForChild("Remotes")
local Config = require(ReplicatedStorage.Shared.Config)
local PlayerData = require(script.Parent.PlayerData) -- ProfileStore-style session-locked data module

local Mine = Remotes:WaitForChild("Mine")
local BuyItem = Remotes:WaitForChild("BuyItem")
local ClaimDaily = Remotes:WaitForChild("ClaimDaily")
local ClaimOffline = Remotes:WaitForChild("ClaimOffline")

local DOUBLE_COINS_PASS = 880123456
local MINE_COOLDOWN = 0.2
local lastMine = {}

local function ownsDouble(player)
	local ok, owns = pcall(MarketplaceService.UserOwnsGamePassAsync, MarketplaceService, player.UserId, DOUBLE_COINS_PASS)
	return ok and owns
end

-- The client only says "I mined"; the server decides what that is worth and how often.
Mine.OnServerEvent:Connect(function(player)
	local now = os.clock()
	if lastMine[player] and now - lastMine[player] < MINE_COOLDOWN then
		return
	end
	lastMine[player] = now
	local data = PlayerData.get(player)
	if not data then
		return
	end
	local reward = Config.MineReward * (ownsDouble(player) and 2 or 1)
	data.Coins += reward
end)

-- Price comes from server config; quantity must be a small positive integer.
BuyItem.OnServerEvent:Connect(function(player, itemName, quantity)
	if type(itemName) ~= "string" or type(quantity) ~= "number" then
		return
	end
	if quantity ~= quantity or quantity ~= math.floor(quantity) or quantity < 1 or quantity > 99 then
		return
	end
	local item = Config.Items[itemName]
	local data = PlayerData.get(player)
	if not item or not data then
		return
	end
	local now = os.clock()
	if data.lastBuyTime and now - data.lastBuyTime < 0.1 then
		return
	end
	data.lastBuyTime = now
	local total = item.Price * quantity
	if data.Coins >= total then
		data.Coins -= total
		data.Inventory[itemName] = (data.Inventory[itemName] or 0) + quantity
	end
end)

-- One claim per UTC day, recorded in saved data.
ClaimDaily.OnServerEvent:Connect(function(player)
	local data = PlayerData.get(player)
	if not data then
		return
	end
	local today = os.date("!%Y-%m-%d")
	if data.lastClaimDay == today then
		return
	end
	data.lastClaimDay = today
	data.Coins += Config.DailyReward
end)

-- Elapsed time is measured by the server from the saved logout time, and capped.
ClaimOffline.OnServerEvent:Connect(function(player)
	local data = PlayerData.get(player)
	if not data or not data.lastSeen or data.offlineClaimed then
		return
	end
	data.offlineClaimed = true
	local elapsed = math.clamp(os.time() - data.lastSeen, 0, Config.OFFLINE_CAP_SECONDS)
	data.Coins += math.floor(data.IncomePerSecond * elapsed * Config.OfflineRate)
end)

Players.PlayerRemoving:Connect(function(player)
	lastMine[player] = nil
end)
