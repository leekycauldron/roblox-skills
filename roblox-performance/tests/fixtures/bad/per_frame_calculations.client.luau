-- BUG: scans the whole map and rewrites a label every frame.
local RunService = game:GetService("RunService")
local label = script.Parent.CoinLabel

RunService.RenderStepped:Connect(function()
	local coins = 0
	for _, inst in workspace:GetDescendants() do
		if inst.Name == "Coin" then
			coins += 1
		end
	end
	label.Text = "Coins left: " .. coins
end)
