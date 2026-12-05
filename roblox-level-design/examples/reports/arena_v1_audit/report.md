# Map audit: arena_exposed_spawn

**11 findings** (3 critical, 3 major, 5 minor). Profile: arena-tdm-12p (competitive_shooter), 12 players max. Geometry source: `offline-obb-raycast`.

> Geometric visibility is not weapon effectiveness or player behaviour. Travel times are kinematic estimates. Automated checks do not predict enjoyment: human multiplayer playtests remain required.

## Score
**61 / 100** (heuristic; weighted mean over the 82% of rubric weight that has evidence; range if unscored categories were 0 or 100: 49.8-67.8).

| Category | Weight | Score | Evidence |
|---|---|---|---|
| Spawn safety | 16 | 25 | measured, 4/4 metrics |
| Sightline balance | 12 | 66 | measured, 4/4 metrics |
| Cover distribution | 10 | 97 | measured, 3/3 metrics |
| Route diversity | 12 | 75 | measured, 4/4 metrics |
| Gameplay flow | 10 | 92 | measured, 3/3 metrics |
| Objective fairness | 12 | 0 | measured, 2/2 metrics |
| Combat accessibility | 6 | 99 | measured, 4/4 metrics |
| Verticality | 4 | 100 | measured, 1/1 metrics |
| Navigation clarity | 6 | - | no evidence (needs human review scores via --human) |
| Environmental identity | 4 | - | no evidence (needs human review scores via --human) |
| Visual composition | 4 | - | no evidence (needs human review scores via --human) |
| Mobile accessibility | 2 | - | no evidence (needs human review scores via --human) |
| Performance (static) | 2 | - | no evidence (needs the relevant analysis section) |

_Heuristic rubric score from geometric and static measurements. Not a prediction of retention, revenue or player enjoyment. Categories without evidence are excluded and listed; human playtests remain required._

## Findings
| ID | Severity | Type | Position (x, y, z) | Finding | Method |
|---|---|---|---|---|---|
| F01 | critical | exposed_spawn | -71, 0, -9 | Spawn 'spawn_8' is exposed: visible from 23% of sampled positions; an enemy can have a line on it 5.0 s after spawning | offline-obb-raycast |
| F02 | critical | exposed_spawn | -71, 0, -1 | Spawn 'spawn_9' is exposed: visible from 27% of sampled positions; an enemy can have a line on it 4.4 s after spawning | offline-obb-raycast |
| F03 | critical | exposed_spawn | -71, 0, 7 | Spawn 'spawn_10' is exposed: visible from 24% of sampled positions; an enemy can have a line on it 3.4 s after spawning | offline-obb-raycast |
| F04 | major | long_sightline | 75, 0, -47 | Unbroken 184-stud sightline (limit 140) | offline-obb-raycast |
| F05 | major | unequal_traversal | 0, 0.5, -30 | Teams reach objective:obj_n 2.2 s apart (A 4.9 s, B 7.1 s) | nav-estimate |
| F06 | major | unequal_traversal | 0, 0.5, 30 | Teams reach objective:obj_s 2.2 s apart (A 4.9 s, B 7.1 s) | nav-estimate |
| F07 | minor | long_sightline | -97, 0, -15 | Unbroken 157-stud sightline (limit 140) | offline-obb-raycast |
| F08 | minor | long_sightline | -97, 0, 17 | Unbroken 162-stud sightline (limit 140) | offline-obb-raycast |
| F09 | minor | long_sightline | -97, 0, 33 | Unbroken 145-stud sightline (limit 140) | offline-obb-raycast |
| F10 | minor | long_sightline | -81, 0, 9 | Unbroken 157-stud sightline (limit 140) | offline-obb-raycast |
| F11 | minor | long_sightline | 75, 0, 45 | Unbroken 173-stud sightline (limit 140) | offline-obb-raycast |

