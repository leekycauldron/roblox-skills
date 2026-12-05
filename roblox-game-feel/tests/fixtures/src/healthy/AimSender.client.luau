-- CONTROL: aim is sent at a fixed 15 Hz over an unreliable remote.
local RunService = game:GetService("RunService")
local ReplicatedStorage = game:GetService("ReplicatedStorage")
local aimRemote = ReplicatedStorage:WaitForChild("AimUnreliable")
local camera = workspace.CurrentCamera
local SEND_INTERVAL = 1 / 15
local accum = 0

RunService.Heartbeat:Connect(function(dt)
	accum += dt
	if accum >= SEND_INTERVAL then
		accum -= SEND_INTERVAL
		aimRemote:FireServer(camera.CFrame.LookVector)
	end
end)
