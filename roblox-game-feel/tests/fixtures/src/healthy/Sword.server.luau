-- CONTROL: a hit window opened by the swing, one hit per humanoid per swing.
local blade = script.Parent:WaitForChild("Blade")
local swingOpen = false
local alreadyHit = {}

local function openWindow()
	table.clear(alreadyHit)
	swingOpen = true
end

blade.Touched:Connect(function(part)
	if not swingOpen then
		return
	end
	local humanoid = part.Parent:FindFirstChildOfClass("Humanoid")
	if humanoid and not alreadyHit[humanoid] then
		alreadyHit[humanoid] = true
		humanoid:TakeDamage(10)
	end
end)

return openWindow
