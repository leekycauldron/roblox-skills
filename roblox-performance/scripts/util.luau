--!nonstrict
-- PerfKit shared helpers. No game state, no side effects.

local Util = {}

-- Provenance labels attached to every reported number so reports can
-- distinguish measurements from configuration, estimates and gaps.
Util.Provenance = {
	Measured = "measured", -- read from the engine at runtime
	Config = "config", -- a property/setting value
	Static = "static", -- derived from the DataModel or source without running it
	Estimate = "estimate", -- a proxy computed from other values
	Assumption = "assumption", -- supplied by a human/agent, not verified
	Unavailable = "unavailable", -- could not be read in this context
}

function Util.safeGet(inst: any, prop: string): (any, boolean)
	local ok, value = pcall(function()
		return inst[prop]
	end)
	if ok then
		return value, true
	end
	return nil, false
end

function Util.safeCall(fn: (...any) -> ...any, ...: any): (boolean, any)
	return pcall(fn, ...)
end

function Util.path(inst: Instance?): string
	if not inst then
		return "(nil)"
	end
	local ok, name = pcall(function()
		return inst:GetFullName()
	end)
	return if ok then name else "(inaccessible)"
end

-- p in [0, 100]; `sorted` must be ascending. Linear interpolation.
function Util.percentile(sorted: { number }, p: number): number
	local n = #sorted
	if n == 0 then
		return 0
	end
	if n == 1 then
		return sorted[1]
	end
	local rank = (p / 100) * (n - 1) + 1
	local lo = math.floor(rank)
	local hi = math.min(lo + 1, n)
	local frac = rank - lo
	return sorted[lo] + (sorted[hi] - sorted[lo]) * frac
end

export type Summary = {
	n: number,
	mean: number,
	median: number,
	p95: number,
	p99: number,
	min: number,
	max: number,
	stdev: number,
}

-- Percentiles are only meaningful with enough samples; callers should check
-- `n` (reports mark P95 below 20 samples and P99 below 100 as low-confidence).
function Util.summarize(samples: { number }, count: number?): Summary
	local n = count or #samples
	if n == 0 then
		return { n = 0, mean = 0, median = 0, p95 = 0, p99 = 0, min = 0, max = 0, stdev = 0 }
	end
	local sorted = table.create(n)
	local sum = 0
	for i = 1, n do
		local v = samples[i]
		sorted[i] = v
		sum += v
	end
	table.sort(sorted)
	local mean = sum / n
	local var = 0
	for i = 1, n do
		local d = sorted[i] - mean
		var += d * d
	end
	return {
		n = n,
		mean = mean,
		median = Util.percentile(sorted, 50),
		p95 = Util.percentile(sorted, 95),
		p99 = Util.percentile(sorted, 99),
		min = sorted[1],
		max = sorted[n],
		stdev = math.sqrt(var / n),
	}
end

-- Least-squares slope and r^2 of ys against xs.
function Util.linearFit(xs: { number }, ys: { number }): (number, number)
	local n = #xs
	if n < 2 then
		return 0, 0
	end
	local sx, sy, sxx, sxy, syy = 0, 0, 0, 0, 0
	for i = 1, n do
		local x, y = xs[i], ys[i]
		sx += x
		sy += y
		sxx += x * x
		sxy += x * y
		syy += y * y
	end
	local denom = n * sxx - sx * sx
	if denom == 0 then
		return 0, 0
	end
	local slope = (n * sxy - sx * sy) / denom
	local rden = (n * sxx - sx * sx) * (n * syy - sy * sy)
	local r2 = if rden <= 0 then 0 else ((n * sxy - sx * sy) ^ 2) / rden
	return slope, r2
end

-- Sorts a {key -> number} map descending and returns the top `limit` entries.
function Util.top(map: { [any]: number }, limit: number?, keyName: string?, valueName: string?): { any }
	local list = {}
	for k, v in map do
		table.insert(list, { [keyName or "name"] = tostring(k), [valueName or "count"] = v })
	end
	local vn = valueName or "count"
	table.sort(list, function(a, b)
		if a[vn] == b[vn] then
			return a[keyName or "name"] < b[keyName or "name"]
		end
		return a[vn] > b[vn]
	end)
	if limit and #list > limit then
		for i = #list, limit + 1, -1 do
			list[i] = nil
		end
	end
	return list
end

function Util.round(v: number, places: number?): number
	local m = 10 ^ (places or 2)
	return math.round(v * m) / m
end

-- Application-level size estimate for a value sent through a RemoteEvent.
-- This is NOT the wire size: Roblox does not expose per-remote byte counts.
-- The figures follow the commonly published per-type overheads and are only
-- useful for ranking remotes and spotting large payloads.
local SIZE_BY_TYPE: { [string]: number } = {
	["nil"] = 1,
	boolean = 2,
	number = 9,
	Vector3 = 13,
	Vector2 = 9,
	CFrame = 20,
	Color3 = 13,
	UDim2 = 17,
	UDim = 9,
	EnumItem = 5,
	Instance = 5,
	BrickColor = 5,
	NumberRange = 9,
	Vector3int16 = 7,
	Vector2int16 = 5,
}

function Util.estimateSize(value: any, depth: number?): number
	local d = depth or 0
	local t = typeof(value)
	if t == "string" then
		return 2 + #value
	elseif t == "buffer" then
		return 2 + buffer.len(value)
	elseif t == "table" then
		if d > 8 then
			return 2
		end
		local total = 2
		for k, v in value do
			total += Util.estimateSize(k, d + 1) + Util.estimateSize(v, d + 1)
		end
		return total
	end
	return SIZE_BY_TYPE[t] or 8
end

function Util.estimateArgsSize(...: any): number
	local total = 0
	for i = 1, select("#", ...) do
		total += Util.estimateSize((select(i, ...)))
	end
	return total
end

-- Iterates descendants of `roots`, yielding every `chunk` instances so a large
-- place does not freeze Studio or the server while being audited.
function Util.forEachDescendant(roots: { Instance }, fn: (Instance) -> (), chunk: number?)
	local step = chunk or 4000
	local seen = 0
	for _, root in roots do
		local ok, list = pcall(function()
			return root:GetDescendants()
		end)
		if ok then
			for _, inst in list do
				fn(inst)
				seen += 1
				if seen % step == 0 then
					task.wait()
				end
			end
		end
	end
	return seen
end

function Util.service(name: string): Instance?
	local ok, svc = pcall(function()
		return game:GetService(name)
	end)
	return if ok then svc else nil
end

-- Default audit roots: everything a creator authors. CoreGui and plugin
-- containers are excluded on purpose.
function Util.defaultRoots(): { Instance }
	local roots = {}
	for _, name in
		{
			"Workspace",
			"Lighting",
			"MaterialService",
			"ReplicatedFirst",
			"ReplicatedStorage",
			"ServerScriptService",
			"ServerStorage",
			"StarterGui",
			"StarterPack",
			"StarterPlayer",
			"SoundService",
			"Teams",
		}
	do
		local svc = Util.service(name)
		if svc then
			table.insert(roots, svc)
		end
	end
	return roots
end

function Util.contextName(): string
	local RunService = game:GetService("RunService")
	if not RunService:IsRunning() then
		return "edit"
	end
	if RunService:IsClient() then
		return "client"
	end
	return "server"
end

-- True for anything PerfKit itself created, so audits can exclude it.
function Util.isPerfKit(inst: Instance): boolean
	local cur: Instance? = inst
	while cur do
		if string.sub(cur.Name, 1, 9) == "__PerfKit" then
			return true
		end
		cur = cur.Parent
	end
	return false
end

return Util
