-- Deliberately vulnerable example: the 2x pass is only checked on the client.
local MarketplaceService = game:GetService("MarketplaceService")
local Players = game:GetService("Players")
local ReplicatedStorage = game:GetService("ReplicatedStorage")

local DOUBLE_COINS_PASS = 880123456
local player = Players.LocalPlayer
local AddCoins = ReplicatedStorage.Remotes.AddCoins

local hasDouble = MarketplaceService:UserOwnsGamePassAsync(player.UserId, DOUBLE_COINS_PASS)

script.Parent.MineButton.Activated:Connect(function()
	local amount = 10
	if hasDouble then
		amount *= 2
	end
	AddCoins:FireServer(amount)
end)
