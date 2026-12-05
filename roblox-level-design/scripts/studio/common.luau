-- Shared helpers for every roblox-level-design Luau tool. Inlined by `rld.py luau` (--#include).
-- Tools are READ-ONLY unless their header says otherwise. Nothing here writes to the DataModel.
local HttpService = game:GetService("HttpService")
local CollectionService = game:GetService("CollectionService")
local Players = game:GetService("Players")

local RLD = {}
RLD.DEBUG_FOLDER = "__RLD_Debug"
RLD.DEBUG_TAG = "RLD_Debug"

function RLD.cfg(key, default)
	local v = __CFG[key]
	if v == nil then
		return default
	end
	return v
end

function RLD.round(n, places)
	local m = 10 ^ (places or 2)
	return math.round(n * m) / m
end

-- "Workspace.Map.Arena" -> Instance (or nil)
function RLD.resolve(path)
	if typeof(path) == "Instance" then
		return path
	end
	local node = game
	for part in string.gmatch(path or "Workspace", "[^%.]+") do
		if part ~= "game" then
			local nxt = node:FindFirstChild(part)
			if not nxt and node == game then
				local ok, svc = pcall(function()
					return game:GetService(part)
				end)
				nxt = ok and svc or nil
			end
			if not nxt then
				return nil
			end
			node = nxt
		end
	end
	return node
end

-- Instances that analysis must never hit: debug geometry, characters, and anything tagged RLD_Ignore.
function RLD.ignoreList()
	local list = {}
	local dbg = workspace:FindFirstChild(RLD.DEBUG_FOLDER)
	if dbg then
		table.insert(list, dbg)
	end
	for _, inst in CollectionService:GetTagged(RLD.DEBUG_TAG) do
		table.insert(list, inst)
	end
	for _, inst in CollectionService:GetTagged("RLD_Ignore") do
		table.insert(list, inst)
	end
	for _, plr in Players:GetPlayers() do
		if plr.Character then
			table.insert(list, plr.Character)
		end
	end
	return list
end

-- mode: "move" (what a body collides with) or "sight" (what blocks a line of sight)
function RLD.rayParams(mode, extraIgnore)
	local p = RaycastParams.new()
	local ignore = RLD.ignoreList()
	for _, inst in extraIgnore or {} do
		table.insert(ignore, inst)
	end
	p.FilterType = Enum.RaycastFilterType.Exclude
	p.FilterDescendantsInstances = ignore
	p.IgnoreWater = true
	p.RespectCanCollide = mode == "move"
	local group = RLD.cfg("collision_group", nil)
	if group then
		p.CollisionGroup = group
	end
	return p
end

-- Sight rays must pass through glass and non-opaque parts: step past them (bounded).
function RLD.sightCast(origin, dir, params, maxTransparency)
	local remaining = dir.Magnitude
	local unit = dir.Unit
	local o = origin
	maxTransparency = maxTransparency or 0.5
	for _ = 1, 6 do
		local hit = workspace:Raycast(o, unit * remaining, params)
		if not hit then
			return nil
		end
		local inst = hit.Instance
		local seeThrough = inst:IsA("BasePart") and (inst.Transparency >= maxTransparency or inst:GetAttribute("SeeThrough") == true)
		if not seeThrough then
			return hit, (hit.Position - origin).Magnitude
		end
		local step = (hit.Position - o).Magnitude + 0.05
		remaining -= step
		if remaining <= 0 then
			return nil
		end
		o = o + unit * step
	end
	return nil
end

function RLD.clear(a, b, params)
	local d = b - a
	if d.Magnitude < 1e-3 then
		return true
	end
	return RLD.sightCast(a, d, params) == nil
end

-- Bounds of the parts under a root: min, max Vector3.
function RLD.bounds(root)
	local cfgB = RLD.cfg("bounds", nil) -- {x0, z0, x1, z1} optional
	local minV, maxV
	for _, d in root:GetDescendants() do
		if d:IsA("BasePart") and not d:IsA("Terrain") then
			local cf, size = d.CFrame, d.Size
			local ex = math.abs(cf.RightVector.X) * size.X + math.abs(cf.UpVector.X) * size.Y + math.abs(cf.LookVector.X) * size.Z
			local ey = math.abs(cf.RightVector.Y) * size.X + math.abs(cf.UpVector.Y) * size.Y + math.abs(cf.LookVector.Y) * size.Z
			local ez = math.abs(cf.RightVector.Z) * size.X + math.abs(cf.UpVector.Z) * size.Y + math.abs(cf.LookVector.Z) * size.Z
			local half = Vector3.new(ex, ey, ez) / 2
			local lo, hi = cf.Position - half, cf.Position + half
			minV = minV and Vector3.new(math.min(minV.X, lo.X), math.min(minV.Y, lo.Y), math.min(minV.Z, lo.Z)) or lo
			maxV = maxV and Vector3.new(math.max(maxV.X, hi.X), math.max(maxV.Y, hi.Y), math.max(maxV.Z, hi.Z)) or hi
		end
	end
	if not minV then
		return nil
	end
	if cfgB then
		minV = Vector3.new(cfgB[1], minV.Y, cfgB[2])
		maxV = Vector3.new(cfgB[3], maxV.Y, cfgB[4])
	end
	return minV, maxV
end

-- Standable surface samples on a grid, several per column (stacked floors stay separate).
-- Returns array of {pos = Vector3, normal = Vector3, inst = Instance}.
function RLD.sampleWalkable(minV, maxV, cell, agentHeight, maxSlopeDeg, maxSamples)
	local params = RLD.rayParams("move")
	local out = {}
	local cosMax = math.cos(math.rad(math.min(maxSlopeDeg or 89, 89)))
	local top = maxV.Y + 4
	local depth = (maxV.Y - minV.Y) + 12
	local count = 0
	local x = math.floor(minV.X / cell) * cell + cell / 2 + 0.003
	while x <= maxV.X do
		local z = math.floor(minV.Z / cell) * cell + cell / 2 + 0.003
		while z <= maxV.Z do
			local y = top
			for _ = 1, 8 do
				local hit = workspace:Raycast(Vector3.new(x, y, z), Vector3.new(0, -(y - (top - depth)), 0), params)
				if not hit then
					break
				end
				if hit.Normal.Y >= cosMax then
					local p = hit.Position
					local head = workspace:Raycast(p + Vector3.new(0, 0.05, 0), Vector3.new(0, agentHeight, 0), params)
					if not head then
						table.insert(out, { pos = p, normal = hit.Normal, inst = hit.Instance })
					end
				end
				y = hit.Position.Y - 0.6
				if y <= top - depth then
					break
				end
			end
			z += cell
			count += 1
			if count % 2000 == 0 then
				task.wait()
			end
		end
		x += cell
	end
	if maxSamples and #out > maxSamples then
		local thin = {}
		local step = #out / maxSamples
		for i = 1, maxSamples do
			table.insert(thin, out[math.floor((i - 1) * step) + 1])
		end
		out = thin
	end
	return out
end

-- Keep only samples a player can reach on foot from a spawn (drops wall tops, roofs, prop tops).
-- Flood fill over the sample grid: a step may climb up to maxRise (jump height), drop any height up to 60 studs,
-- and must not cross a wall. Returns the filtered array and how many were dropped. Without seeds, returns all.
function RLD.reachable(samples, seeds, cell, maxRise)
	if #seeds == 0 or #samples == 0 then
		return samples, 0
	end
	local params = RLD.rayParams("move")
	local grid = {}
	local function key(x, z)
		return math.floor(x / cell) .. ":" .. math.floor(z / cell)
	end
	for i, s in samples do
		local k = key(s.pos.X, s.pos.Z)
		local list = grid[k]
		if not list then
			list = {}
			grid[k] = list
		end
		table.insert(list, i)
	end
	local seen = table.create(#samples, false)
	local queue = {}
	for _, seed in seeds do
		local best, bd = nil, math.huge
		for i, s in samples do
			local d = (Vector3.new(s.pos.X, 0, s.pos.Z) - Vector3.new(seed.X, 0, seed.Z)).Magnitude + math.abs(s.pos.Y - seed.Y) * 2
			if d < bd and s.pos.Y <= seed.Y + 2 then
				best, bd = i, d
			end
		end
		if best and bd < cell * 4 and not seen[best] then
			seen[best] = true
			table.insert(queue, best)
		end
	end
	if #queue == 0 then
		return samples, 0
	end
	local head = 1
	local hip = Vector3.new(0, 2, 0)
	while head <= #queue do
		local i = queue[head]
		head += 1
		local a = samples[i].pos
		for dx = -1, 1 do
			for dz = -1, 1 do
				if dx ~= 0 or dz ~= 0 then
					local list = grid[key(a.X + dx * cell, a.Z + dz * cell)]
					if list then
						for _, j in list do
							if not seen[j] then
								local b = samples[j].pos
								local rise = b.Y - a.Y
								if rise <= maxRise and rise >= -60 then
									local top = math.max(a.Y, b.Y)
									local p0 = Vector3.new(a.X, top, a.Z) + hip
									local p1 = Vector3.new(b.X, top, b.Z) + hip
									if not workspace:Raycast(p0, p1 - p0, params) then
										seen[j] = true
										table.insert(queue, j)
									end
								end
							end
						end
					end
				end
			end
		end
		if head % 400 == 0 then
			task.wait()
		end
	end
	local out = {}
	for i, s in samples do
		if seen[i] then
			table.insert(out, s)
		end
	end
	return out, #samples - #out
end

function RLD.spawnSeeds(markers)
	local seeds = {}
	for _, m in markers do
		if m.kind == "spawn" then
			table.insert(seeds, Vector3.new(m.pos[1], m.pos[2], m.pos[3]))
		end
	end
	return seeds
end

function RLD.v3(v, places)
	return { RLD.round(v.X, places or 1), RLD.round(v.Y, places or 1), RLD.round(v.Z, places or 1) }
end

-- Markers: SpawnLocations plus tagged instances. tagMap: tag -> marker kind.
RLD.MARKER_TAGS = {
	MapSpawn = "spawn", MapObjective = "objective", MapCheckpoint = "checkpoint", MapPickup = "pickup",
	MapLandmark = "landmark", MapShop = "shop", MapPOI = "poi", MapJump = "jump", MapTeleporter = "teleporter",
}

function RLD.positionOf(inst)
	if inst:IsA("BasePart") then
		return inst.Position
	elseif inst:IsA("Model") then
		return inst:GetPivot().Position
	elseif inst:IsA("Attachment") then
		return inst.WorldPosition
	end
	return nil
end

function RLD.markers(root)
	local out, seen = {}, {}
	local tagMap = {}
	for tag, kind in RLD.MARKER_TAGS do
		tagMap[tag] = kind
	end
	for tag, kind in RLD.cfg("marker_tags", {}) do
		tagMap[tag] = kind
	end
	local function add(inst, kind)
		if seen[inst] or not inst:IsDescendantOf(root) then
			return
		end
		local pos = RLD.positionOf(inst)
		if not pos then
			return
		end
		seen[inst] = true
		local m = { id = inst.Name .. "_" .. tostring(#out + 1), kind = kind, pos = RLD.v3(pos), path = inst:GetFullName() }
		if inst:IsA("SpawnLocation") then
			m.team = (not inst.Neutral) and inst.TeamColor.Name or nil
			m.enabled = inst.Enabled
		end
		local team = inst:GetAttribute("Team")
		if team ~= nil then
			m.team = tostring(team)
		end
		for _, key in { "Index", "Width", "Key", "Link", "Time", "RampAngle", "LandingLength" } do
			local v = inst:GetAttribute(key)
			if v ~= nil then
				m[string.lower(key)] = v
			end
		end
		if inst:IsA("BasePart") then
			local _, yaw = inst.CFrame:ToOrientation()
			m.yaw = RLD.round(math.deg(yaw), 1)
			if kind == "checkpoint" and m.width == nil then
				m.width = RLD.round(math.max(inst.Size.X, inst.Size.Z), 1)
			end
		end
		table.insert(out, m)
	end
	for _, d in root:GetDescendants() do
		if d:IsA("SpawnLocation") then
			add(d, "spawn")
		end
	end
	for tag, kind in tagMap do
		for _, inst in CollectionService:GetTagged(tag) do
			add(inst, kind)
		end
	end
	return out
end

-- Result delivery ---------------------------------------------------------------------------------
-- Small results are returned whole. Large ones are returned as pages:
--   {"rld":"chunk","tool":...,"page":k,"pages":n,"data":"<slice of the JSON text>"}
-- Re-run the same tool with page = k to get the other pages (cached in `shared` when it persists),
-- save each returned text to a file and merge with `rld.py ingest`.
function RLD.emit(tool, result)
	result.schema = result.schema or ("rld." .. tool .. "/1")
	result.tool = tool
	result.place = { id = game.PlaceId, name = game.Name }
	local json = HttpService:JSONEncode(result)
	local postUrl = RLD.cfg("post_url", nil)
	if postUrl then
		local ok, res = pcall(function()
			return HttpService:RequestAsync({ Url = postUrl, Method = "POST", Headers = { ["Content-Type"] = "application/json" }, Body = json })
		end)
		if ok and res.Success then
			return HttpService:JSONEncode({ rld = "posted", tool = tool, bytes = #json, response = res.Body })
		end
		warn("[RLD] bridge post failed, returning inline: " .. tostring(ok and res.StatusCode or res))
	end
	local maxChars = RLD.cfg("max_return", 40000)
	if #json <= maxChars then
		return json
	end
	local pages = math.ceil(#json / maxChars)
	local page = math.clamp(RLD.cfg("page", 1), 1, pages)
	return HttpService:JSONEncode({
		rld = "chunk", tool = tool, page = page, pages = pages, total_chars = #json,
		data = string.sub(json, (page - 1) * maxChars + 1, page * maxChars),
	})
end

-- Cache a computed result between calls so paging does not recompute (no-op if `shared` is not persistent).
function RLD.cached(tool, compute)
	local key = "__RLD_" .. tool
	local stamp = table.concat({ tostring(__CFG.root), tostring(__CFG.cell), tostring(__CFG.stamp) }, "|")
	local slot = shared[key]
	if slot and slot.stamp == stamp and RLD.cfg("page", 1) > 1 then
		return slot.result
	end
	local result = compute()
	shared[key] = { stamp = stamp, result = result }
	return result
end
