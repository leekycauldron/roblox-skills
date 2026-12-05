--!nonstrict
-- Opt-in lifecycle instrumentation for connections, tasks, instances and
-- controller objects.
--
-- IMPORTANT: this only sees what is routed through it. It does not and cannot
-- observe connections made with a plain signal:Connect() elsewhere in the game.
-- Use it by temporarily swapping calls in the system under investigation:
--
--   local Tracker = require(path.ConnectionTracker)
--   local conn = Tracker.connect(humanoid.Died, onDied, "Combat.Died")
--   Tracker.spawn("Combat.dot", function() ... end)
--   Tracker.instance(projectile, "Projectile")
--   local scope = Tracker.scope("Round")   -- scope:add(x) ... scope:cleanup()
--
-- Then run the gameplay cycle and read Tracker.report(): tags whose live count
-- grows with every cycle are leaking.

local Tracker = {}

local liveConnections = {} -- wrapper -> record
local liveThreads = {} -- thread -> record
local liveInstances = setmetatable({}, { __mode = "k" }) -- instance -> record
local totals = { connections = 0, disconnects = 0, tasks = 0, instances = 0, scopes = 0 }
local liveScopes = {}

local function site(level: number): string
	local src, line = debug.info(level + 1, "sl")
	return string.format("%s:%s", tostring(src), tostring(line))
end

local Wrapper = {}
Wrapper.__index = Wrapper

function Wrapper:Disconnect()
	if self.Connected then
		self.Connected = false
		self._conn:Disconnect()
		liveConnections[self] = nil
		totals.disconnects += 1
	end
end
Wrapper.Destroy = Wrapper.Disconnect

local function wrap(conn: RBXScriptConnection, tag: string?, where: string)
	local w = setmetatable({ _conn = conn, Connected = true }, Wrapper)
	liveConnections[w] = { tag = tag or "(untagged)", site = where, t = os.clock() }
	totals.connections += 1
	return w
end

function Tracker.connect(signal: RBXScriptSignal, fn: (...any) -> (), tag: string?)
	return wrap(signal:Connect(fn), tag, site(2))
end

function Tracker.once(signal: RBXScriptSignal, fn: (...any) -> (), tag: string?)
	local w
	w = wrap(
		signal:Once(function(...)
			if w then
				w.Connected = false
				liveConnections[w] = nil
				totals.disconnects += 1
			end
			fn(...)
		end),
		tag,
		site(2)
	)
	return w
end

local function trackThread(thread: thread, tag: string, where: string)
	liveThreads[thread] = { tag = tag, site = where, t = os.clock() }
	totals.tasks += 1
end

function Tracker.spawn(tag: string, fn: (...any) -> (), ...: any): thread
	local thread = task.spawn(fn, ...)
	trackThread(thread, tag, site(2))
	return thread
end

function Tracker.defer(tag: string, fn: (...any) -> (), ...: any): thread
	local thread = task.defer(fn, ...)
	trackThread(thread, tag, site(2))
	return thread
end

function Tracker.delay(tag: string, seconds: number, fn: (...any) -> (), ...: any): thread
	local thread = task.delay(seconds, fn, ...)
	trackThread(thread, tag, site(2))
	return thread
end

-- Tracks an Instance until it is destroyed.
function Tracker.instance(inst: Instance, tag: string)
	local record = { tag = tag, site = site(2), t = os.clock(), alive = true }
	liveInstances[inst] = record
	totals.instances += 1
	inst.Destroying:Once(function()
		record.alive = false
		liveInstances[inst] = nil
	end)
	return inst
end

-- A small cleanup scope (maid/janitor style) that also reports what it held.
local Scope = {}
Scope.__index = Scope

function Tracker.scope(name: string)
	local scope = setmetatable({ name = name, _items = {}, _t = os.clock(), cleaned = false }, Scope)
	liveScopes[scope] = true
	totals.scopes += 1
	return scope
end

function Scope:add(item: any)
	table.insert(self._items, item)
	return item
end

function Scope:connect(signal: RBXScriptSignal, fn: (...any) -> (), tag: string?)
	return self:add(wrap(signal:Connect(fn), tag or self.name, site(2)))
end

function Scope:cleanup()
	if self.cleaned then
		return
	end
	self.cleaned = true
	liveScopes[self] = nil
	for i = #self._items, 1, -1 do
		local item = self._items[i]
		local t = typeof(item)
		if t == "RBXScriptConnection" then
			item:Disconnect()
		elseif t == "Instance" then
			item:Destroy()
		elseif t == "thread" then
			pcall(task.cancel, item)
		elseif t == "function" then
			item()
		elseif t == "table" then
			if type(item.Disconnect) == "function" then
				item:Disconnect()
			elseif type(item.Destroy) == "function" then
				item:Destroy()
			elseif type(item.cleanup) == "function" then
				item:cleanup()
			end
		end
	end
	table.clear(self._items)
end
Scope.Destroy = Scope.cleanup

local function sweepThreads()
	for thread in liveThreads do
		if coroutine.status(thread) == "dead" then
			liveThreads[thread] = nil
		end
	end
end

-- Flat { "Connections.<tag>" = n, "Tasks.<tag>" = n, ... } for MemoryAudit.
function Tracker.counts(): { [string]: number }
	sweepThreads()
	local out = {}
	for _, rec in liveConnections do
		local key = "Connections." .. rec.tag
		out[key] = (out[key] or 0) + 1
	end
	for _, rec in liveThreads do
		local key = "Tasks." .. rec.tag
		out[key] = (out[key] or 0) + 1
	end
	for _, rec in liveInstances do
		if rec.alive then
			local key = "Instances." .. rec.tag
			out[key] = (out[key] or 0) + 1
		end
	end
	local scopes = 0
	for _ in liveScopes do
		scopes += 1
	end
	if scopes > 0 then
		out["Scopes.live"] = scopes
	end
	return out
end

local function group(records, top: number)
	local now = os.clock()
	local byKey = {}
	for _, rec in records do
		if rec.alive ~= false then
			local key = rec.tag .. " @ " .. rec.site
			local g = byKey[key]
			if not g then
				g = { tag = rec.tag, site = rec.site, live = 0, oldestS = 0 }
				byKey[key] = g
			end
			g.live += 1
			g.oldestS = math.max(g.oldestS, now - rec.t)
		end
	end
	local list = {}
	for _, g in byKey do
		g.oldestS = math.round(g.oldestS * 10) / 10
		table.insert(list, g)
	end
	table.sort(list, function(a, b)
		return a.live > b.live
	end)
	for i = #list, top + 1, -1 do
		list[i] = nil
	end
	return list
end

function Tracker.report(args)
	args = args or {}
	sweepThreads()
	local top = args.top or 25
	local live = { connections = 0, tasks = 0, instances = 0, scopes = 0 }
	for _ in liveConnections do
		live.connections += 1
	end
	for _ in liveThreads do
		live.tasks += 1
	end
	for _, rec in liveInstances do
		if rec.alive then
			live.instances += 1
		end
	end
	for _ in liveScopes do
		live.scopes += 1
	end
	return {
		schema = "perfkit.tracker/1",
		coverage = "only connections, tasks, instances and scopes created through ConnectionTracker are counted",
		live = live,
		created = totals,
		connections = group(liveConnections, top),
		tasks = group(liveThreads, top),
		instances = group(liveInstances, top),
		provenance = "measured",
	}
end

function Tracker.reset()
	table.clear(liveConnections)
	table.clear(liveThreads)
	table.clear(liveInstances)
	table.clear(liveScopes)
	for k in totals do
		totals[k] = 0
	end
end

return Tracker
