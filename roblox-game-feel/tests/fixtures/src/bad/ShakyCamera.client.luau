-- FIXTURE (deliberately broken): white-noise camera shake, no way to turn it down.
local RunService = game:GetService("RunService")
local camera = workspace.CurrentCamera
local shakeTime = 0

local function startShake(seconds)
	shakeTime = seconds
end

RunService.RenderStepped:Connect(function(dt)
	if shakeTime > 0 then
		shakeTime -= dt
		local x = math.random(-100, 100) / 20
		local y = math.random(-100, 100) / 20
		camera.CFrame *= CFrame.Angles(math.rad(x), math.rad(y), 0)
	end
end)

return startShake
