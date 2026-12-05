-- FIXTURE (deliberately broken): damage on every Touched event, any time.
local blade = script.Parent:WaitForChild("Blade")

blade.Touched:Connect(function(part)
	local humanoid = part.Parent:FindFirstChildOfClass("Humanoid")
	if humanoid then
		humanoid:TakeDamage(10)
	end
end)
