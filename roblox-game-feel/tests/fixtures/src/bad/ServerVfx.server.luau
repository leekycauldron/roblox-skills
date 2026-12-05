-- FIXTURE (deliberately broken): the server tweens and emits cosmetics, and uses legacy wait.
local TweenService = game:GetService("TweenService")
local door = workspace:WaitForChild("Door")
local sparks = door:WaitForChild("Sparks")

while true do
	wait(5)
	TweenService:Create(door, TweenInfo.new(1), { Transparency = 0.5 }):Play()
	sparks:Emit(40)
end
