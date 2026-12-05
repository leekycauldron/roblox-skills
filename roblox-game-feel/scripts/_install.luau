--[[
Installs the runtime tools into the place as temporary ModuleScripts, so they
can be called during a playtest.

Why this exists: in the Client and Server datamodels execute_luau has neither
loadstring nor HTTP, so the bridge loader works in Edit only. The other route
is pasting a whole tool file into execute_luau for every call.

THIS EDITS THE PLACE. It adds one folder, ReplicatedStorage.__GameFeelTools,
and nothing else. Get the user's OK first, pass confirm = true, and remove it
(action = "remove") before the place is saved or published.

Run in the Edit datamodel with the bridge running:

    local H = game:GetService("HttpService")
    local B = "http://127.0.0.1:47615"
    return loadstring(H:GetAsync(B .. "/install", true))({ confirm = true })

Then, in a playtest (Client or Server datamodel as the tool needs):

    return require(game.ReplicatedStorage.__GameFeelTools.movement_audit)({ mode = "drive" })

The call prints the result to Studio's output in numbered pieces and returns a
short summary with an id. Save the result from Studio's log file with:

    python scripts/collect_results.py <run_dir> <id>

A "start" call returns at once and prints nothing.

Options: confirm (required to install), action = "remove", bridge (address),
tools (list of tool names; default is every tool with a runtime path).
]]
local OPTIONS = ...
if type(OPTIONS) ~= "table" then
	OPTIONS = {}
end

local HttpService = game:GetService("HttpService")
local ReplicatedStorage = game:GetService("ReplicatedStorage")
local RunService = game:GetService("RunService")

local FOLDER = "__GameFeelTools"
local DEFAULT_TOOLS = {
	"movement_audit", "input_latency_audit", "combat_audit", "camera_audit", "animation_audit", "audio_audit",
	"vfx_audit", "physics_audit", "network_audit", "performance_audit", "gameplay_telemetry", "mobile_audit",
}

-- Appended to every installed tool. The result cannot leave a playtest over
-- HTTP, so it is printed in pieces (Studio's log file cuts lines near 1,000
-- characters) for scripts/collect_results.py to reassemble from the log.
local WRAPPER = [==[
return function(overrides)
	local HttpService = game:GetService("HttpService")
	local json = tool(overrides)
	local ok, result = pcall(function()
		return HttpService:JSONDecode(json)
	end)
	if not ok or type(result) ~= "table" then
		return json
	end
	if result.started then
		return "TOOLNAME: recording started; call again with action = 'stop'"
	end
	local id = string.sub(HttpService:GenerateGUID(false), 1, 8)
	local size = 700
	local count = math.max(1, math.ceil(#json / size))
	for i = 1, count do
		print(string.format("GAMEFEEL_CHUNK TOOLNAME %s %d/%d %s|", id, i, count, string.sub(json, (i - 1) * size + 1, i * size)))
		if i % 20 == 0 then
			task.wait()
		end
	end
	local lines = { string.format("TOOLNAME ok=%s id=%s (%d chunks). Save with: python scripts/collect_results.py <run_dir> %s", tostring(result.ok), id, count, id) }
	if result.error then
		table.insert(lines, "error: " .. tostring(result.error))
	end
	for _, finding in result.findings or {} do
		table.insert(lines, string.format("[%s/%s] %s", tostring(finding.severity), tostring(finding.basis), tostring(finding.id)))
	end
	return table.concat(lines, "\n")
end
]==]

if RunService:IsRunning() then
	return "install runs in the Edit datamodel only; stop the playtest first"
end

local removed = 0
for _, child in ReplicatedStorage:GetChildren() do
	if child.Name == FOLDER then
		child:Destroy()
		removed += 1
	end
end
if OPTIONS.action == "remove" then
	return "removed " .. removed .. " " .. FOLDER .. " folder(s); remaining: " .. (ReplicatedStorage:FindFirstChild(FOLDER) and 1 or 0)
end
if OPTIONS.confirm ~= true then
	return "nothing installed: this adds ReplicatedStorage." .. FOLDER .. " to the place. Pass confirm = true once the user has agreed."
end

local bridge = OPTIONS.bridge or "http://127.0.0.1:47615"
local folder = Instance.new("Folder")
folder.Name = FOLDER
local installed, failed = {}, {}
for _, name in OPTIONS.tools or DEFAULT_TOOLS do
	local ok, source = pcall(function()
		return HttpService:GetAsync(bridge .. "/tool/" .. name, true)
	end)
	if ok and loadstring(source) then
		local module = Instance.new("ModuleScript")
		module.Name = name
		-- A tool file is a chunk that takes its overrides as '...' and returns JSON.
		module.Source = "local function tool(...)\n" .. source .. "\nend\n" .. string.gsub(WRAPPER, "TOOLNAME", name)
		module.Parent = folder
		table.insert(installed, name)
	else
		table.insert(failed, name)
	end
end
folder.Parent = ReplicatedStorage

return "installed " .. #installed .. " tool(s) in ReplicatedStorage." .. FOLDER .. (#failed > 0 and ("; FAILED: " .. table.concat(failed, ", ")) or "") .. ". Remove with action = 'remove' before saving the place."
