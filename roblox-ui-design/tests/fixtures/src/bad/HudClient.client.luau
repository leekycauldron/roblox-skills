-- Deliberately bad UI code for the static scanner tests.
local RunService = game:GetService("RunService")
local TweenService = game:GetService("TweenService")
local MarketplaceService = game:GetService("MarketplaceService")
local player = game.Players.LocalPlayer
local gui = player.PlayerGui:WaitForChild("ScreenGui")
local label = gui.CashLabel
local remote = game.ReplicatedStorage.GetCash
local stroke = label.UIStroke

label.TextColor3 = Color3.fromRGB(255, 255, 255)
label.BackgroundColor3 = Color3.fromRGB(40, 40, 44)
gui.A.BackgroundColor3 = Color3.fromRGB(41, 40, 45)
gui.B.BackgroundColor3 = Color3.fromRGB(70, 160, 90)
gui.C.BackgroundColor3 = Color3.fromRGB(160, 60, 60)
gui.D.BackgroundColor3 = Color3.fromRGB(60, 110, 160)
gui.E.BackgroundColor3 = Color3.fromRGB(230, 200, 40)
gui.A.TextSize = 11
gui.B.TextSize = 12
gui.C.TextSize = 13
gui.D.TextSize = 15
gui.E.TextSize = 17
label.TextSize = 19

local gemPrice = 199

RunService.RenderStepped:Connect(function()
	label.Text = tostring(player.leaderstats.Cash.Value)
	label.Position = UDim2.fromOffset(10, 10)
	TweenService:Create(label, TweenInfo.new(0.2), { TextTransparency = 0 }):Play()
	remote:FireServer()
	local spark = Instance.new("Frame")
	spark.Parent = gui
end)

while true do
	task.wait()
	gui.Timer.Text = os.date("%X")
end

TweenService:Create(stroke, TweenInfo.new(0.3), { Thickness = 4 }):Play()

MarketplaceService.PromptProductPurchaseFinished:Connect(function(userId, productId, purchased)
	if purchased then
		label.Text = "Thanks!"
	end
end)
