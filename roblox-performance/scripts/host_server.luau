-- PerfKit server host (Script, RunContext = Server). Temporary profiling
-- instrumentation: removed by the uninstall snippet. Exposes PerfKit commands
-- through a BindableFunction so measurements run in the server script context.
local RunService = game:GetService("RunService")
if not RunService:IsServer() then
	return
end
-- Refuse to serve in a live game unless the kit folder was explicitly marked.
if not RunService:IsStudio() and script.Parent:GetAttribute("AllowLive") ~= true then
	return
end
require(script.Parent:WaitForChild("PerfKit")).serve("Server")
