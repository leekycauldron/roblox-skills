-- FIXTURE (deliberately broken): moves a platform a fixed amount per frame, and
-- smooths the camera with a constant alpha.
local RunService = game:GetService("RunService")
local platform = workspace:WaitForChild("Platform")
local camera = workspace.CurrentCamera
local target = workspace:WaitForChild("CameraTarget")

RunService.Heartbeat:Connect(function()
	platform.Position += Vector3.new(0.2, 0, 0)
end)

RunService.RenderStepped:Connect(function(dt)
	camera.CFrame = camera.CFrame:Lerp(target.CFrame, 0.1)
end)
