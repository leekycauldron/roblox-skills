-- BUG: cosmetic effects are built on the server, one remote per target per player.
local TweenService = game:GetService("TweenService")
local Players = game:GetService("Players")
local remote = game.ReplicatedStorage.Remotes.Effect

local function ultimate(caster, targets)
	for _, target in targets do
		local emitter = Instance.new("ParticleEmitter")
		emitter.Rate = 500
		emitter.Parent = target.PrimaryPart
		TweenService:Create(target.PrimaryPart, TweenInfo.new(0.4), { Size = Vector3.new(6, 6, 6) }):Play()
		for _, player in Players:GetPlayers() do
			remote:FireClient(player, "ultimate", target)
		end
	end
end
return ultimate
