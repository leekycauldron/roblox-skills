-- Minimal session-locked data layer for the secure example. In a real game use a
-- maintained library with the same guarantees.
local DataStoreService = game:GetService("DataStoreService")
local Players = game:GetService("Players")

local store = DataStoreService:GetDataStore("PlayerData_v2")
local TEMPLATE = { Coins = 0, Inventory = {}, ProcessedReceipts = {}, IncomePerSecond = 1 }
local SESSION_LOCK_TIMEOUT = 1800

local loaded = {}
local PlayerData = {}

local function key(player)
	return "player_" .. player.UserId
end

local function load(player)
	local ok, result = pcall(function()
		return store:UpdateAsync(key(player), function(current)
			current = current or table.clone(TEMPLATE)
			if current.SessionLock and os.time() - current.SessionLock.time < SESSION_LOCK_TIMEOUT and current.SessionLock.jobId ~= game.JobId then
				return nil -- another server owns this player's data
			end
			current.SessionLock = { jobId = game.JobId, time = os.time() }
			return current
		end)
	end)
	if not ok or not result or result.SessionLock.jobId ~= game.JobId then
		player:Kick("Your data could not be loaded safely. Please rejoin.")
		return
	end
	loaded[player] = result
end

function PlayerData.get(player)
	return loaded[player]
end

function PlayerData.saveNow(player, release)
	local data = loaded[player]
	if not data then
		return false
	end
	local ok = pcall(function()
		store:UpdateAsync(key(player), function(current)
			if current and current.SessionLock and current.SessionLock.jobId ~= game.JobId then
				return nil
			end
			data.lastSeen = os.time()
			data.SessionLock = if release then nil else { jobId = game.JobId, time = os.time() }
			return data
		end)
	end)
	return ok
end

Players.PlayerAdded:Connect(load)
Players.PlayerRemoving:Connect(function(player)
	PlayerData.saveNow(player, true)
	loaded[player] = nil
end)

game:BindToClose(function()
	for _, player in Players:GetPlayers() do
		PlayerData.saveNow(player, true)
	end
end)

return PlayerData
