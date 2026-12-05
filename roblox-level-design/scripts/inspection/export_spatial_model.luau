--!rld export: READ-ONLY. Export map geometry + markers as a layout / spatial model for offline analysis.
--#include ../studio/common.luau
-- Config: root ("Workspace.Map"), bounds {x0,z0,x1,z1}, min_size (0.5), max_parts (6000), include_decor (true),
--         terrain_cell (8; 0 disables terrain sampling), kind_tags {Tag = "kind"}, page, max_return
local KIND_TAGS = {
	MapFloor = "floor", MapWall = "wall", MapCover = "cover", MapRamp = "ramp", MapStairs = "stairs", MapPlatform = "platform",
	MapBoundary = "boundary", MapKill = "killzone", MapTrack = "road", MapRoad = "road", MapBuilding = "building", MapProp = "prop",
	MapTrigger = "trigger", MapWater = "water",
}
for tag, kind in RLD.cfg("kind_tags", {}) do
	KIND_TAGS[tag] = kind
end

local function shapeOf(p)
	if p:IsA("WedgePart") then
		return "wedge"
	elseif p:IsA("CornerWedgePart") or p:IsA("MeshPart") or p:IsA("UnionOperation") or p:IsA("TrussPart") then
		return "mesh"
	elseif p:IsA("Part") then
		local s = p.Shape
		if s == Enum.PartType.Block then
			return "box"
		elseif s == Enum.PartType.Ball then
			return "ball"
		elseif s == Enum.PartType.Cylinder then
			return "cylinder"
		elseif s == Enum.PartType.Wedge then
			return "wedge"
		end
		return "mesh"
	end
	return "box"
end

local function inDecor(p, root)
	local n = p.Parent
	while n and n ~= root do
		local nm = string.lower(n.Name)
		if nm == "decor" or nm == "decoration" or nm == "decorations" or nm == "props" or nm == "foliage" then
			return true
		end
		n = n.Parent
	end
	return false
end

local function kindOf(p, shape, decor)
	local attr = p:GetAttribute("RLD_Kind")
	if attr then
		return attr
	end
	for _, tag in p:GetTags() do
		if KIND_TAGS[tag] then
			return KIND_TAGS[tag]
		end
	end
	local nm = string.lower(p.Name)
	if string.find(nm, "kill") or string.find(nm, "lava") or string.find(nm, "void") then
		return "killzone"
	end
	local s = p.Size
	local up = math.abs(p.CFrame.UpVector.Y)
	local hx = math.max(s.X, s.Z)
	if not p.CanCollide then
		return (p.Transparency >= 0.95) and "trigger" or (decor and "prop" or "wall")
	end
	if p.Transparency >= 0.95 then
		return "boundary"
	end
	if shape == "wedge" then
		return "ramp"
	end
	if up > 0.9 and s.Y <= 2.5 and math.min(s.X, s.Z) >= 6 then
		return p.Position.Y > 4 and "platform" or "floor"
	end
	if decor then
		return "prop"
	end
	if s.Y >= 8 and math.min(s.X, s.Z) <= 3 then
		return "wall"
	end
	if hx <= 10 and s.Y <= 7 then
		return "cover"
	end
	if s.Y >= 8 and math.min(s.X, s.Z) > 3 then
		return "building"
	end
	return "wall"
end

local markerKinds = {}
for _, kind in RLD.MARKER_TAGS do
	markerKinds[kind] = true
end

