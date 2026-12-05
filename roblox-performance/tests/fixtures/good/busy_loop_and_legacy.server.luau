local readyEvent = Instance.new("BindableEvent")
task.delay(5, function()
	readyEvent:Fire()
end)

local function waitUntilReady()
	readyEvent.Event:Wait()
	print("ready")
end

local marker = Instance.new("Part")
marker.Anchored = true
marker.Parent = workspace
-- Strings and comments must not trigger rules: "while true do" wait( spawn( :GetDescendants()
local note = [[RunService.Heartbeat:Connect(function() workspace:GetDescendants() end)]]
local label = if marker.Anchored then "anchored" else "loose"
return { waitUntilReady = waitUntilReady, note = note, label = label }
