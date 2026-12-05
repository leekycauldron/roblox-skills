-- CONTROL: loaded through the Animator at Action priority, effects synced by marker.
local character = script.Parent
local animator = character:WaitForChild("Humanoid"):WaitForChild("Animator")
local slashAnimation = script:WaitForChild("Slash")
local playImpact = require(script.Parent.ImpactFeedback)

local slashTrack = animator:LoadAnimation(slashAnimation)
slashTrack.Priority = Enum.AnimationPriority.Action
slashTrack:GetMarkerReachedSignal("Hit"):Connect(playImpact)

return function()
	slashTrack:Play(0.05)
end
