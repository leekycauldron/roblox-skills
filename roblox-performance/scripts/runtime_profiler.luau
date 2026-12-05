--!nonstrict
-- Lightweight frame-time / engine-stat sampler for client and server.
-- Measures its own cost and reports it alongside the results.
--
--   local p = RuntimeProfiler.new({ label = "baseline" })
--   p:start(); task.wait(30); local report = p:stop()
--
-- Frame time is the delta between consecutive frames (PreRender on the
-- client, Heartbeat on the server), so it includes everything the engine did,
-- not only scripts. Use the MicroProfiler to attribute time inside a frame.

local RunService = game:GetService("RunService")
local Stats = game:GetService("Stats")

local Util = require(script.Parent.Util)

local RuntimeProfiler = {}
RuntimeProfiler.__index = RuntimeProfiler

-- Stats members probed at start; anything unreadable in this context is
-- reported under `unavailable` instead of silently dropped.
local STAT_PROPS = {
	"HeartbeatTime",
	"PhysicsStepTime",
	"RenderCPUFrameTime",
	"RenderGPUFrameTime",
	"FrameTime",
	"DataReceiveKbps",
	"DataSendKbps",
	"PhysicsReceiveKbps",
	"PhysicsSendKbps",
	"InstanceCount",
	"PrimitivesCount",
	"MovingPrimitivesCount",
	"ContactsCount",
	"SceneDrawcallCount",
	"SceneTriangleCount",
	"ShadowsDrawcallCount",
	"ShadowsTriangleCount",
	"UI2DDrawcallCount",
	"UI2DTriangleCount",
	"UI3DDrawcallCount",
	"UI3DTriangleCount",
}

-- Seconds -> milliseconds for the three members that report seconds.
-- Reported in milliseconds under the name on the right.
local SECONDS_PROPS = {
	HeartbeatTime = "HeartbeatTimeMs",
	PhysicsStepTime = "PhysicsStepTimeMs",
	RenderCPUFrameTime = "RenderCPUFrameTimeMs",
	RenderGPUFrameTime = "RenderGPUFrameTimeMs",
	FrameTime = "FrameTimeMs",
}

local CLIENT_ONLY = {
	RenderCPUFrameTime = true,
	RenderGPUFrameTime = true,
	FrameTime = true,
	SceneDrawcallCount = true,
	SceneTriangleCount = true,
	ShadowsDrawcallCount = true,
	ShadowsTriangleCount = true,
	UI2DDrawcallCount = true,
	UI2DTriangleCount = true,
	UI3DDrawcallCount = true,
	UI3DTriangleCount = true,
}

export type Options = {
	label: string?,
	statInterval: number?, -- seconds between engine-stat samples (default 0.5)
	maxFrames: number?, -- ring capacity (default 72000 = 20 min at 60 FPS)
	memoryTags: boolean?, -- sample per-tag memory (default true)
	budgetMs: number?, -- frame budget (default 16.67); frames over 1.2x this count as over budget
}

-- Shared named-scope accounting, e.g. RuntimeProfiler.scope("Fireball", fn).
-- Also emits debug.profilebegin/end so the scope shows in the MicroProfiler.
local scopes: { [string]: { count: number, totalMs: number, maxMs: number } } = {}

function RuntimeProfiler.scope<T...>(name: string, fn: (...any) -> T..., ...: any): T...
	debug.profilebegin(name)
	local t0 = os.clock()
	local results = table.pack(fn(...))
	local ms = (os.clock() - t0) * 1000
	debug.profileend()
	local s = scopes[name]
	if not s then
		s = { count = 0, totalMs = 0, maxMs = 0 }
		scopes[name] = s
	end
	s.count += 1
	s.totalMs += ms
	if ms > s.maxMs then
		s.maxMs = ms
	end
	return table.unpack(results, 1, results.n)
end

function RuntimeProfiler.resetScopes()
	table.clear(scopes)
end