### F01 - Spawn 'spawn_8' is exposed: visible from 23% of sampled positions; an enemy can have a line on it 5.0 s after spawning (critical)
- Position: `-71, 0, -9`
- Evidence: visible_from_share = 0.232; threat_positions = 80; elevated_overlooks = 0; enemy_time_to_line_of_sight = 5.01; enemy_time_to_spawn = 11.89; worst_threat_position = [-37.0, 4.0, -11.0]; worst_threat_distance = 34.3; protection_seconds = 3.0
- Method: offline-obb-raycast (confidence medium)
- Recommended fix: Block the line from [-37.0, 4.0, -11.0] with a wall or angled exit, add a second covered exit, or move the spawn deeper behind cover.
- False-positive check: Spawn protection, one-way spawn doors or spawn-room shields not present in the geometry.

### F02 - Spawn 'spawn_9' is exposed: visible from 27% of sampled positions; an enemy can have a line on it 4.4 s after spawning (critical)
- Position: `-71, 0, -1`
- Evidence: visible_from_share = 0.272; threat_positions = 94; elevated_overlooks = 0; enemy_time_to_line_of_sight = 4.4; enemy_time_to_spawn = 12.1; worst_threat_position = [-37.0, 4.0, -11.0]; worst_threat_distance = 35.7; protection_seconds = 3.0
- Method: offline-obb-raycast (confidence medium)
- Recommended fix: Block the line from [-37.0, 4.0, -11.0] with a wall or angled exit, add a second covered exit, or move the spawn deeper behind cover.
- False-positive check: Spawn protection, one-way spawn doors or spawn-room shields not present in the geometry.

### F03 - Spawn 'spawn_10' is exposed: visible from 24% of sampled positions; an enemy can have a line on it 3.4 s after spawning (critical)
- Position: `-71, 0, 7`
- Evidence: visible_from_share = 0.235; threat_positions = 81; elevated_overlooks = 0; enemy_time_to_line_of_sight = 3.37; enemy_time_to_spawn = 12.2; worst_threat_position = [19.0, 4.0, 9.0]; worst_threat_distance = 90.1; protection_seconds = 3.0
- Method: offline-obb-raycast (confidence medium)
- Recommended fix: Block the line from [19.0, 4.0, 9.0] with a wall or angled exit, add a second covered exit, or move the spawn deeper behind cover.
- False-positive check: Spawn protection, one-way spawn doors or spawn-room shields not present in the geometry.

### F04 - Unbroken 184-stud sightline (limit 140) (major)
- Position: `75, 0, -47`
- Evidence: length = 183.5; from = [75.0, 0.0, -47.0]; to = [-97.0, 0.0, 17.0]; limit = 140
- Method: offline-obb-raycast (confidence medium)
- Recommended fix: Break the line with a wall segment, height change or an offset doorway near its midpoint ([-11.0, 0.0, -15.0]); keep a shorter angled line if long-range play is wanted here.
- False-positive check: Intended sniper lane? Then check both ends have cover and a flank that arrives in under one time-to-kill of exposure.

### F05 - Teams reach objective:obj_n 2.2 s apart (A 4.9 s, B 7.1 s) (major)
- Position: `0, 0.5, -30`
- Evidence: times = {'spawn:A': 4.94, 'spawn:B': 7.1}; asymmetry = 0.437; difference_seconds = 2.16
- Method: nav-estimate (confidence medium)
- Recommended fix: Move the objective or a spawn, or change one team's route length by ~35 studs.
- False-positive check: Attack/defend modes want defenders to arrive first; mark the objective with its owning team.

### F06 - Teams reach objective:obj_s 2.2 s apart (A 4.9 s, B 7.1 s) (major)
- Position: `0, 0.5, 30`
- Evidence: times = {'spawn:A': 4.94, 'spawn:B': 7.1}; asymmetry = 0.437; difference_seconds = 2.16
- Method: nav-estimate (confidence medium)
- Recommended fix: Move the objective or a spawn, or change one team's route length by ~35 studs.
- False-positive check: Attack/defend modes want defenders to arrive first; mark the objective with its owning team.

