-- Remove every PerfKit instance from the place. Run with execute_luau,
-- datamodel_type = "Edit", after the playtest has stopped. Only instances
-- that PerfKit marked as its own (PerfKitTemp attribute) are removed.
local removed, kept = {}, {}
local function consider(inst)
	if string.sub(inst.Name, 1, 9) == "__PerfKit" then
		if inst:GetAttribute("PerfKitTemp") == true then
			table.insert(removed, inst:GetFullName())
			inst:Destroy()
		else
			table.insert(kept, inst:GetFullName())
		end
	end
end
for _, name in { "ReplicatedStorage", "Workspace", "ServerStorage", "ServerScriptService", "StarterGui" } do
	for _, child in game:GetService(name):GetChildren() do
		consider(child)
	end
end
return string.format(
	"removed %d: %s%s",
	#removed,
	table.concat(removed, ", "),
	if #kept > 0 then "; LEFT IN PLACE (not marked as PerfKit's): " .. table.concat(kept, ", ") else ""
)
