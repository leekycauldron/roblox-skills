# POLISH workflow - from greybox to a distinctive, readable environment

Modifies the place (authorization required). The approved gameplay layout is frozen: collision does not change
unless the user explicitly authorizes a layout change, and the tools prove it with a collision signature.

Load: `references/environmental-art.md`, `references/lighting-and-composition.md`, `references/wayfinding.md`;
`references/architectural-design.md` when adding structure; `references/mobile-first-design.md` for small screens.

## 1. Baseline (before touching anything)

1. AUDIT the greybox and keep `analysis.json` as the baseline. Polish must not move its metrics.
2. `screen_capture` reference views: each spawn, each objective, each lane or route start, one overview. Save them.
3. Inventory what the project already has: `search_game_tree` for asset folders, kits, materials, existing maps'
   palettes; use project assets and references where authorized before generating anything new.

## 2. Art direction in one page

Fill `templates/art-direction.md`: identity statement (place + mood + one twist), three reference adjectives,
palette (dominant, secondary, accent, team or region colours), material hierarchy (2-3 structural, 1-2 trim,
1 accent), shape language, the landmark list (one per region, one map-wide), lighting key (time of day, key/fill,
fog), and what the map must NOT look like. Every later decision cites this page.

## 3. Structure pass (silhouette and proportion)

Turn boxes into architecture without changing footprints:
- Break tall walls into base, body and cap; add depth with trims, pilasters and recessed panels in the Decor folder
  (non-colliding). Vary roof lines so regions have different silhouettes.
- Give each region a different shape family or rhythm so players can tell where they are from geometry alone.
- Landmarks: build or place them at the `landmark` markers; check they are visible from the routes that need them
  (raycast or screenshot), and that no two regions share a landmark silhouette.

## 4. Theme pass with the tool

```
python scripts/rld.py luau polish_pass --set map=Workspace.Map.<Name> --set theme=<theme> --set dry_run=true --out run/studio/polish_dry.luau
```

Themes: `templates/themes/*.json` (`futuristic_city`, `industrial_yard`, `fantasy_village`, `toon_bright`) or a
copy edited to match the art direction: per-kind material/colour with deterministic value variation, wall trims
(base/top, optional emissive accent), team tints, landmark lights (no shadows), Lighting properties and effects.
Dry run first; read the stats; then run with `dry_run=false` after the user agrees. The result reports
`collision_signature.gameplay_layout_preserved`; if it is false, stop and undo.

What the tool does not do, and you do by hand with normal Studio tools: hero props, signage, decals, foliage,
bespoke meshes (`insert_asset`, `generate_mesh`, `generate_material` or Blender where available - never required).
Rules for hand-placed dressing: parent under `<Map>/Decor`, tag `MapDecor`, `CanCollide/CanQuery/CanTouch = false`
unless it is meant to be cover (then it is gameplay: goes through DESIGN, not POLISH).

## 5. Prop and storytelling pass

- Cluster props in purposeful groups (a workstation, a spill, a market stall) against walls, corners and landmarks;
  leave lanes and landing zones clean. One story per region, readable in a glance while moving.
- Signifiers: consistent colour or shape for "you can climb/use this", a different one for hazards. Mark
  non-walkable look-alikes so they do not read as routes.
- Check clutter: `perf_census` -> `python scripts/rld.py perf` flags windows with more than one small decor prop
  per ~40 square studs.

## 6. Lighting and readability

- Lighting must not carry gameplay information that disappears at low quality: shadows are off below graphics
  quality level 4, and light range is capped (see `references/lighting-and-composition.md`).
- Guide with light: brighter exits and objectives, darker dead space; one accent colour reserved for interactables.
- Take the same reference views again and run the proxies:

```
python scripts/rld.py contrast shots/spawn_a.png --pair 610,300,60,140:520,260,240,220:character --out run/contrast_spawn_a.json
```

  `--pair` = a box on a character (or projectile, or objective) and a box of its backdrop. Below 3:1 the subject is
  hard to pick out. Also read edge density (busy), dark share, flat regions. These are proxies; a person must still
  look at it on a phone.

## 7. Verify nothing gameplay-relevant moved

1. `export` + `analyze` again; `python scripts/rld.py compare run/baseline/analysis.json run/polished/analysis.json`.
   Any metric change means decor is colliding or blocking sight: find it (`verify`, `inspect_instance`) and fix it.
2. Engine check of the top sightlines and spawn lines (`verify`).
3. `perf_census` before and after: report the added cost honestly as a static estimate.
4. Play it (with agreement): routes still clear at speed, landmarks visible, hazards obvious.

## 8. Hand over

Screens before/after per reference view, the art-direction page, theme file used, what was added (counts, folders),
collision-preserved proof, perf delta, contrast results, and open items needing a human eye (composition, mood,
fun). Undo: Ctrl+Z, or `luau cleanup --set polish=true`; Lighting values changed are listed with their old values.

## Avoid

Generic boxes with a texture; one treatment copied across every map; flat ambient lighting; neon without a source
or meaning; particles everywhere; detail in the lanes; dressing that hides players, projectiles or routes.
