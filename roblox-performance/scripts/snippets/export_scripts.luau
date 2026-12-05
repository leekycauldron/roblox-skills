-- Export every authored script's source for scripts/script_audit.py --dump.
-- Run with execute_luau, datamodel_type = "Edit". Read-only.
-- With the bridge running the dump is POSTed to disk; otherwise shrink the
-- selection (ROOTS) and return the JSON instead.
local BRIDGE = "__BRIDGE_URL__" -- e.g. http://127.0.0.1:PORT/TOKEN from perf-out/bridge.json; "" to return the JSON
local ROOTS = { "ServerScriptService", "ServerStorage", "ReplicatedStorage", "ReplicatedFirst", "StarterPlayer", "StarterGui", "StarterPack", "Workspace" }
local SKIP_PREFIXES = { "__PerfKit" } -- never export the kit itself
local SKIP_NAMES = { PlayerModule = true, RbxCharacterSounds = true, ChatScript = true, BubbleChat = true } -- Roblox-provided

local HttpService = game:GetService("HttpService")
local scripts, bytes = {}, 0
local function skipped(inst)
	local cur = inst
	while cur and cur ~= game do
		if SKIP_NAMES[cur.Name] then
			return true
		end
		for _, prefix in SKIP_PREFIXES do
			if string.sub(cur.Name, 1, #prefix) == prefix then
				return true
			end
		end
		cur = cur.Parent
	end
	return false
end
for _, rootName in ROOTS do
	local ok, root = pcall(game.GetService, game, rootName)
	if ok and root then
		for i, inst in root:GetDescendants() do
			if inst:IsA("LuaSourceContainer") and not skipped(inst) then
				local okSource, source = pcall(function()
					return inst.Source
				end)
				if okSource and #source > 0 then
					table.insert(scripts, { path = inst:GetFullName(), className = inst.ClassName, source = source })
					bytes += #source
				end
			end
			if i % 5000 == 0 then
				task.wait()
			end
		end
	end
end
local payload = HttpService:JSONEncode({ schema = "perfkit.scripts/1", scripts = scripts })
if BRIDGE ~= "" and string.sub(BRIDGE, 1, 4) == "http" then
	local response = HttpService:PostAsync(BRIDGE .. "/save/scripts", payload)
	return string.format("%d scripts, %d bytes of source -> %s", #scripts, bytes, response)
end
return payload
