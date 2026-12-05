--!rld install_recorder: WRITES scripts into ServerScriptService (needs explicit authorization). Opt-in playtest telemetry.
--#include ../studio/common.luau
--#embed Recorder.luau RECORDER_SOURCE
-- Config: enable (false) set the opt-in attribute now; sample_hz (2); fall_y (nil); archetype_attribute (nil); uninstall (false)
-- Installs ServerScriptService.RLD_Telemetry { Recorder (ModuleScript), Loader (Script) }. The loader starts recording ONLY while
-- its attribute RLD_TelemetryEnabled is true. No DataStore, no external requests: data stays in server memory.
-- Leave it disabled (or uninstall) before publishing unless the owner has approved production telemetry.
local SSS = game:GetService("ServerScriptService")
local ChangeHistoryService = game:GetService("ChangeHistoryService")
local existing = SSS:FindFirstChild("RLD_Telemetry")
local recording
pcall(function()
	recording = ChangeHistoryService:TryBeginRecording("RLD telemetry install")
end)
local result
local ok, err = pcall(function()
	if RLD.cfg("uninstall", false) then
		if existing and existing:GetAttribute("RLD_Generated") ~= nil then
			existing:Destroy()
			result = { uninstalled = true }
		else
			result = { uninstalled = false, note = "nothing installed by this skill was found" }
		end
		return
	end
	if existing then
		if existing:GetAttribute("RLD_Generated") == nil then
			error("ServerScriptService.RLD_Telemetry exists and was not created by this skill")
		end
		existing:Destroy()
	end
	local folder = Instance.new("Folder")
	folder.Name = "RLD_Telemetry"
	folder:SetAttribute("RLD_Generated", "telemetry")
	local mod = Instance.new("ModuleScript")
	mod.Name = "Recorder"
	mod.Source = RECORDER_SOURCE
	mod.Parent = folder
	local loader = Instance.new("Script")
	loader.Name = "Loader"
	loader:SetAttribute("RLD_TelemetryEnabled", RLD.cfg("enable", false) == true)
	loader:SetAttribute("SampleHz", RLD.cfg("sample_hz", 2))
	if RLD.cfg("fall_y", nil) then
		loader:SetAttribute("FallY", RLD.cfg("fall_y", nil))
	end
	if RLD.cfg("archetype_attribute", nil) then
		loader:SetAttribute("ArchetypeAttribute", RLD.cfg("archetype_attribute", nil))
	end
	loader.Source = table.concat({
		"-- roblox-level-design telemetry loader. Records ONLY while the attribute RLD_TelemetryEnabled is true.",
		"local Recorder = require(script.Parent.Recorder)",
		"if script:GetAttribute(\"RLD_TelemetryEnabled\") == true then",
		"\tRecorder.start({",
		"\t\tenabled = true,",
		"\t\tsample_hz = script:GetAttribute(\"SampleHz\") or 2,",
		"\t\tfall_y = script:GetAttribute(\"FallY\"),",
		"\t\tarchetype_attribute = script:GetAttribute(\"ArchetypeAttribute\"),",
		"\t})",
		"\tprint(\"[RLD] playtest telemetry recording (in memory only)\")",
		"end",
	}, "\n")
	loader.Parent = folder
	folder.Parent = SSS
	result = {
		installed = folder:GetFullName(), enabled = loader:GetAttribute("RLD_TelemetryEnabled"),
		how_to_enable = "Set the attribute RLD_TelemetryEnabled = true on " .. loader:GetFullName() .. " for the playtest, false afterwards.",
		game_hooks = "Call require(ServerScriptService.RLD_Telemetry.Recorder).log(\"kill\" | \"damage\" | \"objective\" | \"ability\" | \"checkpoint\" | \"lap\", player, dataTable, position?) from game code for events the recorder cannot see.",
		export = "During the play session run the telemetry_dump tool (datamodel_type = Server) page by page, save each result, then `rld.py ingest` and `rld.py telemetry`.",
		privacy = "Random per-session ids only. No UserId, names or persistence.",
		uninstall = "Run this tool with uninstall = true, or delete the folder.",
	}
end)
pcall(function()
	if recording then
		ChangeHistoryService:FinishRecording(recording, ok and Enum.FinishRecordingOperation.Commit or Enum.FinishRecordingOperation.Cancel)
	end
end)
if not ok then
	error(err)
end
return RLD.emit("install_recorder", result)
