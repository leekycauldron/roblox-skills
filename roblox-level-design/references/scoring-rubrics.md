# Scoring rubrics and metric definitions

Load when: you report a score, need the exact meaning of a metric or finding, or want to change weights or thresholds.
This file is the authority on what the tools compute. If another reference describes a metric differently, this is right.

## Contents
- What a score is and is not
- How scoring works
- Rubrics shipped
- Metric definitions (walkable maps, racing, obby, perf, telemetry, visual)
- Finding types and default thresholds
- Changing weights and thresholds
- Review checklist

## What a score is and is not

A score is a weighted summary of the measurements in an analysis file, on a 0-100 scale. It ranks candidates and
tracks versions of one map under one profile. It is a heuristic `[synthesis]`: the thresholds are starting points
chosen by this skill, not validated against retention, revenue or enjoyment. Never present it as a prediction.
Always show: coverage, unscored categories, and the range the score could take if the unscored weight came in at 0 or 100.

## How scoring works

`python scripts/rld.py score analysis.json [perf.json contrast.json ...] --rubric <genre> [--human scores.json] [--weight id=number]`

- A rubric (`templates/rubrics/<genre>.json`) is a list of categories with weights summing to 100.
- Each category has metrics with a rule: `good`/`bad` (linear between them, clamped 0-1) or `target: [lo, hi]` with a
  `tolerance` (1 inside the range, falling to 0 at `tolerance` outside it).
- A category's score is the mean of the metrics that have values. A category with no values is **unscored**.
- Categories flagged `human` take a reviewer's 0-4 score from `--human` (`{"navigation_clarity": 3, ...}`); visual
  ones also accept screenshot proxies from `rld.py contrast`.
- `critical_caps`: a critical finding of a listed type caps that category at 40.
- **Coverage** = weight of scored categories / total weight. Below `min_coverage` (0.7) the overall score is withheld
  and the report says why. With automated analysis alone, combat rubrics reach about 84% coverage; simulator,
  open-world, obby and social rubrics stay below 70% until human review scores are supplied - by design.
- Overall = weighted mean over scored categories only.

## Rubrics shipped

`competitive_shooter`, `hero_shooter`, `battlegrounds`, `racing`, `obby`, `simulator` (aliases `tycoon`, `incremental`),
`open_world` (alias `survival`), `social`, `minigame` (alias `generic`). Categories by genre:

| Rubric | Automated categories (weight) | Human categories (weight) |
|---|---|---|
| competitive_shooter | spawn safety 16, sightline balance 12, cover 10, route diversity 12, flow 10, objective fairness 12, accessibility 6, verticality 4, performance 2 | navigation 6, identity 4, composition 4, mobile 2 |
| hero_shooter | spawn 13, sightlines 10, cover 8, routes 10, **character fairness 16**, objective fairness 10, flow 8, accessibility 5, verticality 4, performance 2 | navigation 5, identity 4, composition 4, mobile 1 |
| battlegrounds | dynamic spawn safety 16, encounter frequency 14, cover variety 12, escape routes 12, boundaries 12, verticality 6, performance 6 | readability 10, identity 6, mobile 6 |
| racing | flow and overtaking 20, drift and lines 10, jump safety 14, checkpoints 14, shortcut balance 12, readability at speed 10, performance 4 | track readability 6, identity 5, mobile 5 |
| obby | difficulty curve 24, recovery 16, accessibility 14, performance 6 | obstacle readability 14, navigation 8, identity 8, mobile 10 |
| simulator | onboarding 18, travel friction 16, accessibility 14, performance 10 | progression visibility 16, navigation 10, identity 8, mobile 8 |
| open_world | accessibility 14, traversal 16, spatial variety 12, performance 16 | exploration 14, regional identity 12, wayfinding 10, mobile 6 |
| social | accessibility 20, gathering space 16, performance 12 | social affordances 18, identity 14, navigation 10, mobile 10 |
| minigame | spawn fairness 14, objective fairness 16, accessibility 16, flow 12, performance 8 | readability 14, identity 8, replayability 6, mobile 6 |

## Metric definitions - walkable maps (`rld.py analyze`)

Sampling: a navigation grid of standable cells (default 2 studs; 3 in `fast`), several cells per column so stacked
floors stay separate. "Playable" = reachable on foot from a spawn by at least one archetype. Fan samples and
visibility-graph samples are thinned subsets (counts are in the report). The first archetype is the base archetype.