### F07 - Unbroken 157-stud sightline (limit 140) (minor)
- Position: `-97, 0, -15`
- Evidence: length = 156.9; from = [-97.0, 0.0, -15.0]; to = [51.0, 0.0, 37.0]; limit = 140
- Method: offline-obb-raycast (confidence medium)
- Recommended fix: Break the line with a wall segment, height change or an offset doorway near its midpoint ([-23.0, 0.0, 11.0]); keep a shorter angled line if long-range play is wanted here.
- False-positive check: Intended sniper lane? Then check both ends have cover and a flank that arrives in under one time-to-kill of exposure.

### F08 - Unbroken 162-stud sightline (limit 140) (minor)
- Position: `-97, 0, 17`
- Evidence: length = 162.0; from = [-97.0, 0.0, 17.0]; to = [55.0, 0.0, -39.0]; limit = 140
- Method: offline-obb-raycast (confidence medium)
- Recommended fix: Break the line with a wall segment, height change or an offset doorway near its midpoint ([-21.0, 0.0, -11.0]); keep a shorter angled line if long-range play is wanted here.
- False-positive check: Intended sniper lane? Then check both ends have cover and a flank that arrives in under one time-to-kill of exposure.

### F09 - Unbroken 145-stud sightline (limit 140) (minor)
- Position: `-97, 0, 33`
- Evidence: length = 144.9; from = [-97.0, 0.0, 33.0]; to = [31.0, 0.0, -35.0]; limit = 140
- Method: offline-obb-raycast (confidence medium)
- Recommended fix: Break the line with a wall segment, height change or an offset doorway near its midpoint ([-33.0, 0.0, -1.0]); keep a shorter angled line if long-range play is wanted here.
- False-positive check: Intended sniper lane? Then check both ends have cover and a flank that arrives in under one time-to-kill of exposure.

### F10 - Unbroken 157-stud sightline (limit 140) (minor)
- Position: `-81, 0, 9`
- Evidence: length = 156.9; from = [-81.0, 0.0, 9.0]; to = [67.0, 4.0, -43.0]; limit = 140
- Method: offline-obb-raycast (confidence medium)
- Recommended fix: Break the line with a wall segment, height change or an offset doorway near its midpoint ([-7.0, 2.0, -17.0]); keep a shorter angled line if long-range play is wanted here.
- False-positive check: Intended sniper lane? Then check both ends have cover and a flank that arrives in under one time-to-kill of exposure.

### F11 - Unbroken 173-stud sightline (limit 140) (minor)
- Position: `75, 0, 45`
- Evidence: length = 173.3; from = [75.0, 0.0, 45.0]; to = [-89.0, 0.0, -11.0]; limit = 140
- Method: offline-obb-raycast (confidence medium)
- Recommended fix: Break the line with a wall segment, height change or an offset doorway near its midpoint ([-7.0, 0.0, 17.0]); keep a shorter angled line if long-range play is wanted here.
- False-positive check: Intended sniper lane? Then check both ends have cover and a flank that arrives in under one time-to-kill of exposure.

## Travel times (estimates)

| From | To | Archetype | Seconds | Via | Alternatives (s) |
|---|---|---|---|---|---|
| spawn:A | objective:obj_n | soldier | 4.94 | ground | 5.55, 5.87 |
| spawn:A | objective:obj_s | soldier | 4.94 | ground | 5.16, 6.05 |
| spawn:A | spawn:B | soldier | 11.79 | ground | 12.61, 13.02 |
| spawn:B | objective:obj_n | soldier | 7.1 | ground | 9.16 |
| spawn:B | objective:obj_s | soldier | 7.1 | ground | 9.64, 10.79 |
| spawn:B | spawn:A | soldier | 11.79 | ground | 12.61, 13.02 |

Earliest possible team contact: **5.9 s** at `[23.0, 0.0, -7.0]`.

## Spawns

| Spawn | Team | Seen from (share) | Enemy LOS in (s) | Enemy reach (s) | Exits | Elevated overlooks |
|---|---|---|---|---|---|---|
| spawn_8 | A | 0.232 | 5.01 | 11.89 | 8 | 0 |
| spawn_9 | A | 0.272 | 4.4 | 12.1 | 8 | 0 |
| spawn_10 | A | 0.235 | 3.37 | 12.2 | 7 | 0 |
| spawn_16 | B | 0.046 | 9.86 | 12.02 | 3 | 0 |
| spawn_17 | B | 0.035 | 10.76 | 12.39 | 2 | 0 |
| spawn_18 | B | 0.038 | 10.26 | 11.89 | 3 | 0 |

