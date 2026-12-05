---
name: roblox-blender
description: Generate low-poly Roblox models with headless Blender Python, preview and export FBX bundles, and rebuild them in Roblox Studio. Use for custom props, collectibles, map pieces, moving parts, asset uploads, or imported meshes with incorrect materials, scale, orientation, pivots, or collision.
license: Proprietary - internal use only
metadata:
  version: "1.0.0"
  short-description: "Blender-script models for Roblox: generate, preview, export, upload, rebuild in Studio"
---

# Roblox Blender

Models are **code**: a Python script builds each asset in headless Blender, so every model can be rebuilt,
resized and recoloured by editing numbers. Verify each stage before moving to the next.

```
generate (bpy script)  ->  preview sheet (PNG, look at it)  ->  export bundle FBX + stats JSON
      ->  import into Studio or upload through Open Cloud  ->  rebuild (Builder + Data modules)  ->  screenshot
```

Blender handles generation, previews, and FBX export. Rebuilds require Roblox Studio. Optional
Open Cloud uploads also require Studio MCP and permission to upload assets.

- [Blender generator scripts](references/blender-scripts.md) covers the generator pattern, FBX export
  settings, bundles, stats JSON, and preview sheets.
- [Studio import and rebuild](references/studio-rebuild.md) covers upload, the `Data` and `Builder`
  modules, coordinate conversion, moving pieces, markers, colliders, and placement checks.

Use the file layout in `references/blender-scripts.md` in the game repository. Once the export script exists,
run Blender headless from the game repository root.

```text
blender -b --factory-startup --python tools/blender/export_bundles.py --
```

Use the Blender executable on your PATH or its installed path. On Windows, use `blender.exe` or invoke
the quoted executable path with PowerShell's `&`. On macOS, a standard application install exposes
`/Applications/Blender.app/Contents/MacOS/Blender`. Pass script-specific arguments after `--`.

`--factory-startup` keeps add-ons and preferences from changing the result. Track generator scripts
in the game repository and ignore generated FBX, .blend and PNG files.

## Rules (each one cost a rebuild to learn)

### What the Roblox importer does to a model

1. **The importer drops material colours.** Every MeshPart arrives default grey. Colour is never carried by
   the FBX; it is carried by a separate table (rule 3) and applied in Studio.
2. **The importer turns the model 180 degrees about the vertical axis.** A Blender point `(x, y, z)` (Z-up)
   lands at Roblox `(-x, z, y)`, so a front modelled on Blender -Y ends up facing Roblox **+Z**, the opposite
   of a Roblox part's LookVector. Fix it in one place: either the Studio `Builder` undoes the turn (so Roblox
   `(x, y, z)` = Blender `(x, z, -y)`), or props are rotated 180 degrees after placing. Never "fix" it by
   modelling things backwards; the scripts stay in one honest convention (Blender +X = Roblox +X, +Z = up,
   +Y = Roblox -Z).
3. **One slot per colour / material, named by intent.** Build each asset from named slots (`Rust`, `Glass`,
   `Glow`, `Frame`); each slot becomes one mesh object `<Asset>_<Slot>` and so one MeshPart. The export writes
   a stats JSON (`{asset: {objects: {name: {tris, color}}}}`) which is turned into a Luau `Data` module, and a
   Studio `Builder` sets Color and Material per MeshPart from it. The slot *name* picks the material
   (`Glass*` -> Glass + transparency, `Glow*` / `Light` -> Neon, metal words -> Metal), so a new asset needs no
   new Studio code. Why: it is the only reliable way to get colour across, and it keeps the palette in one file.

### Pivots, markers, motion, collision

4. **Mark every gameplay point with an explicit marker, never mesh bounds.** Sockets, intakes, spawn points,
   landing points, the asset origin: each is a named invisible part / attachment (or, inside an FBX bundle, a
   tiny cube named `<PREFIX>_Origin` at the shared origin). Bounding boxes shift when a model gets a spout, a
   handle or a bevel, and bundled assets overlap at the origin, so bounds give the wrong pivot.
5. **A moving piece is its own asset, and its origin is the motion reference point.** A press head has its
   origin at the slab's bottom centre (the face that meets the bed); a claw at the magnet centre. Keep the rest
   height and travel as named constants in the script (`PRESS_REST_Z`, `PRESS_TRAVEL`) and reuse them in the
   previews and the game. In Studio: one anchored, invisible core part as PrimaryPart with every other part
   welded to it and unanchored; tween the core's CFrame. (For a model whose parts are all anchored, tween a
   `CFrameValue` and `PivotTo` on change instead.) Never tween MeshParts one by one.
