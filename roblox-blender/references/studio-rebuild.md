# Upload and rebuild in Studio

## Import or upload

Import bundles directly in Roblox Studio for local rebuild checks. For an Open Cloud upload, use the
Studio MCP and its external asset tooling.

- Follow the current `rbx-import-asset` instructions when available. Use `rbx-permissions` when the Studio
  MCP asks for permissions.
- Export bundles into an approved directory the Studio MCP can read.
- Use `groupId` if a group owns the place and `userId` if an individual owns it.
- Upload each bundle once and record the returned asset IDs in the project documentation.
- Uploading creates permanent assets on the account. Proceed when the user has authorized uploads for
  the project.

Insert each imported model into a holding folder that never ships to clients, e.g.
`ServerStorage.<PREFIX>_Import.<bundle>`. It holds the raw import (grey MeshParts named `<Asset>_<Slot>` plus
`<PREFIX>_Origin`), the `Data` module and the `Builder` module. Game code never reads the raw import; it reads
the rebuilt models.

## What arrives

- Each mesh object is one MeshPart, default grey, in one Model.
- Everything is turned 180 degrees about Y: Blender `(x, y, z)` is at Roblox `(-x, z, y)` relative to the
  origin marker; fronts face +Z.
- Empties may be missing. Recreate sockets as Attachments from the stats positions.
- Scale should be 1 stud per Blender unit; if about 3.57x too big, re-import with the unit set to Stud.

## The Builder module

`Builder.build(bundleName, assetName, rootName?) -> Model`. Set `ORIGIN_NAME` to the marker your export
script produces, then test the builder in Studio.

```lua
local Data = require(script.Parent.Data)
local Import = script.Parent
local ORIGIN_NAME = "Example_Origin"
local TURN = CFrame.Angles(0, math.pi, 0)

local function materialFor(slot: string): (Enum.Material, number)
	if slot:match("^Glass") then return Enum.Material.Glass, 0.6 end      -- 0.6 only when it wraps something
	if slot:match("^Glow") or slot == "Light" then return Enum.Material.Neon, 0 end
	if slot == "Ice" or slot == "Deep" or slot == "Shard" then return Enum.Material.Ice, 0 end
	if slot == "Mound" then return Enum.Material.Ground, 0 end
	if slot:match("Steel") or slot:match("Chrome") or slot:match("Frame") then return Enum.Material.Metal, 0 end
	return Enum.Material.SmoothPlastic, 0
end

local Builder = {}

function Builder.build(bundleName: string, assetName: string, rootName: string?): Model
	local bundle = Import[bundleName]
	local origin = bundle:FindFirstChild(ORIGIN_NAME, true) :: BasePart
	local model = Instance.new("Model")
	model.Name = assetName

	-- invisible root at the asset origin: this is the pivot, never the bounding box
	local root = Instance.new("Part")
	root.Name = rootName or "Root"
	root.Size = Vector3.new(1, 1, 1)
	root.Transparency = 1
	root.Anchored = true
	root.CanCollide = false
	root.CanQuery = false
	root.CFrame = CFrame.new()
	root.Parent = model
	model.PrimaryPart = root

	local prefix = assetName .. "_"
	for _, d in ipairs(bundle:GetDescendants()) do
		if d:IsA("MeshPart") and d.Name:sub(1, #prefix) == prefix then
			local p = d:Clone()
			-- position relative to the marker, then undo the importer's 180 degree turn
			p.CFrame = TURN * origin.CFrame:ToObjectSpace(d.CFrame)
			local slot = d.Name:sub(#prefix + 1)
			local material, transparency = materialFor(slot)
			p.Color = Color3.fromHex(Data.colors[d.Name])
			p.Material = material
			p.Transparency = transparency
			p.Anchored = true
			p.CanCollide = false
			p.Parent = model
		end
	end
	return model
end

return Builder
```

Points that matter:

- Match by **name prefix** and watch for prefixes that contain each other (`Lift_` vs `LiftArm_`): the
  trailing underscore in the prefix is what keeps them apart; never name an asset `Foo_Bar` next to `Foo`.