function RuntimeProfiler.scopeReport(): { any }
	local list = {}
	for name, s in scopes do
		table.insert(list, {
			name = name,
			count = s.count,
			totalMs = Util.round(s.totalMs, 3),
			meanMs = Util.round(s.totalMs / math.max(s.count, 1), 4),
			maxMs = Util.round(s.maxMs, 3),
		})
	end
	table.sort(list, function(a, b)
		return a.totalMs > b.totalMs
	end)
	return list
end

function RuntimeProfiler.new(options: Options?)
	local opts: Options = options or {}
	local isClient = RunService:IsClient() and RunService:IsRunning()
	local self = setmetatable({
		label = opts.label or "profile",
		statInterval = opts.statInterval or 0.5,
		maxFrames = opts.maxFrames or 72000,
		memoryTags = opts.memoryTags ~= false,
		budgetMs = opts.budgetMs,
		isClient = isClient,
		running = false,
		_frames = {} :: { number },
		_frameCount = 0,
		_dropped = 0,
		_heartbeats = {} :: { number },
		_heartbeatCount = 0,
		_overheadS = 0,
		_series = {} :: { [string]: { number } },
		_seriesT = {} :: { number },
		_available = {} :: { string },
		_unavailable = {} :: { string },
		_tags = {} :: { any },
		_markers = {} :: { any },
		_conns = {} :: { RBXScriptConnection },
		_t0 = 0,
		_lastStat = 0,
	}, RuntimeProfiler)
	return self
end

function RuntimeProfiler:_probe()
	table.clear(self._available)
	table.clear(self._unavailable)
	for _, prop in STAT_PROPS do
		local v, ok = Util.safeGet(Stats, prop)
		if CLIENT_ONLY[prop] and not self.isClient then
			-- These read 0 on a server; leaving them out avoids fake zeros.
			table.insert(self._unavailable, "Stats." .. prop .. " (client only)")
		elseif ok and type(v) == "number" then
			table.insert(self._available, prop)
			self._series[SECONDS_PROPS[prop] or prop] = {}
		else
			table.insert(self._unavailable, "Stats." .. prop)
		end
	end
	local okTotal = pcall(function()
		return Stats:GetTotalMemoryUsageMb()
	end)
	self._hasTotalMem = okTotal
	if okTotal then
		self._series.TotalMemoryMb = {}
	else
		table.insert(self._unavailable, "Stats:GetTotalMemoryUsageMb")
	end
	self._series.LuaHeapKb = {}
	table.clear(self._tags)
	local tracking = Util.safeGet(Stats, "MemoryTrackingEnabled")
	if self.memoryTags and tracking == false then
		table.insert(self._unavailable, "per-tag memory (Stats.MemoryTrackingEnabled is false)")
	elseif self.memoryTags then
		for _, tag in Enum.DeveloperMemoryTag:GetEnumItems() do
			local ok, v = pcall(function()
				return Stats:GetMemoryUsageMbForTag(tag)
			end)
			if ok and type(v) == "number" then
				table.insert(self._tags, tag)
				self._series["Mem." .. tag.Name] = {}
			end
		end
		if #self._tags == 0 then
			table.insert(self._unavailable, "Stats:GetMemoryUsageMbForTag")
		end
	end
end

function RuntimeProfiler:_sampleStats(now: number)
	table.insert(self._seriesT, now - self._t0)
	for _, prop in self._available do
		local v = (Stats :: any)[prop]
		local msName = SECONDS_PROPS[prop]
		if msName then
			table.insert(self._series[msName], v * 1000)
		else
			table.insert(self._series[prop], v)
		end
	end
	if self._hasTotalMem then
		table.insert(self._series.TotalMemoryMb, Stats:GetTotalMemoryUsageMb())
	end
	table.insert(self._series.LuaHeapKb, gcinfo())
	for _, tag in self._tags do
		table.insert(self._series["Mem." .. tag.Name], Stats:GetMemoryUsageMbForTag(tag))
	end
end

