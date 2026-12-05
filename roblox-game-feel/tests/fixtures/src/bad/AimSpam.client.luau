-- FIXTURE (deliberately broken): sends aim to the server every rendered frame.
local RunService = game:GetService("RunService")
local ReplicatedStorage = game:GetService("ReplicatedStorage")
local aimRemote = ReplicatedStorage:WaitForChild("Aim")
local camera = workspace.CurrentCamera

RunService.RenderStepped:Connect(function(dt)
	aimRemote:FireServer(camera.CFrame.LookVector)
end)
