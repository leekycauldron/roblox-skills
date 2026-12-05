-- CONTROL: the client sends intent; the server owns damage, cooldown and range.
local ReplicatedStorage = game:GetService("ReplicatedStorage")
local attackRemote = ReplicatedStorage:WaitForChild("Attack")
local ATTACKS = { light = { power = 10, range = 8, cooldown = 0.4 } }
local lastUse = {}

attackRemote.OnServerEvent:Connect(function(player, attackId, target)
	local attack = ATTACKS[attackId]
	local now = os.clock()
	if not attack or (lastUse[player] and now - lastUse[player] < attack.cooldown) then
		return
	end
	lastUse[player] = now
	local character = player.Character
	local humanoid = typeof(target) == "Instance" and target:FindFirstChildOfClass("Humanoid")
	if not character or not humanoid then
		return
	end
	local distance = (character:GetPivot().Position - target:GetPivot().Position).Magnitude
	if distance <= attack.range + 2 then
		humanoid:TakeDamage(attack.power)
		attackRemote:FireAllClients(player, target, attack.power)
	end
end)
