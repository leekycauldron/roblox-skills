local ReplicatedStorage = game:GetService("ReplicatedStorage")
local aim = ReplicatedStorage.Remotes.AimUnreliable
local hit = ReplicatedStorage.Remotes.Hit
local mouse = game.Players.LocalPlayer:GetMouse()

local last = Vector3.zero
task.spawn(function()
	while true do
		local now = mouse.Hit.Position
		if (now - last).Magnitude > 1 then
			last = now
			aim:FireServer(now)
		end
		task.wait(0.2)
	end
end)

local function onHit(targetId, abilityId)
	hit:FireServer(targetId, abilityId)
end
return onHit
