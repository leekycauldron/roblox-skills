# Map audit: lanes_3_s2

**5 findings** (2 major, 3 minor). Profile: hero-shooter-16p (hero_shooter), 16 players max. Geometry source: `offline-obb-raycast`.

> Geometric visibility is not weapon effectiveness or player behaviour. Travel times are kinematic estimates. Automated checks do not predict enjoyment: human multiplayer playtests remain required.

## Score
**89 / 100** (heuristic; weighted mean over the 84% of rubric weight that has evidence; range if unscored categories were 0 or 100: 74.8-90.8).

| Category | Weight | Score | Evidence |
|---|---|---|---|
| Spawn safety | 13 | 100 | measured, 4/4 metrics |
| Sightline balance | 10 | 74 | measured, 4/4 metrics |
| Cover distribution | 8 | 91 | measured, 3/3 metrics |
| Route diversity | 10 | 88 | measured, 4/4 metrics |
| Character fairness | 16 | 83 | measured, 5/5 metrics |
| Objective fairness | 10 | 100 | measured, 2/2 metrics |
| Gameplay flow | 8 | 100 | measured, 2/2 metrics |
| Combat accessibility | 5 | 100 | measured, 4/4 metrics |
| Verticality | 4 | 50 | measured, 1/1 metrics |
| Navigation clarity | 5 | - | no evidence (needs human review scores via --human) |
| Environmental identity | 4 | - | no evidence (needs human review scores via --human) |
| Visual composition and effect readability | 4 | - | no evidence (needs human review scores via --human) |
| Mobile accessibility | 1 | - | no evidence (needs human review scores via --human) |
| Performance (static) | 2 | - | no evidence (needs the relevant analysis section) |

_Heuristic rubric score from geometric and static measurements. Not a prediction of retention, revenue or player enjoyment. Categories without evidence are excluded and listed; human playtests remain required._

## Findings
| ID | Severity | Type | Position (x, y, z) | Finding | Method |
|---|---|---|---|---|---|
| F01 | major | long_sightline | -127, 0, -17 | Unbroken 223-stud sightline (limit 170) | offline-obb-raycast |
| F02 | major | long_sightline | 121, 0, -13 | Unbroken 222-stud sightline (limit 170) | offline-obb-raycast |
| F03 | minor | long_sightline | -95, 0, -9 | Unbroken 194-stud sightline (limit 170) | offline-obb-raycast |
| F04 | minor | long_sightline | 85, 0, -5 | Unbroken 185-stud sightline (limit 170) | offline-obb-raycast |
| F05 | minor | long_sightline | 105, 0, -9 | Unbroken 206-stud sightline (limit 170) | offline-obb-raycast |

### F01 - Unbroken 223-stud sightline (limit 170) (major)
- Position: `-127, 0, -17`
- Evidence: length = 223.1; from = [-127.0, 0.0, -17.0]; to = [89.0, 0.0, 39.0]; limit = 170
- Method: offline-obb-raycast (confidence medium)
- Recommended fix: Break the line with a wall segment, height change or an offset doorway near its midpoint ([-19.0, 0.0, 11.0]); keep a shorter angled line if long-range play is wanted here.
- False-positive check: Intended sniper lane? Then check both ends have cover and a flank that arrives in under one time-to-kill of exposure.

### F02 - Unbroken 222-stud sightline (limit 170) (major)
- Position: `121, 0, -13`
- Evidence: length = 222.2; from = [121.0, 0.0, -13.0]; to = [-95.0, 0.0, 39.0]; limit = 170
- Method: offline-obb-raycast (confidence medium)
- Recommended fix: Break the line with a wall segment, height change or an offset doorway near its midpoint ([13.0, 0.0, 13.0]); keep a shorter angled line if long-range play is wanted here.
- False-positive check: Intended sniper lane? Then check both ends have cover and a flank that arrives in under one time-to-kill of exposure.

### F03 - Unbroken 194-stud sightline (limit 170) (minor)
- Position: `-95, 0, -9`
- Evidence: length = 194.0; from = [-95.0, 0.0, -9.0]; to = [93.0, 0.0, 39.0]; limit = 170
- Method: offline-obb-raycast (confidence medium)
- Recommended fix: Break the line with a wall segment, height change or an offset doorway near its midpoint ([-1.0, 0.0, 15.0]); keep a shorter angled line if long-range play is wanted here.
- False-positive check: Intended sniper lane? Then check both ends have cover and a flank that arrives in under one time-to-kill of exposure.

### F04 - Unbroken 185-stud sightline (limit 170) (minor)
- Position: `85, 0, -5`
- Evidence: length = 185.3; from = [85.0, 0.0, -5.0]; to = [-95.0, 0.0, 39.0]; limit = 170
- Method: offline-obb-raycast (confidence medium)
- Recommended fix: Break the line with a wall segment, height change or an offset doorway near its midpoint ([-5.0, 0.0, 17.0]); keep a shorter angled line if long-range play is wanted here.
- False-positive check: Intended sniper lane? Then check both ends have cover and a flank that arrives in under one time-to-kill of exposure.

