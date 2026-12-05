-- Deliberately vulnerable example for exploit_analyzer.py. Do not copy into a game.
local MarketplaceService = game:GetService("MarketplaceService")
local Players = game:GetService("Players")

local COIN_PACKS = {
	[1904215001] = 1000,
	[1904215002] = 6000,
}

-- Grants every time the receipt is delivered and never reports a failure.
MarketplaceService.ProcessReceipt = function(receiptInfo)
	local player = Players:GetPlayerByUserId(receiptInfo.PlayerId)
	local coins = COIN_PACKS[receiptInfo.ProductId]
	player.leaderstats.Coins.Value += coins
	return Enum.ProductPurchaseDecision.PurchaseGranted
end

-- Also grants from the prompt-finished signal, so one purchase pays twice.
MarketplaceService.PromptProductPurchaseFinished:Connect(function(userId, productId, isPurchased)
	if isPurchased then
		local player = Players:GetPlayerByUserId(userId)
		player.leaderstats.Coins.Value += COIN_PACKS[productId]
	end
end)
