--!rld cleanup: WRITES (removes only what this skill created). Remove debug geometry, polish output or a generated build.
--#include ../studio/common.luau
-- Config: debug (true), polish (false), build_id (nil), dry_run (false)
-- Only instances carrying RLD attributes/tags are ever removed. Existing maps and assets are never touched.
local ChangeHistoryService = game:GetService("ChangeHistoryService")
local dry = RLD.cfg("dry_run", false)
local removed = { debug = 0, polish = 0, build = 0, shared_keys = 0 }
local recording
if not dry then
	pcall(function()
		recording = ChangeHistoryService:TryBeginRecording("RLD cleanup")
	end)
end
local function kill(inst, bucket)
	removed[bucket] += 1
	if not dry then
		inst:Destroy()
	end
end
if RLD.cfg("debug", true) then
	local f = workspace:FindFirstChild(RLD.DEBUG_FOLDER)
	if f then
		kill(f, "debug")
	end
	for _, inst in CollectionService:GetTagged(RLD.DEBUG_TAG) do
		if inst.Parent then
			kill(inst, "debug")
		end
	end
	for k in shared do
		if typeof(k) == "string" and string.sub(k, 1, 6) == "__RLD_" then
			if not dry then
				shared[k] = nil
			end
			removed.shared_keys += 1
		end
	end
end
local function sweep(attr, match, bucket, roots)
	for _, rootInst in roots do
		for _, d in rootInst:GetDescendants() do
			local v = d:GetAttribute(attr)
			if v ~= nil and (match == nil or v == match) and d.Parent then
				-- destroy the highest generated ancestor once
				local top = d
				while top.Parent and top.Parent:GetAttribute(attr) == v do
					top = top.Parent
				end
				if top.Parent then
					kill(top, bucket)
				end
			end
		end
	end
end
if RLD.cfg("polish", false) then
	sweep("RLD_Polish", nil, "polish", { workspace, game:GetService("Lighting") })
end
local buildId = RLD.cfg("build_id", nil)
if buildId then
	sweep("RLD_Generated", buildId, "build", { workspace })
end
pcall(function()
	if recording then
		ChangeHistoryService:FinishRecording(recording, Enum.FinishRecordingOperation.Commit)
	end
end)
return RLD.emit("cleanup", { dry_run = dry, removed = removed, note = "Material/colour and Lighting property edits made by the polish pass are reverted with Ctrl+Z or by hand from the recorded old values." })
