-- BUG: sends the mouse position to the server every frame, plus a client-chosen damage value.
local RunService = game:GetService("RunService")
local ReplicatedStorage = game:GetService("ReplicatedStorage")
local aim = ReplicatedStorage.Remotes.Aim
local hit = ReplicatedStorage.Remotes.Hit
local mouse = game.Players.LocalPlayer:GetMouse()

RunService.Heartbeat:Connect(function()
	aim:FireServer(mouse.Hit.Position)
end)

local function onHit(target, damage)
	hit:FireServer(target, damage)
end
return onHit
