# Performance census

Static complexity estimate. No frame rate, memory or device claim is made; measure in Studio (MicroProfiler, Developer Console) or on device. Census source: layout (offline, partial).

## Findings
No findings at the configured thresholds.


## Census vs heuristic budget (mobile-first)

| Item | Value | Budget | Ratio | Status |
|---|---|---|---|---|
| baseparts | 79 | 20000 | 0.0 | ok |
| triangles_est | 940 | 500000 | 0.0 | ok |
| unique_mesh_material | 2 | 400 | 0.01 | ok |
| lights | 0 | 64 | 0.0 | ok |
| shadow_lights | 0 | 8 | 0.0 | ok |
| particle_emitters | 0 | 40 | 0.0 | ok |
| semi_transparent | 0 | 300 | 0.0 | ok |
| unanchored | 0 | 100 | 0.0 | ok |
| precise_collision | 0 | 20 | 0.0 | ok |
| textures_large | 0 | 10 | 0.0 | ok |

## Metrics

| Metric | Value |
|---|---|
| perf.baseparts | 79 |
| perf.clutter_windows | 0 |
| perf.lights | 0 |
| perf.measured_items | 10 |
| perf.over_budget | 0 |
| perf.particle_emitters | 0 |
| perf.precise_collision | 0 |
| perf.semi_transparent | 0 |
| perf.shadow_lights | 0 |
| perf.textures_large | 0 |
| perf.triangles_est | 940 |
| perf.unanchored | 0 |
| perf.unique_mesh_material | 2 |

## Figures

- [perf_hotspots.svg](perf_hotspots.svg) - Instance density hotspots.