function RuntimeProfiler:start()
	if self.running then
		return
	end
	self.running = true
	self:_probe()
	self._frames = table.create(math.min(self.maxFrames, 8192))
	self._frameCount = 0
	self._heartbeats = table.create(4096)
	self._heartbeatCount = 0
	self._overheadS = 0
	self._t0 = os.clock()
	self._lastStat = 0
	self:_sampleStats(self._t0)

	local function onFrame(dt: number)
		local c0 = os.clock()
		local n = self._frameCount
		if n < self.maxFrames then
			n += 1
			self._frames[n] = dt * 1000
			self._frameCount = n
		else
			self._dropped += 1
		end
		if c0 - self._lastStat >= self.statInterval then
			self._lastStat = c0
			self:_sampleStats(c0)
		end
		self._overheadS += os.clock() - c0
	end

	if self.isClient then
		table.insert(self._conns, RunService.PreRender:Connect(onFrame))
		-- Heartbeat delta is kept separately on the client: it shows whether
		-- simulation keeps pace when rendering is the bottleneck.
		table.insert(
			self._conns,
			RunService.Heartbeat:Connect(function(dt: number)
				local c0 = os.clock()
				local n = self._heartbeatCount
				if n < self.maxFrames then
					n += 1
					self._heartbeats[n] = dt * 1000
					self._heartbeatCount = n
				end
				self._overheadS += os.clock() - c0
			end)
		)
	else
		table.insert(self._conns, RunService.Heartbeat:Connect(onFrame))
	end
end

function RuntimeProfiler:mark(name: string)
	table.insert(self._markers, { name = name, t = Util.round(os.clock() - self._t0, 3), frame = self._frameCount })
end

local function seriesSummary(values: { number })
	local n = #values
	if n == 0 then
		return nil
	end
	local s = Util.summarize(values)
	return {
		first = Util.round(values[1], 3),
		last = Util.round(values[n], 3),
		min = Util.round(s.min, 3),
		max = Util.round(s.max, 3),
		mean = Util.round(s.mean, 3),
		p95 = Util.round(s.p95, 3),
		samples = n,
	}
end

local function roundSummary(s: Util.Summary)
	return {
		n = s.n,
		mean = Util.round(s.mean, 3),
		median = Util.round(s.median, 3),
		p95 = Util.round(s.p95, 3),
		p99 = Util.round(s.p99, 3),
		min = Util.round(s.min, 3),
		max = Util.round(s.max, 3),
		stdev = Util.round(s.stdev, 3),
	}
end

