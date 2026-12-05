local Debris = game:GetService("Debris")
local ReplicatedStorage = game:GetService("ReplicatedStorage")
local fire = ReplicatedStorage.Remotes.Fire
local template = ReplicatedStorage.Assets.Bullet

fire.OnServerEvent:Connect(function(player, origin, direction)
	local bullet = template:Clone()
	bullet.CFrame = CFrame.new(origin, origin + direction)
	bullet.AssemblyLinearVelocity = direction * 200
	bullet.Parent = workspace
	Debris:AddItem(bullet, 3)
end)