6. **Collision comes from invisible box colliders, not the render mesh.** Set the MeshParts
   `CanCollide = false` (and `CollisionFidelity = Box` in Studio's Properties, to keep them cheap), then add a few plain invisible
   Parts for what the player can stand on or bump into. Mesh collision on bevelled junk snags characters,
   costs physics time on phones, and changes whenever the art changes.

### Checking the look

7. **Every preview sheet has a 5-stud human figure**, and a new prop is rendered beside an existing in-game
   prop of the same role (new obstacle next to an old obstacle). Size numbers alone do not show that a
   "small collectible" is the size of a fridge.
8. **Glass and other transparent slots render opaque in the Blender previews.** The preview is right for
   shape and colour only; judge transparency, Neon glow and anything seen *through* glass in Studio.
9. **Retake Studio screenshots after cloning MeshParts.** Mesh geometry streams in a moment after the clone,
   so the first capture shows missing or box-shaped parts. Wait, then capture again before judging.

### Placing in the map

10. **Check the footprint against existing map parts before placing a large model.** Take the size from the
    stats JSON, query the target box in Studio (`workspace:GetPartBoundsInBox`), and move or clear before
    placing. A 30-stud machine dropped on a guessed spot lands inside a fence or a spawn.
11. **Keep models clear of set-dressing planes and backdrops.** Leave a real gap (not 0) between a model and
    any ground decal plane, sky card or backdrop wall: coplanar faces z-fight, and tall pieces clip through
    cards placed close behind them.

### Uploading

12. **Use an approved directory when uploading through Studio MCP.** Export bundles into a fixed folder
    such as `assets/blender/bundles/` that the user has approved for Studio MCP file access.
13. **Group-owned places upload with `groupId`**, not the user id, or the asset can't be loaded in the place.
14. **Bundle many small models into a few assets.** Build every asset of a group at the world origin in one
    FBX (they overlap; object names keep them apart) plus the origin marker, upload the bundle once, and let the
    `Builder` pull out one asset by name prefix. One upload can hold a whole group of collectibles.

Studio MCP and its asset import helpers are external dependencies for the optional Open Cloud workflow.
Use the current `rbx-import-asset` instructions when that helper is available. You can generate and
preview FBX bundles locally, then import them directly in Studio to check the rebuild.

## Good modelling checklist (mobile Roblox)

Treat these figures as starting budgets and confirm performance on a phone with the `roblox-performance` skill.

- **Scale:** 1 Blender unit = 1 stud. A character is 5 studs tall; handheld collectibles 4-5 studs, flight
  obstacles 7-10, map machines 20-40.
- **Triangles:** small collectibles and obstacles 300-2,300; rocket / vehicle parts under 4,000; map props
  under 8,000; a one-off hero machine up to about 14,000. Print the count per asset on export and look at it.
- **Segments:** cylinders 8-16 sides (6 for cables, 4-8 for bolts and legs), spheres 12 x 8 or less. Round
  things read as round at phone size long before they are smooth.
- **Bevel every hard edge**, one segment, angle-limited (35 degrees): 0.05 studs on small items, 0.08-0.12 on
  props, 0.2 on soft things like sofas. Bevels catch light and make the silhouette read; sharp boxes look like
  placeholder parts. Skip the bevel on already-round geometry (spheres, tori, text).
- **Silhouette first:** one or two big shapes, exaggerated features (oversized handle, fat bolts, thick
  rims). Detail smaller than about 0.2 studs disappears on a phone; leave it out.
- **Few slots:** 3-8 colours per asset (a big machine can reach 18). Every slot is a MeshPart and a draw
  call. Reuse palette keys across assets so the game holds one palette.
- **No image textures.** Flat colour per slot plus Roblox materials; an optional vertex-colour grime layer is
  for the previews only (Roblox ignores it unless set up for it).
- **Tell a story with wear:** a dent (vertex jitter on body slots), a rust patch, a part hanging ajar, tape
  over a rip. Seeded random so rebuilds are identical.
- **Origin by role:** ground props at bottom centre; things that spin or float at their centre; stackable
  parts at the joint (base ring, hub); moving pieces at the motion reference point.
- **Front faces Blender -Y** for anything with a front (door, sign text, console), every asset, no exceptions.
- **Shade smooth with sharp edges by angle** (about 38 degrees) so curved surfaces are smooth and bevels crisp.

## Done means

- Preview sheets rendered and looked at (with the human figure), stats printed.
- Bundles imported for a Studio check. If assets were uploaded, record their IDs in the project documentation.
- Rebuilt in Studio through the `Builder`: colours and materials right, front facing the intended way,
  pivot on the marker, colliders in place, footprint clear.
- A second Studio screenshot (after meshes streamed in) checked, including the glass and glow parts.
- Place saved.
