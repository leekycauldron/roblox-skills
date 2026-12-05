-- BUG: a loop that never yields, legacy scheduler calls, parent passed to Instance.new.
local ready = false
spawn(function()
	wait(5)
	ready = true
end)

local function waitUntilReady()
	while true do
		if ready then
			print("ready")
		end
	end
end

local marker = Instance.new("Part", workspace)
marker.Anchored = true
return waitUntilReady