| Key | Meaning | Method |
|---|---|---|
| `sight.longest` | Longest eye-to-body line between two playable samples (studs) | visibility graph |
| `sight.share_short/mid/long/over_long` | Share of mutually visible sample pairs by distance band (`combat.short_range`, `mid_range`, `long_range`) | visibility graph |
| `sight.close_quarters_area_share` | Share of samples whose mean horizontal view distance <= short range | ray fan |
| `sight.open_area_share` | Share of samples with some view >= long range | ray fan |
| `sight.exposure_median`, `_p90` | Exposure = share of samples that can see a position; median and 90th percentile | visibility graph |
| `sight.over_limit_sightlines` | Distinct sightlines longer than `combat.max_sightline` | visibility graph |
| `sight.dominant_positions` | Elevated positions seeing >= 30% of samples from >= 5 studs above them, with no equal-height line onto them | heuristic |
| `sight.indoor_area_share` | Share of samples with less than 14 studs of headroom (refuge from flyers) | ray |
| `trav.contact_seconds` | Earliest time both teams can occupy the same cell (min over cells of max of the two team travel times). Only computed with two or more teams; empty in free-for-all | nav-estimate |
| `trav.spawn_to_objective_mean/max` | Base-archetype time from the nearest spawn of each group to each objective, shop, pickup or poi | nav-estimate |
| `trav.asymmetry_max` | Largest relative difference between teams' times to a neutral objective, (max-min)/min | nav-estimate |
| `trav.routes_min` | 1 + number of alternative routes (found by blocking a band around the best route) for the worst key pair | nav-estimate |
| `trav.flank_ratio_mean` | Mean of (best alternative time / best time). 1.0 = equal flank; large = flank is a long detour | nav-estimate |
| `trav.mobility_best_ratio` | Smallest (archetype time / base archetype time) over key pairs. **Lower = bigger mobility advantage** | nav-estimate |
| `trav.mobility_shortcuts`, `trav.unequal` | Counts of the corresponding findings | - |
| `space.walkable_area`, `space.levels` | Playable area (sq studs); number of floor levels (peaks of the height histogram) | nav |
| `space.cover_density` | Share of playable cells within 8 walking studs of sight-blocking cover | ray + flood |
| `space.max_cover_distance` | Farthest any playable cell is from cover (walking studs) | ray + flood |
| `space.corridor_share`, `space.open_share` | Share of cells whose passage width is <= 14 studs / >= 40 studs | nav |
| `space.regions`, `space.loops` | Rooms+corridors in the connectivity graph; independent loops (edges - nodes + components) | nav |
| `space.route_diversity_min` | Fewest edge-disjoint region-graph paths between any two spawn groups | graph |
| `space.dead_ends`, `space.chokepoints(_major)`, `space.exposed_crossings` | Counts of findings | - |
| `space.off_route_share` | Share of cells more than 6 cells from every key route | nav |
| `access.reachable_share` | Playable cells / all standable cells (tops of props lower it; read with the findings) | nav |
| `access.unreachable_markers`, `access.traps`, `collision.issues` | Counts of findings | - |
| `spawn.count`, `spawn.critical`, `spawn.exposed` | Number of spawn markers; number of critical `exposed_spawn` / `spawn_sees_spawn` findings; number of `exposed_spawn` findings | - |
| `spawn.visible_share_max/mean` | Share of samples with a line onto a spawn (enemy-reachable samples in team modes) | ray |
| `spawn.enemy_los_seconds_min` | Soonest an enemy leaving their spawn can stand somewhere with a line onto this spawn | ray + nav |
| `spawn.enemy_reach_seconds_min` | Soonest an enemy can physically reach the spawn | nav |
| `spawn.exits_min` | Fewest exit directions 24 walking studs out (wide open frontiers count as several) | nav |
| `spawn.p_any_safe` | Free-for-all / dynamic spawns: share of 300 random enemy placements in which at least one spawn is unseen and >= 30 studs from every enemy (seeded). Enemies default to `players.typical - 1` | Monte-Carlo, heuristic |

Passage width = (2 x local thickness - 1) x cell + 1.8 x radius, accurate to about one cell. Travel times use walk or
sprint speed, jump, drop and gap-jump edges per archetype, dashes across gaps, a coarse 3D lattice for flyers, and at
most one teleport or grapple per route. They are kinematic estimates, not Humanoid simulation.

## Metric definitions - racing (`rld.py racing`)

Point-mass model: corner speed = sqrt(lateral_accel / curvature), limited by accel and brake along the lap.

