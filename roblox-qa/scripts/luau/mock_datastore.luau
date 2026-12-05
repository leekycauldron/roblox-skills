-- mock_datastore: an in-memory DataStoreService with failure injection and an operation log.
-- Instrumented game scripts receive `M.service` instead of the real service, so no test can
-- reach production data. Outside an active QA run `M.service` IS the real service.
return function(import)
	local U = import("util")
	local HttpService = game:GetService("HttpService")
	local Real = game:GetService("DataStoreService")
	local M = {}

	local cfg = { failReads = false, failWrites = false, failFirstReads = 0, latency = 0, seedAnyKey = nil }
	local active = false
	local stores = {} -- storeId -> { name, ordered, data = { key -> entry } }
	local log = {} -- { t, store, key, op, ok, error }
	local invalid = {}
	local t0 = os.clock()
	local readAttempts = 0

	local function shouldFail(setting)
		if setting == true then
			return true
		elseif type(setting) == "number" then
			return math.random() < setting
		end
		return false
	end

	local function record(store, key, op, ok, err)
		table.insert(log, { t = os.clock() - t0, store = store.name, key = tostring(key), op = op, ok = ok, error = err })
	end

	local function validate(value, path, seen)
		local tv = typeof(value)
		if tv == "number" then
			if value ~= value or value == math.huge or value == -math.huge then
				return path .. " is " .. tostring(value)
			end
		elseif tv == "table" then
			seen = seen or {}
			if seen[value] then
				return path .. " is cyclic"
			end
			seen[value] = true
			local n, hasString, hasNumber = #value, false, false
			for k, v in value do
				if type(k) == "string" then
					hasString = true
				elseif type(k) == "number" then
					hasNumber = true
					if k < 1 or k > n or k % 1 ~= 0 then
						return path .. " is a sparse or non-integer array (key " .. tostring(k) .. ")"
					end
				else
					return path .. " has a " .. typeof(k) .. " key"
				end
				local err = validate(v, path .. "." .. tostring(k), seen)
				if err then
					return err
				end
			end
			if hasString and hasNumber then
				return path .. " mixes array and dictionary keys"
			end
			seen[value] = nil
		elseif tv ~= "string" and tv ~= "boolean" and tv ~= "nil" then
			return path .. " is a " .. tv .. " (not storable)"
		end
		return nil
	end

	local function entryFor(store, key, materialize)
		local e = store.data[key]
		if not e and materialize and cfg.seedAnyKey ~= nil and not store.ordered then
			e = { value = U.deepCopy(cfg.seedAnyKey), version = 1, seeded = true,
				original = HttpService:JSONEncode(cfg.seedAnyKey), userIds = {}, created = os.time(), updated = os.time() }
			store.data[key] = e
		end
		return e
	end

	local function keyInfo(e)
		return {
			Version = tostring(e.version), CreatedTime = e.created * 1000, UpdatedTime = e.updated * 1000,
			GetUserIds = function()
				return e.userIds or {}
			end,
			GetMetadata = function()
				return e.metadata or {}
			end,
		}
	end

	local function delay()
		if cfg.latency and cfg.latency > 0 then
			task.wait(cfg.latency)
		end
	end

	local function readFails()
		readAttempts += 1
		return readAttempts <= (cfg.failFirstReads or 0) or shouldFail(cfg.failReads)
	end

	local SIM_ERR = "502: API Services rejected request with error. (roblox-qa simulated %s failure)"

	local function makeStore(name, scope, ordered)
		local id = (ordered and "ordered:" or "") .. name .. "/" .. (scope or "global")
		local store = stores[id]
		if store then
			return store.api
		end
		store = { name = id, ordered = ordered, data = {} }
		stores[id] = store
		local api = {}

		local function write(key, value, userIds, op)
			local problem = validate(value, "value", nil)
			if problem then
				table.insert(invalid, { store = id, key = tostring(key), op = op, problem = problem })
				record(store, key, op, false, "invalid data: " .. problem)
				error("104: Cannot store value in data store. " .. problem, 3)
			end
			if ordered and (type(value) ~= "number" or value % 1 ~= 0) then
				record(store, key, op, false, "ordered store requires integers")
				error("103: double is not allowed in data stores. Ordered data stores hold integers only.", 3)
			end
			local e = store.data[key]
			if not e then
				e = { version = 0, created = os.time() }
				store.data[key] = e
			end
			e.value = U.deepCopy(value)
			e.version += 1
			e.updated = os.time()
			e.userIds = userIds or e.userIds or {}
			return e
		end

		function api:GetAsync(key)
			delay()
			if readFails() then
				record(store, key, "GetAsync", false, "simulated")
				error(SIM_ERR:format("read"), 2)
			end
			local e = entryFor(store, key, true)
			record(store, key, "GetAsync", true)
			if e and e.value ~= nil then
				return U.deepCopy(e.value), keyInfo(e)
			end
			return nil, nil
		end

		function api:SetAsync(key, value, userIds)
			delay()
			if shouldFail(cfg.failWrites) then
				record(store, key, "SetAsync", false, "simulated")
				error(SIM_ERR:format("write"), 2)
			end
			entryFor(store, key, true)
			local e = write(key, value, userIds, "SetAsync")
			record(store, key, "SetAsync", true)
			return tostring(e.version)
		end

		function api:UpdateAsync(key, transform)
			delay()
			if readFails() or shouldFail(cfg.failWrites) then
				record(store, key, "UpdateAsync", false, "simulated")
				error(SIM_ERR:format("update"), 2)
			end
			local e = entryFor(store, key, true)
			local old = e and U.deepCopy(e.value) or nil
			local thread = coroutine.running()
			local new, userIds = transform(old, e and keyInfo(e) or nil)
			if coroutine.running() ~= thread then
				record(store, key, "UpdateAsync", false, "transform yielded")
			end
			if new == nil then
				record(store, key, "UpdateAsync(cancelled)", true)
				return nil
			end
			local w = write(key, new, userIds, "UpdateAsync")
			record(store, key, "UpdateAsync", true)
			return U.deepCopy(w.value), keyInfo(w)
		end

		function api:IncrementAsync(key, delta)
			delay()
			if shouldFail(cfg.failWrites) then
				record(store, key, "IncrementAsync", false, "simulated")
				error(SIM_ERR:format("write"), 2)
			end
			local e = entryFor(store, key, false)
			local cur = e and e.value or 0
			if type(cur) ~= "number" then
				record(store, key, "IncrementAsync", false, "not a number")
				error("IncrementAsync on a non-integer value", 2)
			end
			local w = write(key, cur + (delta or 1), nil, "IncrementAsync")
			record(store, key, "IncrementAsync", true)
			return w.value
		end

		function api:RemoveAsync(key)
			delay()
			if shouldFail(cfg.failWrites) then
				record(store, key, "RemoveAsync", false, "simulated")
				error(SIM_ERR:format("write"), 2)
			end
			local e = store.data[key]
			store.data[key] = nil
			record(store, key, "RemoveAsync", true)
			if e then
				return U.deepCopy(e.value), keyInfo(e)
			end
			return nil
		end

		local function pages(items)
			return {
				IsFinished = true,
				GetCurrentPage = function()
					return items
				end,
				AdvanceToNextPageAsync = function() end,
			}
		end

		function api:GetSortedAsync(ascending, pageSize, minValue, maxValue)
			delay()
			if readFails() then
				record(store, "*", "GetSortedAsync", false, "simulated")
				error(SIM_ERR:format("read"), 2)
			end
			local items = {}
			for key, e in store.data do
				if type(e.value) == "number" and (not minValue or e.value >= minValue) and (not maxValue or e.value <= maxValue) then
					table.insert(items, { key = key, value = e.value })
				end
			end
			table.sort(items, function(a, b)
				if ascending then
					return a.value < b.value
				end
				return a.value > b.value
			end)
			record(store, "*", "GetSortedAsync", true)
			return pages({ table.unpack(items, 1, pageSize or 100) })
		end

		function api:ListKeysAsync(prefix)
			local items = {}
			for key in store.data do
				if not prefix or prefix == "" or tostring(key):sub(1, #prefix) == prefix then
					table.insert(items, { KeyName = key })
				end
			end
			record(store, "*", "ListKeysAsync", true)
			return pages(items)
		end

		store.api = api
		return api
	end

	local service = {}
	function service:GetDataStore(name, scope)
		return makeStore(name, scope, false)
	end
	function service:GetGlobalDataStore()
		return makeStore("__global", nil, false)
	end
	function service:GetOrderedDataStore(name, scope)
		return makeStore(name, scope, true)
	end
	function service:GetRequestBudgetForRequestType()
		return 1000
	end
	setmetatable(service, {
		__index = function(_, k)
			local v = (Real :: any)[k]
			if type(v) == "function" then
				return function(_, ...)
					return v(Real, ...)
				end
			end
			return v
		end,
	})

	-- Public API ----------------------------------------------------------------------------
	function M.configure(new)
		for k, v in new do
			cfg[k] = v
		end
		if new.seedAnyKey == false then
			cfg.seedAnyKey = nil
		end
		if new.seed then
			for storeName, keys in new.seed do
				makeStore(storeName, nil, false)
				local store = stores[storeName .. "/global"]
				for key, value in keys do
					store.data[key] = { value = U.deepCopy(value), version = 1, seeded = true,
						original = HttpService:JSONEncode(value), userIds = {}, created = os.time(), updated = os.time() }
				end
			end
		end
	end

	function M.isActive()
		return active
	end

	function M.config()
		return cfg
	end

	function M.mark()
		return #log
	end

	function M.opsSince(mark)
		return { table.unpack(log, (mark or 0) + 1) }
	end

	function M.valuesFor(userId)
		local out = {}
		local id = tostring(userId)
		for storeId, store in stores do
			for key, e in store.data do
				if tostring(key):find(id, 1, true) then
					out[storeId .. ":" .. tostring(key)] = e.value
				end
			end
		end
		return out
	end

	function M.keys()
		local out = {}
		for storeId, store in stores do
			for key, e in store.data do
				table.insert(out, { store = storeId, key = tostring(key), version = e.version, seeded = e.seeded or false })
			end
		end
		return out
	end

	-- Per-key verdicts over the log since `mark`.
	function M.analyze(mark)
		local perKey = {}
		for i = (mark or 0) + 1, #log do
			local op = log[i]
			local id = op.store .. ":" .. op.key
			local k = perKey[id]
			if not k then
				k = { store = op.store, key = op.key, readsOk = 0, readsFailed = 0, writesOk = 0, writesFailed = 0, ops = {} }
				perKey[id] = k
			end
			table.insert(k.ops, string.format("%.2fs %s %s", op.t, op.op, op.ok and "ok" or ("FAILED " .. tostring(op.error))))
			local isRead = op.op == "GetAsync"
			local isWrite = op.op == "SetAsync" or op.op == "UpdateAsync" or op.op == "IncrementAsync" or op.op == "RemoveAsync"
			if isRead then
				if op.ok then
					k.readsOk += 1
				else
					k.readsFailed += 1
				end
			elseif isWrite then
				if op.ok then
					k.writesOk += 1
				else
					k.writesFailed += 1
				end
			end
			if op.op == "UpdateAsync" and op.ok then
				k.readsOk += 1 -- UpdateAsync reads the current value as part of the write
			end
		end
		local findings = {}
		for id, k in perKey do
			local store = stores[k.store]
			local e = store and store.data[k.key]
			local changed = nil
			if e and e.original then
				changed = HttpService:JSONEncode(U.sanitize(e.value)) ~= e.original
			end
			k.seededValueChanged = changed
			if k.readsFailed > 0 and k.readsOk == 0 and k.writesOk > 0 then
				table.insert(findings, {
					kind = "write-after-failed-read", key = id, ops = k.ops, existingDataOverwritten = changed,
					detail = "every read of this key failed, yet the key was written; whatever was stored has been replaced",
				})
			end
		end
		for _, bad in invalid do
			table.insert(findings, { kind = "invalid-data", key = bad.store .. ":" .. bad.key, detail = bad.op .. " rejected: " .. bad.problem })
		end
		return { keys = perKey, findings = findings, totalOps = #log - (mark or 0) }
	end

	local config = U.config()
	local opt = config and config.options and config.options.datastore
	if config and opt ~= false then
		active = true
		if type(opt) == "table" then
			M.configure(opt)
		end
	end
	M.service = active and service or Real

	return M
end
