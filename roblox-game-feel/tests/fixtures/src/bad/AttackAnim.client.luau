-- FIXTURE (deliberately broken): attack animation at Core priority, loaded through the Humanoid.
local character = script.Parent
local humanoid = character:WaitForChild("Humanoid")
local slashAnimation = script:WaitForChild("Slash")

local slashTrack = humanoid:LoadAnimation(slashAnimation)
slashTrack.Priority = Enum.AnimationPriority.Core

local function attack()
	slashTrack:Play()
end

return attack