| Key | Meaning |
|---|---|
| `track.length`, `track.lap_seconds_centerline`, `track.lap_seconds_racing_line` | Centreline length; lap time on the centreline and on the relaxed minimum-curvature line |
| `track.corners`, `track.hairpins`, `track.longest_straight`, `track.full_throttle_share` | Corners of >= 12 degrees; those >= 150 degrees; longest run under 1/400 curvature; share of distance at >= 97% top speed |
| `track.min_width_ratio` | Narrowest width / vehicle width |
| `track.overtaking_zones` | Braking zones with a speed drop >= 25% of top speed, >= 1.5 s of flat-out running before them, and width >= 2.5 vehicles |
| `track.drift_corners` | Corners >= 60 degrees lasting >= 0.8 s at corner speed |
| `track.jumps_unsafe` | Jumps whose slow (55%) or fast arc lands off the track, short of or past the landing zone, on a non-driving surface, with less clear road than speed x reaction time, harder than a 24-stud fall, or from a ramp over 30 degrees |
| `track.checkpoint_issues`, `track.max_checkpoint_gap_seconds` | Order, off-track, narrower-than-track, gap > 12 s findings; longest gap at racing speed |
| `track.shortcuts`, `track.shortcuts_unprotected` | Places where a cut of <= 1.5 track widths with clear ground skips >= 80 studs and saves >= 2 s; unprotected = no checkpoint in the skipped section |
| `track.blind_sections` | Samples where the visible track ahead is shorter than speed x reaction time |

## Metric definitions - other tools

| Key | Meaning |
|---|---|
| `obby.max_percent`, `obby.mean_percent` | Edge-to-edge gap as a percentage of kinematic reach at that rise |
| `obby.impossible`, `obby.dead_zone`, `obby.spikes` | Jumps beyond reach; jumps at 100-130% (look makeable, are not); steps of > 35 points |
| `obby.ramp_points` | Mean percent of the last third minus the first third |
| `obby.checkpoint_gap_max_seconds`, `obby.clean_run_seconds` | No-mistake traversal estimates |
| `perf.<item>` | Census counts: `baseparts`, `triangles_est`, `unique_mesh_material`, `lights`, `shadow_lights`, `particle_emitters`, `semi_transparent`, `unanchored`, `precise_collision`, `textures_large` (not measurable from scripts: stays empty) |
| `perf.over_budget`, `perf.clutter_windows` | Items over the heuristic budget; 64-stud windows with more than 1 small decor prop per 40 sq studs |
| `visual.rms_contrast`, `visual.edge_density`, `visual.character_contrast_min`, `visual.dark_share`, `visual.flat_regions` | Screenshot proxies from `rld.py contrast` |
| `telemetry.used_area_share`, `telemetry.spawn_death_share` | Share of playable cells with traffic; share of deaths within 5 s of spawning |

## Finding types and default thresholds

