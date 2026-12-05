# Examples

Everything here was produced by the tools in this skill; `bash examples/regenerate.sh` (from the skill root)
rebuilds it. Bulky regenerable files (`analysis.json`, `report.html`, raw events) are left out to keep the install
small. Open the `.svg` files in a browser.

## Profiles (`profiles/`)

| File | Use |
|---|---|
| `hero_shooter_16p.json` | 16-player control mode with four archetypes: ranged, melee sprinter, flyer, blinker |
| `arena_tdm_12p.json` | 12-player team deathmatch, single archetype |
| `kart_racer_12p.json` | Kart with a calibratable vehicle model |
| `obby_default.json`, `simulator_hub.json` | Default avatar for obby and simulator work |

These are illustrations with user-style values. A real profile comes from the probe tools (SKILL.md, step 0).

## Layouts (`layouts/`)

Greybox layouts in the layout format (`schemas/layout.schema.json`) with their plans and elevations:
`hero_lanes`, `hero_hub`, `ffa_arena`, `kart_circuit`, `obby_course`, `simulator_hub` come from
`rld.py generate`; `arena_v1_exposed_spawn`, `arena_v2_fixed` and `kart_unsafe_jump` are test fixtures with a
planted defect (and its fix). Generated candidates are starting points: note that `hero_lanes` still carries
long-sightline findings in its audit - that is the design loop working, not a finished map.

## Reports (`reports/`)

| Folder | What it shows | Acceptance request it illustrates |
|---|---|---|
| `hero_shooter_candidates/` | `candidates.md`: six generated layouts audited, scored and ranked, one SVG each | "Design ... a hero shooter map for 16 players with melee, ranged and flying characters" |
| `hero_shooter_audit/` | Full audit of one candidate: findings with coordinates, per-archetype travel table, spawn table, all heatmaps | "Audit ... spawn camping, sightline imbalance and character-specific movement advantages" |
| `arena_v1_audit/`, `arena_v2_audit/` | The same arena before and after fixing an exposed spawn | - |
| `arena_v1_v2_compare/` | `compare.md` + before/after plans: metric deltas, resolved findings, fairness verdict | "Compare the current map against its previous version ..." |
| `kart_track_audit/` | Racing line coloured by speed, corners, braking and overtaking zones, checkpoints | "Design a racing track with meaningful drifting, overtaking ..." |
| `kart_unsafe_jump_audit/` | A jump whose slow arc falls short and whose fast arc overshoots into a wall, with the side profile | "... and safe jump landing zones" |
| `obby_audit/` | Jump-by-jump percent of reach, bands, checkpoint spacing | - |
| `telemetry_synthetic/` | Traffic / death / kill / combat / dwell heatmaps and avoided-area explanations from **synthetic bots** | "Analyze playtest telemetry and identify why players avoid certain areas" (pipeline shown on synthetic data) |
| `perf_census/` | Static census versus heuristic budgets | - |

What is not here: an example of the polish pass or of a real Studio audit. The Studio session that exercised those
tools is recorded in `tests/VALIDATION.md` (last section); its place was a scratch sandbox, so no map is shipped.