local function compute()
	local root = RLD.resolve(RLD.cfg("root", "Workspace"))
	if not root then
		error("root not found: " .. tostring(RLD.cfg("root", "Workspace")))
	end
	local minSize = RLD.cfg("min_size", 0.5)
	local maxParts = RLD.cfg("max_parts", 6000)
	local includeDecor = RLD.cfg("include_decor", true)
	local b = RLD.cfg("bounds", nil)
	local ignore = {}
	for _, inst in RLD.ignoreList() do
		ignore[inst] = true
	end
	local elements, skipped, total = {}, 0, 0
	local warnings = {}
	for i, p in root:GetDescendants() do
		if i % 4000 == 0 then
			task.wait()
		end
		if p:IsA("BasePart") and not p:IsA("Terrain") then
			total += 1
			local skip = false
			local n = p
			while n and n ~= root do
				if ignore[n] or n:IsA("Tool") or n:IsA("Accessory") or (n:IsA("Model") and n:FindFirstChildOfClass("Humanoid")) then
					skip = true
					break
				end
				n = n.Parent
			end
			-- markers are exported as markers, not as geometry
			if p:IsA("SpawnLocation") or markerKinds[p:GetAttribute("RLD_Kind") or ""] then
				skip = true
			else
				for _, tag in p:GetTags() do
					if RLD.MARKER_TAGS[tag] then
						skip = true
						break
					end
				end
			end
			local s, pos = p.Size, p.Position
			if math.max(s.X, s.Y, s.Z) < minSize then
				skip = true
			end
			if b and (pos.X < b[1] or pos.X > b[3] or pos.Z < b[2] or pos.Z > b[4]) then
				skip = true
			end
			local decor = p:HasTag("MapDecor") or inDecor(p, root)
			if decor and not includeDecor then
				skip = true
			end
			if skip then
				skipped += 1
			elseif #elements < maxParts then
				local shape = shapeOf(p)
				local kind = kindOf(p, shape, decor)
				local cf = p.CFrame
				local _, _, _, r00, r01, r02, r10, r11, r12, r20, r21, r22 = cf:GetComponents()
				local e = {
					id = p.Name .. "#" .. tostring(#elements + 1), kind = kind, shape = shape,
					pos = RLD.v3(pos, 2), size = RLD.v3(s, 2),
				}
				local axisAligned = math.abs(r00) > 0.9999 and math.abs(r11) > 0.9999 and math.abs(r22) > 0.9999 and r00 > 0 and r11 > 0 and r22 > 0
				if not axisAligned then
					e.cf = { RLD.round(r00, 4), RLD.round(r01, 4), RLD.round(r02, 4), RLD.round(r10, 4), RLD.round(r11, 4), RLD.round(r12, 4),
						RLD.round(r20, 4), RLD.round(r21, 4), RLD.round(r22, 4) }
				end
				if decor then
					e.layer = "decor"
				end
				local nonBlocking = kind == "trigger" or kind == "killzone" or kind == "water"
				if p.CanCollide == nonBlocking then
					e.collide = p.CanCollide
				end
				if not p.CanQuery then
					e.query = false
				end
				if p.Transparency > 0 then
					e.transparency = RLD.round(p.Transparency, 2)
				end
				e.material = p.Material.Name
				local attrs = {}
				if not p.Anchored then
					attrs.anchored = false
				end
				if p.CollisionGroup ~= "Default" then
					attrs.collision_group = p.CollisionGroup
				end
				if p:IsA("MeshPart") or p:IsA("UnionOperation") then
					attrs.collision_fidelity = p.CollisionFidelity.Name
					if p:IsA("MeshPart") then
						attrs.mesh = p.MeshId
					end
				end
				if p:GetAttribute("SeeThrough") then
					attrs.SeeThrough = true
				end
				if next(attrs) then
					e.attrs = attrs
				end
				local tags = p:GetTags()
				if #tags > 0 then
					e.tags = tags
				end
				table.insert(elements, e)
			end
		end
	end
	if total - skipped > maxParts then
		table.insert(warnings, string.format("part cap reached: exported %d of %d eligible parts. Raise max_parts, narrow root/bounds, or set include_decor=false.", maxParts, total - skipped))
	end
	-- terrain: coarse height columns so offline analysis has ground to stand on
	local tcell = RLD.cfg("terrain_cell", 8)
	local terrainCols = 0
	if tcell > 0 and workspace.Terrain then
		local minV, maxV = RLD.bounds(root)
		if minV then
			local tp = RaycastParams.new()
			tp.FilterType = Enum.RaycastFilterType.Include
			tp.FilterDescendantsInstances = { workspace.Terrain }
			tp.IgnoreWater = true
			local x = minV.X
			while x <= maxV.X and terrainCols < 4000 do
				local z = minV.Z
				while z <= maxV.Z do
					local hit = workspace:Raycast(Vector3.new(x + tcell / 2, maxV.Y + 200, z + tcell / 2), Vector3.new(0, -(maxV.Y - minV.Y + 600), 0), tp)
					if hit then
						local h = hit.Position.Y
						local bottom = math.min(minV.Y, h) - 8
						table.insert(elements, {
							id = "terrain#" .. tostring(terrainCols), kind = "terrain", shape = "box",
							pos = { RLD.round(x + tcell / 2, 1), RLD.round((h + bottom) / 2, 2), RLD.round(z + tcell / 2, 1) },
							size = { tcell, RLD.round(h - bottom, 2), tcell }, material = hit.Material.Name,
						})
						terrainCols += 1
					end
					z += tcell
				end
				x += tcell
				task.wait()
			end
			if terrainCols > 0 then
				table.insert(warnings, string.format("terrain approximated by %d flat-topped %d-stud columns: slopes become steps (set the profile step_height >= terrain_cell rise, or audit terrain in Studio with the sightline tool).", terrainCols, tcell))
			end
		end
	end
	local minV, maxV = RLD.bounds(root)
	return {
		name = root.Name, units = "studs", elements = elements, markers = RLD.markers(root),
		meta = {
			geometry_source = "offline-obb-raycast", exported_from = root:GetFullName(), total_parts = total, skipped = skipped,
			exported = #elements, terrain_columns = terrainCols,
			bounds = minV and { RLD.v3(minV), RLD.v3(maxV) } or nil,
			streaming = { enabled = workspace.StreamingEnabled, min_radius = workspace.StreamingMinRadius, target_radius = workspace.StreamingTargetRadius },
			gravity = workspace.Gravity,
		},
		warnings = warnings,
	}
end

return RLD.emit("export", RLD.cached("export", compute))
