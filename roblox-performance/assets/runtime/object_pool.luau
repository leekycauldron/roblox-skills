--!nonstrict
-- ObjectPool: reuse objects instead of creating and destroying them.
--
--   local pool = ObjectPool.new({
--       create = function() return template:Clone() end,
--       reset = function(obj) obj.CFrame = PARKED end,     -- called on release
--       destroy = function(obj) obj:Destroy() end,
--       max = 256,          -- idle objects kept; extras are destroyed on release
--       prewarm = 32,
--   })
--   local bullet = pool:acquire()  ...  pool:release(bullet)
--
-- For Instances, park released objects by moving them far away (CFrame) or
-- disabling them rather than reparenting: reparenting is the expensive part.
-- Pool gameplay objects on the server and cosmetic ones on each client.

local ObjectPool = {}
ObjectPool.__index = ObjectPool

function ObjectPool.new(options)
	assert(type(options.create) == "function", "ObjectPool needs a create function")
	local self = setmetatable({
		_create = options.create,
		_reset = options.reset,
		_destroy = options.destroy,
		_max = options.max or 128,
		_idle = {},
		_inUse = {},
		_inUseCount = 0,
		created = 0,
		reused = 0,
		destroyed = 0,
		peakInUse = 0,
	}, ObjectPool)
	for _ = 1, options.prewarm or 0 do
		self.created += 1
		table.insert(self._idle, self._create())
	end
	return self
end

function ObjectPool:acquire(): any
	local obj = table.remove(self._idle)
	if obj then
		self.reused += 1
	else
		obj = self._create()
		self.created += 1
	end
	self._inUse[obj] = true
	self._inUseCount += 1
	if self._inUseCount > self.peakInUse then
		self.peakInUse = self._inUseCount
	end
	return obj
end

-- Returns false if `obj` is not currently checked out (double release).
function ObjectPool:release(obj: any): boolean
	if not self._inUse[obj] then
		return false
	end
	self._inUse[obj] = nil
	self._inUseCount -= 1
	if #self._idle >= self._max then
		self.destroyed += 1
		if self._destroy then
			self._destroy(obj)
		end
		return true
	end
	if self._reset then
		self._reset(obj)
	end
	table.insert(self._idle, obj)
	return true
end

function ObjectPool:stats()
	return {
		idle = #self._idle,
		inUse = self._inUseCount,
		peakInUse = self.peakInUse,
		created = self.created,
		reused = self.reused,
		destroyed = self.destroyed,
		reuseRatio = if self.created + self.reused > 0 then self.reused / (self.created + self.reused) else 0,
	}
end

function ObjectPool:destroy()
	if self._destroy then
		for _, obj in self._idle do
			self._destroy(obj)
		end
		for obj in self._inUse do
			self._destroy(obj)
		end
	end
	table.clear(self._idle)
	table.clear(self._inUse)
	self._inUseCount = 0
end

return ObjectPool
