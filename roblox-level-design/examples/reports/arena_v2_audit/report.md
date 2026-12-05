# Map audit: arena_control

**0 findings** (none). Profile: arena-tdm-12p (competitive_shooter), 12 players max. Geometry source: `offline-obb-raycast`.

> Geometric visibility is not weapon effectiveness or player behaviour. Travel times are kinematic estimates. Automated checks do not predict enjoyment: human multiplayer playtests remain required.

## Score
**96 / 100** (heuristic; weighted mean over the 82% of rubric weight that has evidence; range if unscored categories were 0 or 100: 78.8-96.8).

| Category | Weight | Score | Evidence |
|---|---|---|---|
| Spawn safety | 16 | 99 | measured, 4/4 metrics |
| Sightline balance | 12 | 100 | measured, 4/4 metrics |
| Cover distribution | 10 | 100 | measured, 3/3 metrics |
| Route diversity | 12 | 75 | measured, 4/4 metrics |
| Gameplay flow | 10 | 100 | measured, 3/3 metrics |
| Objective fairness | 12 | 100 | measured, 2/2 metrics |
| Combat accessibility | 6 | 99 | measured, 4/4 metrics |
| Verticality | 4 | 100 | measured, 1/1 metrics |
| Navigation clarity | 6 | - | no evidence (needs human review scores via --human) |
| Environmental identity | 4 | - | no evidence (needs human review scores via --human) |
| Visual composition | 4 | - | no evidence (needs human review scores via --human) |
| Mobile accessibility | 2 | - | no evidence (needs human review scores via --human) |
| Performance (static) | 2 | - | no evidence (needs the relevant analysis section) |

_Heuristic rubric score from geometric and static measurements. Not a prediction of retention, revenue or player enjoyment. Categories without evidence are excluded and listed; human playtests remain required._

## Findings
No findings at the configured thresholds.

## Travel times (estimates)

| From | To | Archetype | Seconds | Via | Alternatives (s) |
|---|---|---|---|---|---|
| spawn:A | objective:obj_n | soldier | 7.1 | ground | 8.96 |
| spawn:A | objective:obj_s | soldier | 7.1 | ground | 9.59, 10.74 |
| spawn:A | spawn:B | soldier | 14.16 | ground | 15.32, 16.28 |
| spawn:B | objective:obj_n | soldier | 7.1 | ground | 9.16 |
| spawn:B | objective:obj_s | soldier | 7.1 | ground | 9.64, 10.79 |
| spawn:B | spawn:A | soldier | 14.16 | ground | 15.32, 16.28 |

Earliest possible team contact: **7.1 s** at `[-1.0, 0.0, -31.0]`.

## Spawns

| Spawn | Team | Seen from (share) | Enemy LOS in (s) | Enemy reach (s) | Exits | Elevated overlooks |
|---|---|---|---|---|---|---|
| spawn_11 | A | 0.056 | 11.74 | 14.03 | 3 | 0 |
| spawn_12 | A | 0.047 | 12.74 | 14.53 | 2 | 0 |
| spawn_13 | A | 0.047 | 12.74 | 14.28 | 3 | 0 |
| spawn_19 | B | 0.045 | 11.76 | 14.03 | 3 | 0 |
| spawn_20 | B | 0.036 | 12.97 | 14.53 | 2 | 0 |
| spawn_21 | B | 0.039 | 12.69 | 14.28 | 3 | 0 |

## Metrics

| Metric | Value |
|---|---|
| access.reachable_share | 0.976 |
| access.traps | 0 |
| access.unreachable_markers | 0 |
| collision.issues | 0 |
| sight.close_quarters_area_share | 0.704 |
| sight.dominant_positions | 0 |
| sight.exposure_median | 0.101 |
| sight.exposure_p90 | 0.178 |
| sight.indoor_area_share | 0.0 |
| sight.longest | 135.4 |
| sight.mean_of_mean | 22.2 |
| sight.open_area_share | 0.0 |
| sight.over_limit_sightlines | 0 |
| sight.share_long | 0.088 |
| sight.share_mid | 0.451 |
| sight.share_over_long | 0.0 |
| sight.share_short | 0.461 |
| space.chokepoints | 0 |
| space.chokepoints_major | 0 |
| space.corridor_share | 0.359 |
| space.cover_density | 0.953 |
| space.dead_ends | 0 |
| space.exposed_crossings | 0 |
| space.levels | 2 |
| space.loops | 42 |
| space.max_cover_distance | 12.5 |
| space.no_cover | False |
| space.off_route_share | 0.096 |
| space.open_share | 0.0 |
| space.regions | 71 |
| space.route_diversity_min | 2 |
| space.walkable_area | 16160.0 |
| spawn.count | 6 |
| spawn.critical | 0 |
| spawn.enemy_los_seconds_min | 11.74 |
| spawn.enemy_reach_seconds_min | 14.03 |
| spawn.exits_min | 2 |
| spawn.exposed | 0 |
| spawn.p_any_safe | None |
| spawn.visible_share_max | 0.056 |
| spawn.visible_share_mean | 0.045 |
| trav.asymmetry_max | 0.0 |
| trav.contact_seconds | 7.14 |
| trav.flank_ratio_mean | 1.24 |
| trav.mobility_best_ratio | None |
| trav.mobility_shortcuts | 0 |
| trav.routes_min | 2 |
| trav.spawn_to_objective_max | 7.1 |
| trav.spawn_to_objective_mean | 7.1 |
| trav.unequal | 0 |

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

- Nav grid: 4140 cells of 2.0 studs; 4040 playable (reachable from spawns); 2 floor level(s) at y = [0.0, 4.0].
- Sampling: 1010 fan samples, 337 visibility-graph samples, quality `normal`. Run time 3.23 s.
- 0 of 68 elements are approximated by their bounding box (meshes, unions, cylinders, spheres).
- Assumed (not measured) profile values: `archetypes[0].can_fly`, `archetypes[0].chest_height`, `archetypes[0].eye_height`, `archetypes[0].height`, `archetypes[0].jump_height`, `archetypes[0].max_slope`, `archetypes[0].radius`, `archetypes[0].step_height`, `archetypes[0].walk_speed`.
- Result fingerprint: `0b2c3e5339a44312` (identical inputs reproduce it).
