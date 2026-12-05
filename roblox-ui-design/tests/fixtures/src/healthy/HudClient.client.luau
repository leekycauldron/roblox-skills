-- Healthy counterpart: event-driven, token-driven, cleaned up.
local ReplicatedStorage = game:GetService("ReplicatedStorage")
local Tokens = require(ReplicatedStorage.NRUI.core.Tokens)
local Util = require(ReplicatedStorage.NRUI.core.Util)
local player = game.Players.LocalPlayer
local gui = player.PlayerGui:WaitForChild("ScreenGui")
local label = gui.CashLabel
local maid = Util.maid()

label.TextColor3 = Tokens.color("color.text")
label.TextSize = Tokens.textSize("label")

local cash = player:WaitForChild("leaderstats"):WaitForChild("Cash")
local function render()
	label.Text = Util.abbreviate(cash.Value)
end
maid.give(cash:GetPropertyChangedSignal("Value"):Connect(render))
render()

gui.Destroying:Connect(function()
	maid.clean()
end)
