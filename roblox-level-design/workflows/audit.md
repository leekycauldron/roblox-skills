# AUDIT workflow - find and quantify problems in an existing map

Strictly read-only. Use only tools labelled READ-ONLY (and PLAY MODE probes if the user agrees to a play session).
Do not build debug geometry unless the user asks for an in-viewport overlay. Change nothing, save nothing.

Load: the genre reference for the game; `references/performance.md` if performance is in scope;
`references/scoring-rubrics.md` when you report a score or need a metric definition.

## 1. Scope

Which map (path in Workspace), which questions (spawn camping? sightlines? character advantages? performance?),
which modes and player counts. Confirm "do not modify" explicitly in your plan.

## 2. Profile

As in DESIGN step 1: `probe`, code search, optional `playtest_probe`. For character-specific questions every
archetype needs real numbers (speed, jump, dash, flight, teleport, weapon range). Unmeasured values stay labelled
`assumed` and are listed in the report.

## 3. Get the geometry

```
python scripts/rld.py luau export --set root=Workspace.Map.Arena --out run/studio/export.luau
# run in Studio (Edit, read-only) -> save output (or let the bridge save it) ->
python scripts/rld.py ingest run/studio/export*.txt --out run/map.json
```

- Check the export's `meta` and `warnings`: part cap reached, terrain approximated by columns, parts skipped.
- Options: `bounds=[x0,z0,x1,z1]`, `include_decor=false`, `max_parts`, `kind_tags` / `marker_tags` to map the
  project's own tags, `terrain_cell=0` to skip terrain.
- No markers found? Spawns are discovered as SpawnLocations. Add missing objectives or checkpoints to `map.json`
  by hand from `inspect_instance` positions (kind, pos, team) - in the file, not in the place.
- No Studio: audit a previously exported or planned layout and say so.

## 4. Offline audit

```
python scripts/rld.py analyze run/map.json --profile run/profile.json --out run/audit [--quality high]
```

Read `run/audit/report.md`. Sections: findings (id, severity, coordinates, evidence, method, fix, false-positive
check), travel-time table per archetype, spawn table, metrics, figures. Heatmaps: `exposure.svg`, `sightlines.svg`,
`cover.svg`, `width.svg`, `routes.svg`, `access.svg`, `spawns.svg`, `graph.svg`, per-floor plans when multi-level.

What each question maps to:

| Question | Findings | Key metrics | Figure |
|---|---|---|---|
| Spawn camping | `exposed_spawn`, `spawn_sees_spawn`, `spawn_rush`, `spawn_single_exit`, `dynamic_spawn_unsafe` | `spawn.visible_share_max`, `spawn.enemy_los_seconds_min`, `spawn.exits_min`, `spawn.p_any_safe` | `spawns.svg` |
| Sightline imbalance | `long_sightline`, `dominant_position`, `exposed_area` | `sight.longest`, `sight.share_*`, `sight.exposure_p90` | `sightlines.svg`, `exposure.svg` |
| Character or mobility advantage | `mobility_shortcut`, `archetype_blocked` | travel table per archetype, `trav.mobility_best_ratio` | `routes.svg` |
| Team fairness | `unequal_traversal`, `instant_contact` | `trav.asymmetry_max`, `trav.contact_seconds` | `routes.svg` |
| Flow | `chokepoint`, `dead_end`, `exposed_crossing` | `space.route_diversity_min`, `space.loops`, `space.cover_density` | `width.svg`, `graph.svg`, `cover.svg` |
| Broken geometry | `unreachable_marker`, `inaccessible_region`, `player_trap`, `floor_gap`, `collision_*` | `access.reachable_share` | `access.svg` |

Racing: `rld.py racing` (needs `track.centerline` or >= 4 ordered checkpoints, and jump markers). Obbies: `rld.py obby`.

## 5. Confirm with the engine

Offline rays see boxes and wedges; meshes, unions and terrain are bounding boxes. Before reporting visibility findings:

```
python scripts/rld.py debug-config run/audit/analysis.json --verify --out run/verify.json
python scripts/rld.py luau verify --config run/verify.json --out run/studio/verify.luau     # read-only
```

Each segment returns "confirmed by engine raycast" or "refuted: blocked by <instance>". Drop or downgrade refuted
findings and say so. For a full engine-truth pass run `sightlines` (set `eye_heights`, `max_sightline`,
`collision_group` to match the game) and `python scripts/rld.py engine-report`. Also: `boundary_check` with the
intended bounds, `pathfinding` as an independent travel-time check, `perf_census` -> `rld.py perf`.

## 6. Judge the findings

For each finding run its false-positive check. Common false positives:

- Tops of props and roofs reported unreachable - intended; ignore unless a marker is there.
- Sightline "over" a mesh the offline box treats as lower or absent -> `verify` settles it.
- Spawn exposure where the game has spawn protection, one-way doors or shields not present as geometry.
- Mobility "shortcut" that is the hero's intended identity - it is a defect only when it beats defenders' reaction.
- Chokepoints at doors that have a comparable alternative (the tool already drops those with a small detour).
- Scripted movers (doors, elevators, teleporters) missing from the export - add them as `teleporter` markers.

Thresholds are the profile's (`combat.*`) and `--options` (`spatial.choke_width`, `corridor_width`,
`dead_end_depth`, `open_crossing`; `spawns.camp_seconds`, `exit_distance`, `threat_range`, `trials`, `seed`).
Report which thresholds you used when they differ from defaults.

## 7. Report

Use `templates/audit-report.md`. Lead with the answer to the user's questions, then findings with coordinates,
evidence, confidence and a specific fix each; then what was measured versus assumed, what was not tested, and
the human playtest that would confirm the top findings. Include a score only with its coverage and the disclaimer.
State plainly that nothing in the place was modified.
