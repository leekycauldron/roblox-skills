-- Script Profiler capture via ScriptProfilerService (plugin-level API, so it
-- works from execute_luau but not from game scripts). Run during a playtest
-- with datamodel_type = "Server" while the workload is running. Returns JSON
-- with the functions that received the most samples.
--
-- For a client capture, or outside Studio, use the Developer Console
-- (F9 > ScriptProfiler > Record, then Export) and summarise the exported file
-- with scripts/scriptprofiler_summary.py.
local SECONDS = 5
local FREQUENCY = 1000 -- samples per second (1..10000); higher costs more
local TOP = 25

local HttpService = game:GetService("HttpService")
local profiler = game:GetService("ScriptProfilerService")
local received = nil
local conn = profiler.OnNewData:Connect(function(_player, json)
	received = json
end)
local ok, err = pcall(function()
	profiler:ServerStart(FREQUENCY)
end)
if not ok then
	conn:Disconnect()
	return HttpService:JSONEncode({ error = "ScriptProfilerService:ServerStart failed: " .. tostring(err) })
end
task.wait(SECONDS)
profiler:ServerStop()
profiler:ServerRequestData()
local t0 = os.clock()
while not received and os.clock() - t0 < 15 do
	task.wait(0.1)
end
conn:Disconnect()
if not received then
	return HttpService:JSONEncode({ error = "no data arrived from the Script Profiler within 15 s" })
end

local data = HttpService:JSONDecode(received)
local rows = {}
for _, fn in data.Functions or {} do
	table.insert(rows, {
		name = fn.Name or "(anonymous)",
		source = fn.Source,
		line = fn.Line,
		totalDurationUs = fn.TotalDuration,
	})
end
table.sort(rows, function(a, b)
	return (a.totalDurationUs or 0) > (b.totalDurationUs or 0)
end)
for i = #rows, TOP + 1, -1 do
	rows[i] = nil
end
local categories = {}
for _, c in data.Categories or {} do
	local node = data.Nodes and data.Nodes[c.NodeId]
	table.insert(categories, { name = c.Name, totalDurationUs = node and node.TotalDuration })
end
return HttpService:JSONEncode({
	schema = "perfkit.scriptprofiler/1",
	provenance = "measured",
	context = "server",
	seconds = SECONDS,
	frequency = FREQUENCY,
	sessionMs = (data.SessionEndTime or 0) - (data.SessionStartTime or 0),
	functions = rows,
	categories = categories,
	notes = {
		"Sampling profiler: totalDurationUs is inclusive time attributed by samples (microseconds), so short functions can be missed.",
		"Functions are listed flat; open the Developer Console ScriptProfiler tab for the call tree.",
	},
})
