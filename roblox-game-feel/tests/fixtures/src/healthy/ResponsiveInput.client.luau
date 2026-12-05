-- CONTROL: acknowledges the press locally on the same frame, then asks the server.
-- Bound through the Input Action System so keyboard, gamepad and touch share one path.
local ReplicatedStorage = game:GetService("ReplicatedStorage")
local attackRemote = ReplicatedStorage:WaitForChild("Attack")
local attackAction = script:WaitForChild("AttackAction") -- InputAction with key, gamepad and UIButton bindings
local playSwing = require(script.Parent.SwingFeedback)

attackAction.Pressed:Connect(function()
	playSwing()
	attackRemote:FireServer("light")
end)
