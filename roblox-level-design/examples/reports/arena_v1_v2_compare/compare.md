# Map comparison: arena_exposed_spawn -> arena_control


**Competitive fairness: improved.** Geometric and travel-time measurements only. Confirm with mirrored-side playtests (win rate by side, first-contact position).

- Metrics improved: 15, regressed: 0
- Findings resolved: 11 (6 serious), new: 0 (0 serious)
- Rubric score: 60.8 -> 96.1 (heuristic; coverage 82% / 82%)

## Metric changes

| Metric | Before | After | Delta | Verdict |
|---|---|---|---|---|
| sight.close_quarters_area_share | 0.494 | 0.704 | +0.21 | changed |
| sight.exposure_median | 0.145 | 0.101 | -0.044 | improved |
| sight.exposure_p90 | 0.278 | 0.178 | -0.1 | improved |
| sight.longest | 183.5 | 135.4 | -48.1 | improved |
| sight.mean_of_mean | 26.8 | 22.2 | -4.6 | changed |
| sight.open_area_share | 0.17 | 0.0 | -0.17 | changed |
| sight.over_limit_sightlines | 8 | 0 | -8 | improved |
| sight.share_long | 0.163 | 0.088 | -0.075 | changed |
| sight.share_mid | 0.475 | 0.451 | -0.024 | changed |
| sight.share_over_long | 0.008 | 0.0 | -0.008 | improved |
| sight.share_short | 0.353 | 0.461 | +0.108 | changed |
| space.corridor_share | 0.308 | 0.359 | +0.051 | changed |
| space.cover_density | 0.893 | 0.953 | +0.06 | changed (within target) |
| space.max_cover_distance | 18.1 | 12.5 | -5.6 | improved |
| space.off_route_share | 0.173 | 0.096 | -0.077 | improved |
| space.regions | 64 | 71 | +7 | changed |
| spawn.critical | 3 | 0 | -3 | improved |
| spawn.enemy_los_seconds_min | 3.37 | 11.74 | +8.37 | improved |
| spawn.enemy_reach_seconds_min | 11.89 | 14.03 | +2.14 | improved |
| spawn.exposed | 3 | 0 | -3 | improved |
| spawn.visible_share_max | 0.272 | 0.056 | -0.216 | improved |
| spawn.visible_share_mean | 0.143 | 0.045 | -0.098 | improved |
| trav.asymmetry_max | 0.437 | 0.0 | -0.437 | improved |
| trav.contact_seconds | 5.9 | 7.14 | +1.24 | changed (within target) |
| trav.flank_ratio_mean | 1.16 | 1.24 | +0.08 | changed (within target) |
| trav.spawn_to_objective_mean | 6.02 | 7.1 | +1.08 | changed |
| trav.unequal | 2 | 0 | -2 | improved |

## Resolved findings
- [critical] Spawn 'spawn_8' is exposed: visible from 23% of sampled positions; an enemy can have a line on it 5.0 s after spawning at [-71.0, 0.0, -9.0]
- [critical] Spawn 'spawn_9' is exposed: visible from 27% of sampled positions; an enemy can have a line on it 4.4 s after spawning at [-71.0, 0.0, -1.0]
- [critical] Spawn 'spawn_10' is exposed: visible from 24% of sampled positions; an enemy can have a line on it 3.4 s after spawning at [-71.0, 0.0, 7.0]
- [major] Unbroken 184-stud sightline (limit 140) at [75.0, 0.0, -47.0]
- [major] Teams reach objective:obj_n 2.2 s apart (A 4.9 s, B 7.1 s) at [0.0, 0.5, -30.0]
- [major] Teams reach objective:obj_s 2.2 s apart (A 4.9 s, B 7.1 s) at [0.0, 0.5, 30.0]
- [minor] Unbroken 157-stud sightline (limit 140) at [-97.0, 0.0, -15.0]
- [minor] Unbroken 162-stud sightline (limit 140) at [-97.0, 0.0, 17.0]
- [minor] Unbroken 145-stud sightline (limit 140) at [-97.0, 0.0, 33.0]
- [minor] Unbroken 157-stud sightline (limit 140) at [-81.0, 0.0, 9.0]
- [minor] Unbroken 173-stud sightline (limit 140) at [75.0, 0.0, 45.0]

## Figures

- [compare_before.svg](compare_before.svg) - Before plan; findings resolved by the change.
- [compare_after.svg](compare_after.svg) - After plan; findings new after the change.