### F05 - Unbroken 206-stud sightline (limit 170) (minor)
- Position: `105, 0, -9`
- Evidence: length = 205.7; from = [105.0, 0.0, -9.0]; to = [-95.0, 0.0, 39.0]; limit = 170
- Method: offline-obb-raycast (confidence medium)
- Recommended fix: Break the line with a wall segment, height change or an offset doorway near its midpoint ([5.0, 0.0, 15.0]); keep a shorter angled line if long-range play is wanted here.
- False-positive check: Intended sniper lane? Then check both ends have cover and a flank that arrives in under one time-to-kill of exposure.

## Travel times (estimates)

| From | To | Archetype | Seconds | Via | Alternatives (s) |
|---|---|---|---|---|---|
| spawn:A | objective:obj_mid | ranger | 10.16 | ground | 10.22, 12.15 |
| spawn:A | objective:obj_mid | brawler | 7.76 | jump | - |
| spawn:A | objective:obj_mid | skydancer | 7.81 | fly | - |
| spawn:A | objective:obj_mid | blinker | 8.38 | teleport | - |
| spawn:A | objective:obj_north | ranger | 9.7 | ground | 12.1, 12.95 |
| spawn:A | objective:obj_north | brawler | 7.39 | speed | - |
| spawn:A | objective:obj_north | skydancer | 8.03 | fly | - |
| spawn:A | objective:obj_north | blinker | 7.94 | teleport | - |
| spawn:A | objective:obj_south | ranger | 9.78 | ground | 11.06, 12.6 |
| spawn:A | objective:obj_south | brawler | 7.45 | speed | - |
| spawn:A | objective:obj_south | skydancer | 7.85 | fly | - |
| spawn:A | objective:obj_south | blinker | 8.01 | teleport | - |
| spawn:A | spawn:B | ranger | 19.19 | ground | 20.08, 20.4 |
| spawn:A | spawn:B | brawler | 14.62 | speed | - |
| spawn:A | spawn:B | skydancer | 15.06 | fly | - |
| spawn:A | spawn:B | blinker | 17.48 | teleport | - |
| spawn:B | objective:obj_mid | ranger | 10.16 | ground | 10.24, 12.28 |
| spawn:B | objective:obj_mid | brawler | 7.76 | jump | - |
| spawn:B | objective:obj_mid | skydancer | 7.97 | fly | - |
| spawn:B | objective:obj_mid | blinker | 8.46 | teleport | - |
| spawn:B | objective:obj_north | ranger | 9.7 | ground | 12.11, 12.92 |
| spawn:B | objective:obj_north | brawler | 7.39 | speed | - |
| spawn:B | objective:obj_north | skydancer | 8.19 | fly | - |
| spawn:B | objective:obj_north | blinker | 8.06 | teleport | - |
| spawn:B | objective:obj_south | ranger | 9.78 | ground | 11.11, 12.55 |
| spawn:B | objective:obj_south | brawler | 7.45 | speed | - |
| spawn:B | objective:obj_south | skydancer | 8.02 | fly | - |
| spawn:B | objective:obj_south | blinker | 8.08 | teleport | - |
| spawn:B | spawn:A | ranger | 19.19 | ground | 20.07, 20.4 |
| spawn:B | spawn:A | brawler | 14.62 | speed | - |
| spawn:B | spawn:A | skydancer | 15.06 | fly | - |
| spawn:B | spawn:A | blinker | 17.48 | teleport | - |

Earliest possible team contact: **9.7 s** at `[-1.0, 0.0, -33.0]`.

## Spawns

| Spawn | Team | Seen from (share) | Enemy LOS in (s) | Enemy reach (s) | Exits | Elevated overlooks |
|---|---|---|---|---|---|---|
| spawn_11 | A | 0.032 | 17.89 | 19.16 | 3 | 0 |
| spawn_12 | A | 0.026 | 18.54 | 19.23 | 3 | 0 |
| spawn_13 | A | 0.032 | 18.12 | 19.59 | 3 | 0 |
| spawn_14 | A | 0.029 | 18.54 | 19.73 | 2 | 0 |
| spawn_15 | A | 0.026 | 18.54 | 19.96 | 3 | 0 |
| spawn_16 | A | 0.024 | 18.64 | 20.05 | 3 | 0 |
| spawn_17 | A | 0.032 | 17.89 | 19.91 | 3 | 0 |
| spawn_18 | A | 0.026 | 18.64 | 19.68 | 3 | 0 |
| spawn_24 | B | 0.024 | 18.31 | 19.16 | 3 | 0 |
| spawn_25 | B | 0.021 | 18.31 | 19.23 | 3 | 0 |
| spawn_26 | B | 0.024 | 18.31 | 19.59 | 3 | 0 |
| spawn_27 | B | 0.018 | 18.45 | 19.73 | 2 | 0 |
| spawn_28 | B | 0.026 | 18.31 | 19.96 | 3 | 0 |
| spawn_29 | B | 0.021 | 18.45 | 20.05 | 3 | 0 |
| spawn_30 | B | 0.035 | 17.51 | 19.91 | 3 | 0 |
| spawn_31 | B | 0.026 | 18.45 | 19.68 | 3 | 0 |