- If the origin marker itself came in rotated, `ToObjectSpace` already removes that; `TURN` removes the
  importer's half-turn so the rebuilt model matches the script's convention (front on Roblox -Z). If the
  project chose "rotate after placing" instead, drop `TURN` and rotate each placed prop by 180 degrees.
  Pick one and write it in the project notes.
- Colours only from `Data`. A missing key means the stats and the bundle are out of step: re-export both.
- Glass that wraps something (a helmet, a porthole) needs transparency; glass that is just a pane can stay
  more solid. Check both in Studio, not in the Blender preview.
- Rebuilt models go where the game expects them (`ReplicatedStorage.<Kind>`, the map folder). Keep the
  previous art in a `ServerStorage._OldArt` folder until the user is happy, then delete it.

## Markers

Add after the rebuild, as invisible anchored non-colliding Parts or Attachments named for their job:
`Intake`, `Bed`, `LandingPoint`, `Platform`, `MountSocket`. Position them from the script's constants converted
with `(x, z, -y)`, relative to the root. Game code looks markers up by name
(`model:FindFirstChild("Intake", true)`) and never measures the mesh. Spawn points in the map are tagged
marker parts (`CollectionService`), also never derived from art.

## Moving pieces

The moving piece was exported as its own asset with its origin at the motion reference point.

- Build it as its own Model. PrimaryPart = an invisible anchored core at the origin; every MeshPart
  unanchored, `Massless`, `CanCollide = false`, joined to the core with a `WeldConstraint`.
- Animate by tweening the core's `CFrame` (`TweenService`), from the rest position (script constant) by the
  travel (script constant). The welded parts follow, on server or client.
- If the model must stay fully anchored, tween a `CFrameValue` and call `model:PivotTo(value)` on `Changed`.
- For a big slam seen by everyone, fire one remote event and animate on each client; keep the server's delay
  equal to the client's wind-up + drop time.

## Colliders

- All MeshParts: `CanCollide = false`; set `CollisionFidelity = Box` on the imported originals in Studio (it
  can't be changed by a game script at runtime; clones keep it).
- Add plain Parts named `Collider` (Transparency 1, anchored) for: floors and platforms players stand on,
  steps (or one ramp over the steps), columns and walls that should stop them. A big machine needs roughly
  5-15 boxes.
- Things flown through or picked up get one invisible hit part (`Core` / `Hitbox`) with a `HitRadius`
  attribute or `CanTouch`, nothing else collides.

## Placing in the map

1. Footprint: read `size_roblox` from the stats, add walking room, and test the box at the target CFrame:
   `workspace:GetPartBoundsInBox(cf, size, params)`. List what it hits; move the model or clear the spot.
2. Ground: origin is bottom centre, so `PivotTo` the ground point. Check no ground-level faces are coplanar
   with the terrain or floor part. Lift slabs so their tops sit clearly above the ground.
3. Backdrops: keep the model's bounding box a few studs away from decal planes, sky cards and backdrop
   walls, and never coplanar with one. Tall parts close to a card clip through it from some camera angles.
4. Facing: confirm the front (door, sign, console) faces the player approach. If it faces away, the 180
   degree fix was missed or applied twice.
5. Screenshot, wait for the MeshParts to stream in, screenshot again, and judge the second one. For
   particle or glow checks set the client's `QualityLevel` to 21 first.
6. Save the place.

## Fault table

| Symptom | Cause | Fix |
|---|---|---|
| Everything grey | Importer dropped colours | Run the Builder; colours come from `Data` |
| Faces the wrong way / mirrored layout in X | 180 degree turn not undone | Apply `TURN` once (or rotate after placing) |
| About 3.57x too big | File read as metres | Import with unit = Stud |
| Pivot off-centre, sits in the ground | Pivot from bounding box | Use the origin marker / root part |
| Player snags on the model | Mesh collision | Box colliders, meshes non-colliding |
| Parts missing or boxy in the screenshot | Meshes still streaming | Wait, capture again |
| Glass looks solid in preview, wrong in game | Preview renders glass opaque | Judge and tune in Studio |
| Flicker where model meets ground / card | Coplanar faces | Leave a gap, lift or move |
| Wrong asset's parts in a model | Name prefix overlap | Rename asset, keep `<Asset>_` prefixes unique |
