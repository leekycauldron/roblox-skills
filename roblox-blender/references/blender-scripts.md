# Blender generator scripts

Use this example layout for the generator scripts and output in your game's repository.

## File layout

```
tools/blender/
  <prefix>_common.py      shared: PALETTE, Builder, reset, bounds, tri_count, export_fbx, render helpers
  <group>.py              one file per asset group; each asset is a function returning its objects;
                          the file ends with ASSETS = {'Name': fn, ...}
  export_bundles.py       one FBX per group + stats JSON
  render_previews.py      preview sheets
assets/blender/
  bundles/*.fbx          generated FBX bundles (gitignored)
  previews/*.png         generated preview sheets (gitignored)
  stats.json             generated geometry and colour data (gitignored)
```

Every script starts with `sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))` so the shared module
imports under `blender -b --python`. Arguments after `--` come from `sys.argv[sys.argv.index('--') + 1:]`.
Call `bpy.ops.wm.read_factory_settings(use_empty=True)` before building each asset or group.

## The Builder pattern

An asset is a function that fills named **slots** and calls `build()`:

```python
def press_head():
    b = Builder('WorkshopPressHead', {'Slab': 'steel', 'Edge': 'yellow', 'Rod': 'chrome'}, bevel=0.12, seed=311)
    b.box('Slab', (7.2, 7.2, 1.3), loc=(0, 0, 0.75))
    b.cyl('Rod', 0.55, 9.6, loc=(2.2, 0, 6.6), seg=12)
    return b.build()
```

- `slots`: slot name -> palette key. A slot is one colour region = one mesh object `<Asset>_<Slot>` = one
  MeshPart. Adding geometry to an unknown slot raises, which catches typos.
- One `bmesh` per slot; primitives (`box`, `cyl`, `sphere`, `ico`, `torus`, `lathe`, `ring`, `prism`, `beam`,
  `bolt`, `text`, `stripes`) append into it through a transform stack (`with b.at(loc, rot):`). Sizes in studs,
  rotations in degrees.
- `raw` geometry (spheres, tori, bolts, text) skips the bevel pass; it is merged into the slot afterwards.
- `build()` per slot: merge doubles, fix normals, apply a 1-segment angle-limited Bevel modifier, triangulate,
  optional vertex jitter for dents (seeded noise), shade smooth + sharp by angle, assign the palette material,
  store the hex colour as a custom property such as `ob['slot_color']` for the stats.
- **Every mesh object's origin is the asset origin**, not its own centre, so the slots keep their layout when
  imported and the asset is never re-centred. To centre a floating item, shift the vertices before `build()`.
- Sockets are named empties (`b.empty('MountSocket', (0, 0, 5.3))`). The importer may drop empties, so their
  Roblox positions are written to the stats and recreated as Attachments in Studio.

Palette: one dict, `key: (sRGB hex, roughness, metallic, emission)`. Group files may add keys
(`PALETTE.update`). Convert hex to linear for Blender; export the sRGB hex unchanged for Roblox.

## Coordinates and export

Model in Blender's Z-up frame with: Blender +X = Roblox +X, +Z = Roblox +Y, +Y = Roblox -Z. Fronts face -Y.
Helper: `to_roblox((x, y, z)) = (x, z, -y)`; report sizes as `[size.x, size.z, size.y]`.

FBX settings that round-trip with identity rotation and scale 1 on every node:

```python
bpy.ops.export_scene.fbx(filepath=path, use_selection=True, object_types={'MESH', 'EMPTY'},
    axis_forward='-Z', axis_up='Y', global_scale=1.0, apply_unit_scale=True,
    apply_scale_options='FBX_SCALE_UNITS', bake_space_transform=True, use_mesh_modifiers=True,
    mesh_smooth_type='FACE', colors_type='SRGB', add_leaf_bones=False, bake_anim=False, use_triangles=True)
```

- If the model arrives about 3.57x too big in Roblox, the importer read the file as metres: set the scale
  unit to Stud.
- Despite these settings the model still lands turned 180 degrees about Y in Studio (Blender `(x, y, z)` ->
  Roblox `(-x, z, y)`). That is handled on the Studio side; see `studio-rebuild.md`.
- Emission is Blender-only; glow slots become Neon in Studio by name.

## Bundles and stats

`export_bundles.py`, per group:

1. Reset the scene, call every asset function; all assets sit at the world origin and overlap. That is fine:
   object names carry the asset.
2. Remove empties (positions go in the stats instead).
3. Add a 0.2-stud cube named `<PREFIX>_Origin` at `(0, 0, 0)`. The Studio builder measures every MeshPart
   relative to it to restore each asset's pivot.
4. Export one FBX `bundles/<PREFIX>_<group>.fbx`; print object and triangle counts.
5. Write the stats JSON: `{asset: {group, tris, size_roblox, objects: {name: {tris, color}}, empties}}`.

Then generate the Luau `Data` module from the stats (a few lines of Python): a `colors` map
`{<Asset>_<Slot> = "RRGGBB"}` and an `assets` list per bundle. Keep it generated; never hand-edit colours in
Studio, change the palette and rebuild.

Group by how the game loads things (all flight obstacles together, all collectibles together), and put moving
pieces (`WorkshopPressHead`, `WorkshopGrabber`) in the same bundle as their machine but as their own assets.

## Preview sheets

Render with EEVEE, a sun, a flat world colour and a large backdrop plane just under z = 0 (`-0.01`, so it
never z-fights with ground-level faces). Fit the camera to the bounding box of everything in the shot;
orthographic for sheets, a perspective close-up when judging how something looks from player height.

- **Grid sheet** for many small assets: one cell per asset, bottom on the ground, a text label under each,
  12 per page at most. Add the 5-stud human as the last cell.
- **Single shot** for a big model: the model, its moving piece at the rest position, and the human standing
  where a player would stand. Render a second shot with the moving piece at the end of its travel
  (`PRESS_REST_Z - PRESS_TRAVEL`) to see that rods are long enough and nothing clips.
- **Role comparison:** put a new prop beside an existing prop of the same role from the older group.
- The human is a preview-only block figure (2 x 1 x 5 studs: legs, torso + arms, head); never export it.
- Use a dark backdrop for pale or icy assets so the silhouette shows.

Inspect every PNG before exporting. Check: silhouette readable when the image is shrunk to
phone size, scale against the human, front on -Y, nothing floating or intersecting by accident. Do not judge
transparency here: glass slots render opaque.
