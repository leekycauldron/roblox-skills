-- FIXTURE (deliberately broken): input waits before any feedback, keyboard only.
local UserInputService = game:GetService("UserInputService")
local ReplicatedStorage = game:GetService("ReplicatedStorage")
local attackRemote = ReplicatedStorage:WaitForChild("Attack")

UserInputService.InputBegan:Connect(function(input, processed)
	if processed then
		return
	end
	if input.KeyCode == Enum.KeyCode.F then
		task.wait(0.25)
		attackRemote:FireServer()
	end
end)
