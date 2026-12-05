-- FIXTURE (deliberately broken): the client decides damage.
local tool = script.Parent
tool.Activated:Connect(function()
	local mouse = game.Players.LocalPlayer:GetMouse()
	local model = mouse.Target and mouse.Target:FindFirstAncestorOfClass("Model")
	local humanoid = model and model:FindFirstChildOfClass("Humanoid")
	if humanoid then
		humanoid:TakeDamage(25)
	end
end)
