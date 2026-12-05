-- CONTROL: one reused sound with pitch and volume variation.
local character = script.Parent
local stepSound = character:WaitForChild("HumanoidRootPart"):WaitForChild("Step")
local rng = Random.new()

return function()
	stepSound.PlaybackSpeed = rng:NextNumber(0.92, 1.08)
	stepSound.Volume = rng:NextNumber(0.45, 0.55)
	stepSound:Play()
end
