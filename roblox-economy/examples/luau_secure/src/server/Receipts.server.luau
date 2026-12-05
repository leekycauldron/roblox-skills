-- Idempotent receipt handling: one handler, PurchaseId recorded with the grant,
-- NotProcessedYet on any failure so Roblox retries.
local MarketplaceService = game:GetService("MarketplaceService")
local Players = game:GetService("Players")

local PlayerData = require(script.Parent.PlayerData) -- session-locked data module (ProfileStore-style)

local HANDLERS = {
	[1904215001] = function(data)
		data.Coins += 1000
	end,
	[1904215002] = function(data)
		data.Coins += 6000
	end,
}

MarketplaceService.ProcessReceipt = function(receiptInfo)
	local player = Players:GetPlayerByUserId(receiptInfo.PlayerId)
	if not player then
		return Enum.ProductPurchaseDecision.NotProcessedYet
	end
	local data = PlayerData.get(player)
	local handler = HANDLERS[receiptInfo.ProductId]
	if not data or not handler then
		return Enum.ProductPurchaseDecision.NotProcessedYet
	end
	if data.ProcessedReceipts[receiptInfo.PurchaseId] then
		return Enum.ProductPurchaseDecision.PurchaseGranted
	end
	local ok = pcall(function()
		handler(data)
		data.ProcessedReceipts[receiptInfo.PurchaseId] = true
	end)
	if not ok or not PlayerData.saveNow(player) then
		return Enum.ProductPurchaseDecision.NotProcessedYet
	end
	return Enum.ProductPurchaseDecision.PurchaseGranted
end
