--!nonstrict
-- SpatialHash: uniform grid for "what is near this point" queries over things
-- you track yourself (NPCs, players, projectiles), replacing all-pairs
-- distance loops. Positions are hashed on the XZ plane by default.
--
--   local grid = SpatialHash.new(32)             -- cell size ~ typical query radius
--   grid:set(npcId, position)                    -- insert or move
--   grid:remove(npcId)
--   for _, id in grid:queryRadius(center, 40) do ... end
--
-- For hits against world geometry use workspace spatial queries instead; this
-- is for gameplay entities whose positions the script already knows. Hit
-- validation must still happen on the server.

local SpatialHash = {}
SpatialHash.__index = SpatialHash

function SpatialHash.new(cellSize: number, use3D: boolean?)
	assert(cellSize and cellSize > 0, "cellSize must be positive")
	return setmetatable({
		cellSize = cellSize,
		use3D = use3D == true,
		_cells = {}, -- key -> { [id] = true }
		_where = {}, -- id -> key
		_pos = {}, -- id -> Vector3
		count = 0,
	}, SpatialHash)
end

function SpatialHash:_key(cx: number, cy: number, cz: number): Vector3
	-- Vector3 values are interned by value, so they work as table keys.
	return Vector3.new(cx, cy, cz)
end

function SpatialHash:_cellOf(pos: Vector3): Vector3
	local s = self.cellSize
	return self:_key(math.floor(pos.X / s), if self.use3D then math.floor(pos.Y / s) else 0, math.floor(pos.Z / s))
end

function SpatialHash:set(id: any, pos: Vector3)
	local key = self:_cellOf(pos)
	local old = self._where[id]
	self._pos[id] = pos
	if old == key then
		return
	end
	if old then
		local cell = self._cells[old]
		cell[id] = nil
		if next(cell) == nil then
			self._cells[old] = nil
		end
	else
		self.count += 1
	end
	local cell = self._cells[key]
	if not cell then
		cell = {}
		self._cells[key] = cell
	end
	cell[id] = true
	self._where[id] = key
end

function SpatialHash:remove(id: any)
	local key = self._where[id]
	if not key then
		return
	end
	local cell = self._cells[key]
	cell[id] = nil
	if next(cell) == nil then
		self._cells[key] = nil
	end
	self._where[id] = nil
	self._pos[id] = nil
	self.count -= 1
end

function SpatialHash:position(id: any): Vector3?
	return self._pos[id]
end

-- Returns ids within `radius` of `center` (exact distance check), optionally
-- appending to `into` to avoid allocating a new table per query.
function SpatialHash:queryRadius(center: Vector3, radius: number, into: { any }?): { any }
	local out = into or {}
	local s = self.cellSize
	local minX, maxX = math.floor((center.X - radius) / s), math.floor((center.X + radius) / s)
	local minZ, maxZ = math.floor((center.Z - radius) / s), math.floor((center.Z + radius) / s)
	local minY, maxY = 0, 0
	if self.use3D then
		minY, maxY = math.floor((center.Y - radius) / s), math.floor((center.Y + radius) / s)
	end
	local r2 = radius * radius
	local positions = self._pos
	local use3D = self.use3D
	for cx = minX, maxX do
		for cy = minY, maxY do
			for cz = minZ, maxZ do
				local cell = self._cells[Vector3.new(cx, cy, cz)]
				if cell then
					for id in cell do
						local d = positions[id] - center
						local dist2 = if use3D then d.X * d.X + d.Y * d.Y + d.Z * d.Z else d.X * d.X + d.Z * d.Z
						if dist2 <= r2 then
							table.insert(out, id)
						end
					end
				end
			end
		end
	end
	return out
end

function SpatialHash:nearest(center: Vector3, maxRadius: number, exclude: any?): (any, number)
	local best, bestD2 = nil, math.huge
	for _, id in self:queryRadius(center, maxRadius) do
		if id ~= exclude then
			local d = self._pos[id] - center
			local d2 = if self.use3D then d.X * d.X + d.Y * d.Y + d.Z * d.Z else d.X * d.X + d.Z * d.Z
			if d2 < bestD2 then
				best, bestD2 = id, d2
			end
		end
	end
	return best, if best then math.sqrt(bestD2) else math.huge
end

function SpatialHash:clear()
	table.clear(self._cells)
	table.clear(self._where)
	table.clear(self._pos)
	self.count = 0
end

return SpatialHash
