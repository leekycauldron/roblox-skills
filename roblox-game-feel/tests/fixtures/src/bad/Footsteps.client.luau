-- FIXTURE (deliberately broken): identical footstep sound every time, new instances per step.
local Debris = game:GetService("Debris")
local character = script.Parent
local root = character:WaitForChild("HumanoidRootPart")

local function step()
	local sound = Instance.new("Sound")
	sound.SoundId = "rbxassetid://0"
	sound.Parent = root
	sound:Play()
	Debris:AddItem(sound, 1)
	local dust = Instance.new("ParticleEmitter")
	dust.Parent = root
	Debris:AddItem(dust, 1)
end

return step
