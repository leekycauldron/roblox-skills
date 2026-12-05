-- runtime_monitor: captures output and script errors in a running session (server or client).
-- Errors from ScriptContext.Error carry a stack trace and the script; LogService adds warnings
-- and engine messages. Repeats are grouped so a per-frame error shows as one entry with a count.
return function(import)
	local U = import("util")
	local LogService = game:GetService("LogService")
	local ScriptContext = game:GetService("ScriptContext")

	local M = {}
	local started = false
	local t0 = os.clock()
	local raw = {} -- { t, kind = "error"|"warning"|"output", message, trace?, script? }
	local OWN = "[RobloxQA]"

	local function kindOf(messageType)
		if messageType == Enum.MessageType.MessageError then
			return "error"
		elseif messageType == Enum.MessageType.MessageWarning then
			return "warning"
		end
		return "output"
	end

	local function isStackNoise(msg)
		return msg == "Stack Begin" or msg == "Stack End" or msg:sub(1, 8) == "Script '"
	end

	function M.start()
		if started then
			return
		end
		started = true
		local okHist, history = pcall(LogService.GetLogHistory, LogService)
		if okHist then
			for _, h in history do
				if not isStackNoise(h.message) and h.message:sub(1, #OWN) ~= OWN then
					table.insert(raw, { t = 0, kind = kindOf(h.messageType), message = h.message, beforeMonitor = true })
				end
			end
		end
		LogService.MessageOut:Connect(function(message, messageType)
			if isStackNoise(message) or message:sub(1, #OWN) == OWN then
				return
			end
			table.insert(raw, { t = os.clock() - t0, kind = kindOf(messageType), message = message })
		end)
		ScriptContext.Error:Connect(function(message, trace, scr)
			table.insert(raw, {
				t = os.clock() - t0, kind = "scriptError", message = message, trace = trace,
				script = scr and scr:GetFullName() or nil,
			})
		end)
	end

	function M.mark()
		return #raw
	end

	-- Entries recorded after `mark`. kinds: optional set, e.g. { scriptError = true }.
	function M.since(mark, kinds)
		local out = {}
		for i = (mark or 0) + 1, #raw do
			local e = raw[i]
			if not kinds or kinds[e.kind] then
				table.insert(out, e)
			end
		end
		return out
	end

	function M.errorsSince(mark)
		return M.since(mark, { scriptError = true })
	end

	local function normalize(msg)
		return (msg:gsub("%d+%.%d+", "#"):gsub("%d%d%d+", "#"))
	end

	-- Grouped summary for the report.
	function M.summary(mark)
		local groups, order = {}, {}
		for i = (mark or 0) + 1, #raw do
			local e = raw[i]
			if e.kind == "output" then
				continue
			end
			-- a script error also arrives through LogService as kind "error"; keep the richer one
			local key = (e.kind == "scriptError" and "error" or e.kind) .. "|" .. normalize(e.message)
			local g = groups[key]
			if not g then
				g = { kind = e.kind == "scriptError" and "error" or e.kind, message = e.message, count = 0, firstAt = e.t,
					beforeMonitor = e.beforeMonitor or nil }
				groups[key] = g
				table.insert(order, g)
			end
			if e.kind == "scriptError" then
				g.fromScript = true
				g.trace = g.trace or e.trace
				g.script = g.script or e.script
			else
				g.count += 1
			end
			g.lastAt = e.t
		end
		for _, g in order do
			if g.count == 0 then
				g.count = 1
			end
			g.repeated = g.count >= 5 or nil
		end
		return order
	end

	function M.counts(mark)
		local c = { scriptErrors = 0, errors = 0, warnings = 0 }
		for i = (mark or 0) + 1, #raw do
			local k = raw[i].kind
			if k == "scriptError" then
				c.scriptErrors += 1
			elseif k == "error" then
				c.errors += 1
			elseif k == "warning" then
				c.warnings += 1
			end
		end
		return c
	end

	return M
end
