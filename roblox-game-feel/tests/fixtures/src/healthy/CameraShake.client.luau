-- CONTROL: trauma-based shake with smooth noise, a clamp, and a reduced-motion check.
local RunService = game:GetService("RunService")
local GuiService = game:GetService("GuiService")
local camera = workspace.CurrentCamera
local MAX_ANGLE = math.rad(2)
local trauma = 0
local shakeScale = GuiService.ReducedMotionEnabled and 0 or 1

RunService:BindToRenderStep("ShakeControl", Enum.RenderPriority.Camera.Value + 1, function(dt)
	trauma = math.max(0, trauma - dt * 1.5)
	local amount = trauma * trauma * shakeScale
	local t = os.clock() * 25
	camera.CFrame *= CFrame.Angles(MAX_ANGLE * amount * math.noise(t, 0), MAX_ANGLE * amount * math.noise(0, t), 0)
end)

return function(add)
	trauma = math.min(1, trauma + add)
end