function RuntimeProfiler:stop(): any
	if not self.running then
		return nil
	end
	self.running = false
	for _, c in self._conns do
		c:Disconnect()
	end
	table.clear(self._conns)
	local now = os.clock()
	self:_sampleStats(now)
	local duration = now - self._t0
	local n = self._frameCount
	local frames = self._frames
	local ft = Util.summarize(frames, n)

	-- A frame-capped game sits a hair either side of its budget, so "over
	-- budget" allows 20% jitter (20 ms at 60 FPS, 40 ms at 30 FPS).
	local budget = self.budgetMs or 16.67
	local overAt = budget * 1.2
	local spikes = { overBudget = 0, overBudgetThresholdMs = Util.round(overAt, 2), over33ms = 0, over50ms = 0, over100ms = 0, over2xMedian = 0 }
	local worst = {}
	local elapsed = 0
	for i = 1, n do
		local ms = frames[i]
		elapsed += ms
		if ms > overAt then
			spikes.overBudget += 1
		end
		if ms > 33.34 then
			spikes.over33ms += 1
		end
		if ms > 50 then
			spikes.over50ms += 1
		end
		if ms > 100 then
			spikes.over100ms += 1
		end
		if ms > ft.median * 2 then
			spikes.over2xMedian += 1
		end
		if #worst < 10 or ms > worst[#worst].ms then
			table.insert(worst, { ms = Util.round(ms, 2), atS = Util.round(elapsed / 1000, 2), frame = i })
			table.sort(worst, function(a, b)
				return a.ms > b.ms
			end)
			worst[11] = nil
		end
	end

	-- Degradation: compare the first and last third of the run.
	local degradation = nil
	if n >= 90 then
		local third = math.floor(n / 3)
		local first, last = table.create(third), table.create(third)
		for i = 1, third do
			first[i] = frames[i]
			last[i] = frames[n - third + i]
		end
		local a, b = Util.summarize(first), Util.summarize(last)
		degradation = {
			firstThirdMedianMs = Util.round(a.median, 3),
			lastThirdMedianMs = Util.round(b.median, 3),
			firstThirdP95Ms = Util.round(a.p95, 3),
			lastThirdP95Ms = Util.round(b.p95, 3),
			medianChangePct = if a.median > 0 then Util.round((b.median - a.median) / a.median * 100, 1) else 0,
		}
	end

	local stats = {}
	local memory = {}
	for name, values in self._series do
		local s = seriesSummary(values)
		if s then
			if string.sub(name, 1, 4) == "Mem." or name == "TotalMemoryMb" or name == "LuaHeapKb" then
				local slope, r2 = Util.linearFit(self._seriesT, values)
				s.slopePerMin = Util.round(slope * 60, 4)
				s.r2 = Util.round(r2, 3)
				memory[name] = s
			else
				stats[name] = s
			end
		end
	end

	local confidence = {}
	if n < 20 then
		table.insert(confidence, "fewer than 20 frames: percentiles are not meaningful")
	elseif n < 100 then
		table.insert(confidence, "fewer than 100 frames: P99 is low-confidence")
	end
	if self._dropped > 0 then
		table.insert(confidence, string.format("%d frames not recorded (maxFrames reached)", self._dropped))
	end

	local report = {
		schema = "perfkit.profile/1",
		label = self.label,
		context = if self.isClient then "client" else "server",
		frameSource = if self.isClient then "RunService.PreRender delta" else "RunService.Heartbeat delta",
		isStudio = RunService:IsStudio(),
		durationS = Util.round(duration, 2),
		frames = n,
		fps = {
			mean = if duration > 0 then Util.round(n / duration, 2) else 0,
			fromMedianFrameTime = if ft.median > 0 then Util.round(1000 / ft.median, 2) else 0,
			onePercentLow = if ft.p99 > 0 then Util.round(1000 / ft.p99, 2) else 0,
		},
		frameTimeMs = roundSummary(ft),
		heartbeatMs = if self.isClient
			then roundSummary(Util.summarize(self._heartbeats, self._heartbeatCount))
			else nil,
		budgetMs = budget,
		spikes = spikes,
		worstFrames = worst,
		degradation = degradation,
		stats = stats,
		memory = memory,
		scopes = RuntimeProfiler.scopeReport(),
		markers = self._markers,
		overhead = {
			totalMs = Util.round(self._overheadS * 1000, 3),
			meanMsPerFrame = if n > 0 then Util.round(self._overheadS * 1000 / n, 5) else 0,
			pctOfFrameTime = if elapsed > 0 then Util.round(self._overheadS * 1000 / elapsed * 100, 4) else 0,
			note = "time spent inside the profiler's own callbacks, measured with os.clock",
		},
		unavailable = self._unavailable,
		confidence = confidence,
		provenance = "measured",
	}
	return report
end

-- Convenience: blocking profile for `seconds`.
function RuntimeProfiler.run(seconds: number, options: Options?): any
	local p = RuntimeProfiler.new(options)
	p:start()
	task.wait(seconds)
	return p:stop()
end

-- Raw frame times (ms) of the last run, for histograms. Capped at `limit`
-- by even subsampling so the payload stays small.
function RuntimeProfiler:frameSamples(limit: number?): { number }
	local n = self._frameCount
	local cap = limit or 2000
	local out = {}
	if n <= cap then
		for i = 1, n do
			out[i] = Util.round(self._frames[i], 2)
		end
	else
		for i = 1, cap do
			out[i] = Util.round(self._frames[math.floor((i - 1) * n / cap) + 1], 2)
		end
	end
	return out
end

return RuntimeProfiler
