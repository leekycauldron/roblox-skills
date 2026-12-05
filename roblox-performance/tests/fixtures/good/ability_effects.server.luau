local remote = game.ReplicatedStorage.Remotes.Effect

-- Server applies the gameplay result and sends ONE event; clients play the visuals.
local function ultimate(caster, targets, applyDamage)
	local ids = table.create(#targets)
	for i, target in targets do
		applyDamage(caster, target)
		ids[i] = target:GetAttribute("Id")
	end
	remote:FireAllClients("ultimate", ids)
end
return ultimate
