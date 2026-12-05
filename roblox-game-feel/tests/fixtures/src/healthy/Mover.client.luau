-- CONTROL: motion and smoothing both scale with delta time.
local RunService = game:GetService("RunService")
local platform = workspace:WaitForChild("Platform")
local camera = workspace.CurrentCamera
local target = workspace:WaitForChild("CameraTarget")
local SPEED = 12
local SMOOTH_RATE = 10

RunService.Heartbeat:Connect(function(dt)
	platform.Position += Vector3.new(SPEED * dt, 0, 0)
end)

RunService.RenderStepped:Connect(function(dt)
	local alpha = 1 - math.exp(-SMOOTH_RATE * dt)
	camera.CFrame = camera.CFrame:Lerp(target.CFrame, alpha)
end)
