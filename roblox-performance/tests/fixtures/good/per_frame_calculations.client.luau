local CollectionService = game:GetService("CollectionService")
local label = script.Parent.CoinLabel

local coins = #CollectionService:GetTagged("Coin")
local function refresh()
	label.Text = "Coins left: " .. coins
end
CollectionService:GetInstanceAddedSignal("Coin"):Connect(function()
	coins += 1
	refresh()
end)
CollectionService:GetInstanceRemovedSignal("Coin"):Connect(function()
	coins -= 1
	refresh()
end)
refresh()