## Metrics

| Metric | Value |
|---|---|
| access.reachable_share | 0.984 |
| access.traps | 0 |
| access.unreachable_markers | 0 |
| collision.issues | 0 |
| sight.close_quarters_area_share | 0.286 |
| sight.dominant_positions | 0 |
| sight.exposure_median | 0.094 |
| sight.exposure_p90 | 0.132 |
| sight.indoor_area_share | 0.005 |
| sight.longest | 223.1 |
| sight.mean_of_mean | 28.6 |
| sight.open_area_share | 0.076 |
| sight.over_limit_sightlines | 8 |
| sight.share_long | 0.103 |
| sight.share_mid | 0.601 |
| sight.share_over_long | 0.002 |
| sight.share_short | 0.294 |
| space.chokepoints | 0 |
| space.chokepoints_major | 0 |
| space.corridor_share | 0.348 |
| space.cover_density | 0.945 |
| space.dead_ends | 0 |
| space.exposed_crossings | 0 |
| space.levels | 1 |
| space.loops | 98 |
| space.max_cover_distance | 22.5 |
| space.no_cover | False |
| space.off_route_share | 0.09 |
| space.open_share | 0.0 |
| space.regions | 100 |
| space.route_diversity_min | 2 |
| space.walkable_area | 21612.0 |
| spawn.count | 16 |
| spawn.critical | 0 |
| spawn.enemy_los_seconds_min | 17.51 |
| spawn.enemy_reach_seconds_min | 19.16 |
| spawn.exits_min | 2 |
| spawn.exposed | 0 |
| spawn.p_any_safe | None |
| spawn.visible_share_max | 0.035 |
| spawn.visible_share_mean | 0.026 |
| trav.asymmetry_max | 0.0 |
| trav.contact_seconds | 9.66 |
| trav.flank_ratio_mean | 1.11 |
| trav.mobility_best_ratio | 0.76 |
| trav.mobility_shortcuts | 0 |
| trav.routes_min | 3 |
| trav.spawn_to_objective_max | 10.16 |
| trav.spawn_to_objective_mean | 9.88 |
| trav.unequal | 0 |

## Figures

- [overview.svg](overview.svg) - Top-down plan with markers and numbered findings.
- [exposure.svg](exposure.svg) - Exposure heatmap (how much of the map can see each position).
- [sightlines.svg](sightlines.svg) - Sightline heatmap with the longest sightlines drawn.
- [cover.svg](cover.svg) - Cover heatmap (green = cover close by, red = exposed).
- [width.svg](width.svg) - Passage width heatmap with chokepoint and dead-end markers.
- [routes.svg](routes.svg) - Traversal routes, route usage and first-contact point.
- [access.svg](access.svg) - Accessibility overlay: time from spawn and unreachable surfaces.
- [graph.svg](graph.svg) - Connectivity graph of rooms and corridors.
- [spawns.svg](spawns.svg) - Spawn exposure rays.

## Method and assumptions

- Nav grid: 5493 cells of 2.0 studs; 5403 playable (reachable from spawns); 1 floor level(s) at y = [0.0].
- Sampling: 1358 fan samples, 340 visibility-graph samples, quality `normal`. Run time 17.73 s.
- 0 of 79 elements are approximated by their bounding box (meshes, unions, cylinders, spheres).
- Assumed (not measured) profile values: `archetypes[0].can_fly`, `archetypes[0].chest_height`, `archetypes[0].eye_height`, `archetypes[0].height`, `archetypes[0].jump_height`, `archetypes[0].max_slope`, `archetypes[0].radius`, `archetypes[0].step_height`, `archetypes[0].walk_speed`, `archetypes[1].can_fly`, `archetypes[1].chest_height`, `archetypes[1].eye_height`, `archetypes[1].height`, `archetypes[1].jump_height`, `archetypes[1].max_slope`, `archetypes[1].radius`, `archetypes[1].step_height`, `archetypes[1].walk_speed`, `archetypes[2].chest_height`, `archetypes[2].eye_height`, `archetypes[2].height`, `archetypes[2].jump_height`, `archetypes[2].max_slope`, `archetypes[2].radius`.
- Result fingerprint: `12ae0a0be71ae06c` (identical inputs reproduce it).
