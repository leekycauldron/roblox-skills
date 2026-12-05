--!nonstrict
-- UpdateScheduler: one loop that updates many things within a time budget,
-- instead of one loop per NPC / status effect / cooldown.
--
--   local scheduler = UpdateScheduler.new({ budgetMs = 2 })
--   local handle = scheduler:add(npc, function(npc, dt) npc:think(dt) end, 0.2)
--   scheduler:setInterval(handle, 1.0)      -- e.g. far from every player
--   RunService.Heartbeat:Connect(function(dt) scheduler:step(dt) end)
--
-- Each item is updated at most once per `interval` seconds and receives the
-- real time since its own last update, so slower rates stay correct. Items are
-- visited round-robin; when the budget runs out the rest wait for the next
-- step, which spreads spikes across frames. stats() reports how late the
-- most-starved item is, so you can see when the budget is too small.
--
-- Keep gameplay outcomes (damage ticks, cooldown expiry) correct by using the
-- dt passed in, never by assuming a fixed rate.

local UpdateScheduler = {}
UpdateScheduler.__index = UpdateScheduler

function UpdateScheduler.new(options)
	options = options or {}
	return setmetatable({
		budgetMs = options.budgetMs or 2,
		_clock = options.clock or os.clock,
		_items = {},
		_cursor = 0,
		_time = 0,
		_stats = { steps = 0, updates = 0, budgetExhausted = 0, maxLatenessS = 0, lastStepMs = 0, errors = 0 },
	}, UpdateScheduler)
end

function UpdateScheduler:add(item: any, fn: (any, number) -> (), interval: number?)
	local handle = { item = item, fn = fn, interval = interval or 0, last = self._time, dueAt = self._time, alive = true }
	-- Spread initial due times so items added together do not all fire together.
	if handle.interval > 0 then
		handle.dueAt = self._time + (#self._items % 16) / 16 * handle.interval
	end
	table.insert(self._items, handle)
	return handle
end

function UpdateScheduler:remove(handle)
	handle.alive = false
end

function UpdateScheduler:setInterval(handle, interval: number)
	handle.interval = interval
end

function UpdateScheduler:count(): number
	return #self._items
end

function UpdateScheduler:step(dt: number)
	self._time += dt
	local now = self._time
	local items = self._items
	local n = #items
	local stats = self._stats
	stats.steps += 1
	if n == 0 then
		return
	end
	local clock = self._clock
	local started = clock()
	local budget = self.budgetMs / 1000
	local visited = 0
	local cursor = self._cursor
	local exhausted = false
	while visited < n do
		cursor = cursor % n + 1
		visited += 1
		local h = items[cursor]
		if not h.alive then
			-- Swap-remove; revisit this slot.
			items[cursor] = items[n]
			items[n] = nil
			n -= 1
			cursor -= 1
			visited -= 1
			if n == 0 then
				break
			end
		elseif now >= h.dueAt then
			local lateness = now - h.dueAt
			if lateness > stats.maxLatenessS then
				stats.maxLatenessS = lateness
			end
			local elapsed = now - h.last
			h.last = now
			h.dueAt = now + h.interval
			local ok = pcall(h.fn, h.item, elapsed)
			stats.updates += 1
			if not ok then
				stats.errors += 1
			end
			if clock() - started >= budget then
				exhausted = visited < n
				break
			end
		end
	end
	self._cursor = if n > 0 then cursor % n else 0
	if exhausted then
		stats.budgetExhausted += 1
	end
	stats.lastStepMs = (clock() - started) * 1000
end

function UpdateScheduler:stats()
	local s = table.clone(self._stats)
	s.items = #self._items
	return s
end

function UpdateScheduler:resetStats()
	self._stats = { steps = 0, updates = 0, budgetExhausted = 0, maxLatenessS = 0, lastStepMs = 0, errors = 0 }
end

return UpdateScheduler
