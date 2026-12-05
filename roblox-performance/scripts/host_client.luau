-- PerfKit client host (Script, RunContext = Client). Temporary profiling
-- instrumentation: removed by the uninstall snippet.
local RunService = game:GetService("RunService")
if not RunService:IsClient() then
	return
end
if not RunService:IsStudio() and script.Parent:GetAttribute("AllowLive") ~= true then
	return
end
require(script.Parent:WaitForChild("PerfKit")).serve("Client")
