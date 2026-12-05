-- CONTROL: the server announces what happened; clients animate it locally.
local ReplicatedStorage = game:GetService("ReplicatedStorage")
local doorOpened = ReplicatedStorage:WaitForChild("DoorOpened")
local door = workspace:WaitForChild("Door")

while true do
	task.wait(5)
	door:SetAttribute("Open", true)
	doorOpened:FireAllClients(door)
end
