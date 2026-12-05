--!rld perf_census: READ-ONLY. Static complexity census of a map (counts, not frame rate) for `rld.py perf`.
--#include ../studio/common.luau
-- Config: root ("Workspace"), window (64 studs), top (15)
local root = RLD.resolve(RLD.cfg("root", "Workspace"))
if not root then
	error("root not found")
end
local window = RLD.cfg("window", 64)
local Lighting = game:GetService("Lighting")

local tot = {
	instances = 0, baseparts = 0, meshparts = 0, unions = 0, triangles_est = 0, lights = 0, shadow_lights = 0, particle_emitters = 0,
	beams_trails = 0, semi_transparent = 0, unanchored = 0, precise_collision = 0, textures_large = 0, decals_textures = 0,
	surface_appearances = 0, scripts = 0, cast_shadow_parts = 0, decor = 0, gameplay = 0, humanoids = 0, constraints = 0, sounds = 0,
}
local combos, comboCount = {}, 0
local materials = {}
local cells = {}
local models = {}
local meshIds = {}
local PRIM_TRIS = { Block = 12, Wedge = 8, CornerWedge = 8, Cylinder = 96, Ball = 320 }
local unknownMeshTris = 0

local function cellOf(pos)
	local kx, kz = math.floor(pos.X / window), math.floor(pos.Z / window)
	local key = kx .. ":" .. kz
	local c = cells[key]
	if not c then
		c = { x = (kx + 0.5) * window, z = (kz + 0.5) * window, parts = 0, triangles = 0, small_props = 0, lights = 0, particles = 0 }
		cells[key] = c
	end
	return c
end

local function topModel(inst)
	local n, last = inst, nil
	while n and n ~= root do
		if n:IsA("Model") then
			last = n
		end
		n = n.Parent
	end
	return last
end

for i, d in root:GetDescendants() do
	if i % 5000 == 0 then
		task.wait()
	end
	tot.instances += 1
	if d:IsA("BasePart") and not d:IsA("Terrain") then
		tot.baseparts += 1
		local tris = 12
		local meshKey
		if d:IsA("MeshPart") then
			tot.meshparts += 1
			meshKey = d.MeshId
			-- triangle counts are not readable from scripts: estimate, and say so
			tris = d:GetAttribute("Triangles") or 1500
			if not d:GetAttribute("Triangles") then
				unknownMeshTris += 1
			end
			meshIds[meshKey] = (meshIds[meshKey] or 0) + 1
			if d.CollisionFidelity == Enum.CollisionFidelity.PreciseConvexDecomposition then
				tot.precise_collision += 1
			end
		elseif d:IsA("UnionOperation") then
			tot.unions += 1
			meshKey = "union:" .. d:GetDebugId()
			local okT, t = pcall(function()
				return d.TriangleCount
			end)
			tris = okT and t or 600
			if d.CollisionFidelity == Enum.CollisionFidelity.PreciseConvexDecomposition then
				tot.precise_collision += 1
			end
		elseif d:IsA("Part") then
			tris = PRIM_TRIS[d.Shape.Name] or 12
			meshKey = d.Shape.Name
		else
			meshKey = d.ClassName
		end
		tot.triangles_est += tris
		local ck = meshKey .. "|" .. d.Material.Name .. "|" .. (d:FindFirstChildOfClass("SurfaceAppearance") and "SA" or "")
		if not combos[ck] then
			combos[ck] = true
			comboCount += 1
		end
		materials[d.Material.Name] = (materials[d.Material.Name] or 0) + 1
		if d.Transparency > 0 and d.Transparency < 1 then
			tot.semi_transparent += 1
		end
		if not d.Anchored then
			tot.unanchored += 1
		end
		if d.CastShadow and d.Transparency < 1 then
			tot.cast_shadow_parts += 1
		end
		local decor = d:HasTag("MapDecor") or not d.CanCollide
		if decor then
			tot.decor += 1
		else
			tot.gameplay += 1
		end
		local c = cellOf(d.Position)
		c.parts += 1
		c.triangles += tris
		if decor and math.max(d.Size.X, d.Size.Y, d.Size.Z) <= 6 then
			c.small_props += 1
		end
		local m = topModel(d)
		if m then
			local r = models[m]
			if not r then
				r = { parts = 0, triangles = 0 }
				models[m] = r
			end
			r.parts += 1
			r.triangles += tris
		end
	elseif d:IsA("Light") then
		tot.lights += 1
		if d.Shadows and d.Enabled then
			tot.shadow_lights += 1
		end
		local p = d.Parent
		if p and (p:IsA("BasePart") or p:IsA("Attachment")) then
			cellOf(p:IsA("Attachment") and p.WorldPosition or p.Position).lights += 1
		end
	elseif d:IsA("ParticleEmitter") then
		tot.particle_emitters += 1
		local p = d.Parent
		if p and (p:IsA("BasePart") or p:IsA("Attachment")) then
			cellOf(p:IsA("Attachment") and p.WorldPosition or p.Position).particles += 1
		end
	elseif d:IsA("Beam") or d:IsA("Trail") then
		tot.beams_trails += 1
	elseif d:IsA("Decal") then
		tot.decals_textures += 1
	elseif d:IsA("SurfaceAppearance") then
		tot.surface_appearances += 1
	elseif d:IsA("LuaSourceContainer") then
		tot.scripts += 1
	elseif d:IsA("Humanoid") then
		tot.humanoids += 1
	elseif d:IsA("Constraint") then
		tot.constraints += 1
	elseif d:IsA("Sound") then
		tot.sounds += 1
	end
end
tot.unique_mesh_material = comboCount
tot.textures_large = nil -- texture resolution is not readable from scripts: check large SurfaceAppearance sources by hand

local cellList = {}
for _, c in cells do
	table.insert(cellList, c)
end
local top = {}
for m, r in models do
	table.insert(top, { path = m:GetFullName(), parts = r.parts, triangles_est = r.triangles })
end
table.sort(top, function(a, b)
	return a.triangles_est > b.triangles_est
end)
while #top > RLD.cfg("top", 15) do
	table.remove(top)
end
local reused, uniqueMeshes = 0, 0
for _, n in meshIds do
	uniqueMeshes += 1
	if n > 1 then
		reused += 1
	end
end

local function lp(name)
	local ok, v = pcall(function()
		return Lighting[name]
	end)
	if ok and typeof(v) == "EnumItem" then
		return v.Name
	end
	return ok and v or nil
end
local notes = {
	"Counts are static. No frame time, memory or device figure is implied.",
	"textures_large is not measured: texture resolution cannot be read from scripts.",
}
if unknownMeshTris > 0 then
	table.insert(notes, string.format("%d MeshParts have no readable triangle count: 1,500 each was ASSUMED. Set a numeric 'Triangles' attribute on heavy meshes for a real total.", unknownMeshTris))
end

return RLD.emit("census", {
	schema = "rld.census/1", source = "Studio perf_census.luau on " .. root:GetFullName(), window = window, totals = tot,
	cells = cellList, top_models = top, materials = materials,
	meshes = { unique = uniqueMeshes, reused = reused, meshparts_without_triangle_attribute = unknownMeshTris },
	streaming = { enabled = workspace.StreamingEnabled, min_radius = workspace.StreamingMinRadius, target_radius = workspace.StreamingTargetRadius },
	lighting = { style = lp("LightingStyle"), technology = lp("Technology"), global_shadows = lp("GlobalShadows"), brightness = lp("Brightness") },
	notes = notes,
})
