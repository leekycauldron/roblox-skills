--!rld make_kit: WRITES (needs authorization). Create a reusable modular greybox kit that build_layout can clone via element.prefab.
--#include ../studio/common.luau
-- Config: path ("ServerStorage.RLD_Kit"), grid (5), wall_height (12), door_width (10), player_height (5), replace (false)
-- Every piece is a Model whose pivot is at its base centre, so pieces snap on the stud grid.
local path = RLD.cfg("path", "ServerStorage.RLD_Kit")
local grid = RLD.cfg("grid", 5)
local H = RLD.cfg("wall_height", 12)
local door = RLD.cfg("door_width", 10)
local ph = RLD.cfg("player_height", 5)

local parentPath, name = string.match(path, "^(.*)%.([^%.]+)$")
local parent = RLD.resolve(parentPath or "ServerStorage")
if not parent then
	error("parent not found: " .. tostring(parentPath))
end
local existing = parent:FindFirstChild(name)
if existing then
	if existing:GetAttribute("RLD_Generated") == nil then
		error(existing:GetFullName() .. " exists and is not an RLD kit. Refusing to replace it.")
	end
	if not RLD.cfg("replace", false) then
		error(existing:GetFullName() .. " already exists (replace=true to rebuild).")
	end
	existing:Destroy()
end
local kit = Instance.new("Folder")
kit.Name = name
kit:SetAttribute("RLD_Generated", "kit")
local made = {}

local function piece(pname, parts, kind)
	local m = Instance.new("Model")
	m.Name = pname
	local base
	for i, spec in parts do
		local p = Instance.new(spec.wedge and "WedgePart" or "Part")
		p.Size = spec.size
		p.CFrame = spec.cf
		p.Anchored = true
		p.Material = Enum.Material.SmoothPlastic
		p.Color = spec.color or Color3.fromRGB(110, 116, 132)
		p.TopSurface = Enum.SurfaceType.Smooth
		p.BottomSurface = Enum.SurfaceType.Smooth
		p.Name = spec.name or ("Part" .. i)
		p:SetAttribute("RLD_Kind", spec.kind or kind)
		p.Parent = m
		base = base or p
	end
	m.PrimaryPart = base
	m.WorldPivot = CFrame.new(0, 0, 0)
	m:SetAttribute("RLD_Kind", kind)
	m:SetAttribute("RLD_Generated", "kit")
	m.Parent = kit
	table.insert(made, pname)
end

local W2 = grid * 2
piece("Wall", { { size = Vector3.new(W2, H, 1), cf = CFrame.new(0, H / 2, 0) } }, "wall")
piece("WallHalf", { { size = Vector3.new(grid, H, 1), cf = CFrame.new(0, H / 2, 0) } }, "wall")
piece("Doorway", {
	{ size = Vector3.new((W2 * 2 - door) / 2, H, 1), cf = CFrame.new(-(door / 2 + (W2 * 2 - door) / 4), H / 2, 0) },
	{ size = Vector3.new((W2 * 2 - door) / 2, H, 1), cf = CFrame.new((door / 2 + (W2 * 2 - door) / 4), H / 2, 0) },
	{ size = Vector3.new(door, H - (ph + 3), 1), cf = CFrame.new(0, (ph + 3) + (H - (ph + 3)) / 2, 0), name = "Lintel" },
}, "wall")
piece("Floor", { { size = Vector3.new(W2, 1, W2), cf = CFrame.new(0, -0.5, 0), color = Color3.fromRGB(163, 162, 165) } }, "floor")
piece("Platform", { { size = Vector3.new(W2, 1, W2), cf = CFrame.new(0, -0.5, 0), color = Color3.fromRGB(140, 150, 165) } }, "platform")
piece("Ramp", { { wedge = true, size = Vector3.new(door, grid, W2), cf = CFrame.new(0, grid / 2, 0), color = Color3.fromRGB(125, 150, 175) } }, "ramp")
do
	local steps, rise = 5, grid / 5
	local parts = {}
	for i = 1, steps do
		table.insert(parts, { size = Vector3.new(door, rise * i, W2 / steps), cf = CFrame.new(0, rise * i / 2, -W2 / 2 + (i - 0.5) * W2 / steps), color = Color3.fromRGB(125, 150, 175) })
	end
	piece("Stairs", parts, "stairs")
end
piece("CoverLow", { { size = Vector3.new(grid + 1, math.floor(ph * 0.6 + 0.5), 2), cf = CFrame.new(0, math.floor(ph * 0.6 + 0.5) / 2, 0), color = Color3.fromRGB(176, 137, 104) } }, "cover")
piece("CoverHigh", { { size = Vector3.new(grid + 1, ph + 2, 2), cf = CFrame.new(0, (ph + 2) / 2, 0), color = Color3.fromRGB(176, 137, 104) } }, "cover")
piece("Crate", { { size = Vector3.new(4, 4, 4), cf = CFrame.new(0, 2, 0), color = Color3.fromRGB(176, 137, 104) } }, "cover")
piece("Pillar", { { size = Vector3.new(2, H, 2), cf = CFrame.new(0, H / 2, 0) } }, "prop")
piece("Railing", { { size = Vector3.new(W2, 3, 0.5), cf = CFrame.new(0, 1.5, 0), color = Color3.fromRGB(73, 80, 87) } }, "cover")
kit.Parent = parent
return RLD.emit("kit", {
	created = kit:GetFullName(), pieces = made, grid = grid, wall_height = H, door_width = door,
	usage = "Give a layout element \"prefab\": \"<PieceName>\" and build_layout clones the piece at the element pose (pivot = base centre) instead of making a plain part.",
	undo = "Delete " .. kit:GetFullName() .. " or press Ctrl+Z.",
})
