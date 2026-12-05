-- MicroProfiler capture summary via LibMP. Run with execute_luau during a
-- playtest (datamodel_type = "Client" or "Server"), while the workload you
-- care about is running. Returns JSON: frame-time percentiles from the
-- profiler's own frame records and the top timers (scopes) by time per frame.
--
-- Times are INCLUSIVE: a parent scope includes its children, so rows overlap
-- and must not be summed. Use them to rank where time goes, then open the
-- MicroProfiler UI (or a dump) to read the call structure.
-- `require("@rbx/LibMP")` works only from execute_luau / the command bar.
-- For in-game use add the LibMP module to the place (github.com/Roblox/libmp).
local SECONDS = 3 -- capture window
local TOP = 25
-- Idle/wait scopes are not work; leaving them in would bury everything else.
local IGNORE = { Sleep = true, Idle = true, ["$Event"] = true }

local HttpService = game:GetService("HttpService")
local LibMP = require("@rbx/LibMP")
if not LibMP.Control:IsBackendReady() then
	return HttpService:JSONEncode({ error = "LibMP backend is not ready in this Studio build" })
end
LibMP.Control:SetFrameLimit(128) -- more frames = slower analysis (about 5k log entries per frame)
LibMP.Control:EnableProfiler(true)
LibMP.Control:EnableCapture(true)
task.wait(SECONDS)

-- Snapshot so the data cannot change while it is read (do not use live data here).
local snapshot = LibMP.Control:CaptureToBufferSync()
local session = LibMP.Session.OpenFromBuffer(snapshot)
if not session then
	return HttpService:JSONEncode({ error = "could not open a LibMP session from the snapshot" })
end

local tickToMs = session:FetchGlobalDesc().TickToMsCpu
local frameMin, frameMax = session:GetFrameIdMin(), session:GetFrameIdMax()
local frameMs = {}
for id = frameMin, frameMax do
	local desc = session:FetchFrameDesc(id)
	if desc and not desc.IsIncomplete and not desc.IsPaused then
		local ms = (desc.TickEndCpu - desc.TickStartCpu) * tickToMs
		if ms > 0 and ms < 5000 then
			table.insert(frameMs, ms)
		end
	end
end
table.sort(frameMs)
local function pct(p)
	if #frameMs == 0 then
		return 0
	end
	return frameMs[math.clamp(math.ceil(#frameMs * p), 1, #frameMs)]
end

local iter = session:CreateLogIterator()
iter:Configure({ SkipGpuThreads = true, SkipEvents = true, EmitThreadFrameEnd = true })
local state = iter:GetState()
iter:RewindTo(frameMin, frameMax)
local totals, counts = {}, {}
local steps = 0
while iter:Step() do
	steps += 1
	if steps % 20000 == 0 then
		task.wait()
	end
	if state:IsThreadFrameEnd() then
		-- Scopes still open at the end of this thread's frame: count the part inside the frame.
		local exitTs = state:Timestamp()
		local depth = state:ThreadStackDepth()
		for level = depth - 1, 0, -1 do
			local el = iter:GetCurrentThreadStackElement(level)
			if el then
				local id = el:EnterTimerId()
				local enter = el:EnterTimestampFrameLocal()
				totals[id] = (totals[id] or 0) + (exitTs - enter)
			end
		end
	elseif state:IsExit() and not state:ThreadStackWasOverflowed() and not state:ThreadStackIsUnderflowed() then
		local exitTs = state:Timestamp()
		local id = state:TimerId()
		local el = iter:GetCurrentThreadStackElement(state:ThreadStackDepth())
		if el then
			local enter = el:EnterTimestampFrameLocal()
			totals[id] = (totals[id] or 0) + (exitTs - enter)
			counts[id] = (counts[id] or 0) + 1
		end
	end
end

local frames = math.max(#frameMs, 1)
local rows = {}
local groupNames = {}
for id, ticks in totals do
	local desc = session:FetchTimerDesc(id)
	if desc and not IGNORE[desc.TimerName] then
		local group = groupNames[desc.GroupId]
		if group == nil then
			local g = session:FetchGroupDesc(desc.GroupId)
			group = if g then g.GroupName else "?"
			groupNames[desc.GroupId] = group
		end
		table.insert(rows, {
			timer = desc.TimerName,
			group = group,
			msPerFrame = math.round(ticks * tickToMs / frames * 1000) / 1000,
			callsPerFrame = math.round((counts[id] or 0) / frames * 100) / 100,
		})
	end
end
table.sort(rows, function(a, b)
	return a.msPerFrame > b.msPerFrame
end)
for i = #rows, TOP + 1, -1 do
	rows[i] = nil
end

iter:Dispose()
session:Dispose()

return HttpService:JSONEncode({
	schema = "perfkit.microprofiler/1",
	provenance = "measured",
	frames = #frameMs,
	frameMs = {
		median = math.round(pct(0.5) * 100) / 100,
		p95 = math.round(pct(0.95) * 100) / 100,
		p99 = math.round(pct(0.99) * 100) / 100,
		max = math.round((frameMs[#frameMs] or 0) * 100) / 100,
	},
	topTimers = rows,
	notes = {
		"msPerFrame is inclusive time summed over all CPU threads, averaged over the captured frames: rows overlap, and work on worker threads can exceed wall time.",
		"Script scopes appear as generic names unless code wraps them in debug.profilebegin/profileend.",
		"The MicroProfiler is left enabled with a 128-frame limit (changing the limit clears counter history).",
	},
})