| Type | Raised when (defaults) | Severity |
|---|---|---|
| `long_sightline` | visible pair longer than `combat.max_sightline` | minor; major above 1.25x |
| `exposed_area` | cluster with exposure >= 0.45 and almost no nearby cover | minor |
| `dominant_position` | see `sight.dominant_positions` | major, minor if contested |
| `exposed_spawn` | team modes: visible share >= 12%, or enemy line of sight within 6 s, or an elevated overlook; free-for-all: share >= 30% | critical at >= 25% (team), else major/minor |
| `spawn_sees_spawn` | team modes: direct line between enemy spawns | critical |
| `spawn_rush`, `instant_contact` | enemy reaches a spawn in < 6 s; teams can meet before protection + 1.5 s | major |
| `spawn_single_exit` | one exit direction within 24 studs | major (team) |
| `dynamic_spawn_unsafe`, `spawn_count`, `spawn_clustering` | `spawn.p_any_safe` < 0.9; fewer spawns than players; many spawns within 16 studs | major/minor |
| `chokepoint` | passage <= 8 studs on a key route that is the only connection, or whose blocking costs >= 25% extra time | major if sole and <= 6 studs |
| `dead_end` | single-entrance region >= 20 studs deep without a spawn | minor; info if it holds an objective, pickup or shop |
| `exposed_crossing` | cluster >= 24 walking studs from cover | minor; major on a key route at >= 42 |
| `unequal_traversal` | teams differ by > 10% and > 1 s to a neutral objective | major above 20% |
| `mobility_shortcut` | archetype <= 60% of base time, saves >= 3 s, beyond plain speed difference | major to spawns/objectives |
| `archetype_blocked`, `unreachable_marker` | a marker that the base archetype (or an archetype) cannot reach | major / critical |
| `inaccessible_region`, `player_trap`, `floor_gap` | unreachable real floor >= 6 cells; reachable area with no way back; 1-2 cell hole between level floor pieces | minor / major / minor |
| `collision_walkthrough`, `collision_invisible` | large solid-looking part with collision off; large invisible collider not tagged boundary | major |
| `spawn_off_nav` | a spawn marker is not over standable ground | critical |
| `narrow_track` | width below 3 vehicle widths | minor; major below 2 |
| `no_overtaking`, `few_drift_corners` | zero overtaking zones; fewer than 2 drift corners when `vehicle.drift` is true | major / minor |
| `unsafe_jump` | any problem listed under `track.jumps_unsafe` | major |
| `checkpoint_order`, `checkpoint_off_track`, `checkpoint_narrow`, `checkpoint_gap`, `checkpoint_missing`, `checkpoint_facing` | indices against track direction; more than half-width + 4 studs from the centreline; gate narrower than the track; more than 12 s apart; no checkpoints at all; turned 45-135 degrees from the track | critical / major / major / minor / major / info |
| `track_shortcut`, `blind_section` | see `track.shortcuts`, `track.blind_sections` | major if unprotected, else minor / minor |
| `obby_impossible_jump`, `obby_dead_zone_jump` | gap beyond reach; gap at 100-130% of reach | critical |
| `obby_precision_stack`, `obby_difficulty_spike`, `obby_flat_difficulty`, `obby_checkpoint_gap`, `obby_checkpoint_close` | over 90% onto a landing under 3 player widths; +35 points in one step; ramp under 5 points; over 45 s of clean play between checkpoints; under 10 s | minor / minor / minor / major / info |
| `perf_*`, `clutter`, `perf_streaming` | census item over its heuristic budget (major above 1.5x); small decor density over the limit in a 64-stud window; streaming off on a map above half the part budget | minor-major |
| `telemetry_spawn_deaths`, `telemetry_checkpoint_wall`, `telemetry_archetype_gap` | over 15% of deaths within 5 s of spawning (5+ deaths); a checkpoint failing over 50% of 10+ attempts; K/D spread above 2x between archetypes with 10+ deaths | major / major / minor |

Combat-only types are raised only for combat genres (`competitive_shooter`, `hero_shooter`, `battlegrounds`,
`minigame`, `survival`); pass options `{"combat": true}` to force them.

## Changing weights and thresholds

- Per run: `--weight category_id=number`. Per project: copy a rubric, edit, `--rubric path/to/file.json`.
- Finding thresholds: profile `combat.*` and `respawn.protection_seconds`; `analyze --options file.json` with
  `{"spatial": {"choke_width": 8, "corridor_width": 14, "dead_end_depth": 20, "open_crossing": 24},
  "spawns": {"camp_seconds": 6, "exit_distance": 24, "threat_range": 250, "trials": 300, "seed": 1337, "enemies": 7}}`
  (`enemies` defaults to `players.typical - 1`; `threat_range` to `combat.max_sightline`).
- Rubric rules that may not fit your game - change the weight or the rule rather than the map: `racing` scores
  `track.drift_corners` even for vehicles without drift (`--weight skill_expression=0`); `competitive_shooter` counts
  every `exposed_crossing`, including coverless cross lanes you chose on purpose; `battlegrounds` expects cover
  density 0.25-0.7 and an absolute `spawn.count` of 16, which under-rates deliberately bare arenas and small lobbies.
- `rld.py obby` and the spawn / fairness analysis use the first archetype in the profile only.
- Perf budgets: `perf --budgets file.json` or `--target desktop`. Replace the defaults with numbers measured on your
  baseline device.
- Record every non-default threshold in the report so later versions are compared like for like.

## Review checklist
- [ ] The score is shown with coverage, unscored categories and the disclaimer.
- [ ] No overall score is quoted when coverage is under 70%.
- [ ] Human categories were scored by a person who looked at the map, or left unscored.
- [ ] Versions being compared used the same profile, rubric, quality and thresholds.
- [ ] Metric meanings quoted in the report match this file (direction of `trav.mobility_best_ratio` in particular).
- [ ] Thresholds changed from defaults are listed.
- [ ] No claim links the score to retention, revenue or enjoyment.