## Metrics

| Metric | Value |
|---|---|
| access.reachable_share | 0.976 |
| access.traps | 0 |
| access.unreachable_markers | 0 |
| collision.issues | 0 |
| sight.close_quarters_area_share | 0.494 |
| sight.dominant_positions | 0 |
| sight.exposure_median | 0.145 |
| sight.exposure_p90 | 0.278 |
| sight.indoor_area_share | 0.0 |
| sight.longest | 183.5 |
| sight.mean_of_mean | 26.8 |
| sight.open_area_share | 0.17 |
| sight.over_limit_sightlines | 8 |
| sight.share_long | 0.163 |
| sight.share_mid | 0.475 |
| sight.share_over_long | 0.008 |
| sight.share_short | 0.353 |
| space.chokepoints | 0 |
| space.chokepoints_major | 0 |
| space.corridor_share | 0.308 |
| space.cover_density | 0.893 |
| space.dead_ends | 0 |
| space.exposed_crossings | 0 |
| space.levels | 2 |
| space.loops | 42 |
| space.max_cover_distance | 18.1 |
| space.no_cover | False |
| space.off_route_share | 0.173 |
| space.open_share | 0.0 |
| space.regions | 64 |
| space.route_diversity_min | 2 |
| space.walkable_area | 16560.0 |
| spawn.count | 6 |
| spawn.critical | 3 |
| spawn.enemy_los_seconds_min | 3.37 |
| spawn.enemy_reach_seconds_min | 11.89 |
| spawn.exits_min | 2 |
| spawn.exposed | 3 |
| spawn.p_any_safe | None |
| spawn.visible_share_max | 0.272 |
| spawn.visible_share_mean | 0.143 |
| trav.asymmetry_max | 0.437 |
| trav.contact_seconds | 5.9 |
| trav.flank_ratio_mean | 1.16 |
| trav.mobility_best_ratio | None |
| trav.mobility_shortcuts | 0 |
| trav.routes_min | 2 |
| trav.spawn_to_objective_max | 7.1 |
| trav.spawn_to_objective_mean | 6.02 |
| trav.unequal | 2 |

## Figures

- [overview.svg](overview.svg) - Top-down plan with markers and numbered findings.
- [floor_0.svg](floor_0.svg) - Floor-level diagram, level 0.
- [floor_1.svg](floor_1.svg) - Floor-level diagram, level 1.
- [exposure.svg](exposure.svg) - Exposure heatmap (how much of the map can see each position).
- [sightlines.svg](sightlines.svg) - Sightline heatmap with the longest sightlines drawn.
- [cover.svg](cover.svg) - Cover heatmap (green = cover close by, red = exposed).
- [width.svg](width.svg) - Passage width heatmap with chokepoint and dead-end markers.
- [routes.svg](routes.svg) - Traversal routes, route usage and first-contact point.
- [access.svg](access.svg) - Accessibility overlay: time from spawn and unreachable surfaces.
- [graph.svg](graph.svg) - Connectivity graph of rooms and corridors.
- [spawns.svg](spawns.svg) - Spawn exposure rays.

## Method and assumptions

- Nav grid: 4240 cells of 2.0 studs; 4140 playable (reachable from spawns); 2 floor level(s) at y = [0.0, 4.0].
- Sampling: 1035 fan samples, 345 visibility-graph samples, quality `normal`. Run time 3.7 s.
- 0 of 63 elements are approximated by their bounding box (meshes, unions, cylinders, spheres).
- Assumed (not measured) profile values: `archetypes[0].can_fly`, `archetypes[0].chest_height`, `archetypes[0].eye_height`, `archetypes[0].height`, `archetypes[0].jump_height`, `archetypes[0].max_slope`, `archetypes[0].radius`, `archetypes[0].step_height`, `archetypes[0].walk_speed`.
- Result fingerprint: `c5fa4e571ffcc249` (identical inputs reproduce it).
