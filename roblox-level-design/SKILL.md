---
name: roblox-level-design
description: "Design, build, audit, polish and optimize Roblox maps with measured evidence. Use for any Roblox level, map, arena, track, obby, lobby, simulator zone or open world - designing a layout from a game concept, greyboxing or building it in Roblox Studio through the Studio MCP, auditing an existing map for spawn camping, sightlines, cover, chokepoints, traversal fairness, character or mobility advantages, racing jumps, checkpoints and shortcuts, performance cost, polishing a greybox into a readable art pass, analysing playtest telemetry and heatmaps, or comparing two map versions. Also for spawning and joins: spawn points, teleporting players on spawn, StreamingEnabled spawn safety, and \"the avatar takes forever to load / I see under the map / never loads\" at join (install modules/join)."
license: MIT
metadata:
  version: "1.1.0"
  short-description: "Design, build, audit, polish and optimize Roblox maps with measured evidence"
---

# Roblox Level Design

Python 3.9+ standard library for all offline tools (Pillow only for the optional screenshot contrast check). Roblox Studio with the Studio MCP server for building, engine-raycast audits and Play-mode probes; without Studio the skill still designs, generates and audits exported or planned geometry offline.

One skill for the whole life of a Roblox map: understand the game, design layouts, build them in Studio,
audit them with real measurements, polish them, and improve them from playtest data. It ships executable
tools; use them. Do not answer a level-design request with generic advice when a tool can measure the thing.

All paths below are relative to this skill's folder. Run the CLI as `python scripts/rld.py <command>`
(`--help` on any command). It needs only the Python standard library.

## Core stance (keep this after context compaction)

1. **Measure before you design or judge.** Fill a game profile from the real game (code, Studio settings,
   Play-mode probe). Every size in a layout derives from it. Never impose generic map dimensions.
2. **Label every number** with how it was obtained: `measured`, `user`, `assumed` for inputs; for results
   `engine-raycast`, `offline-obb-raycast`, `nav-estimate`, `pathfinding-service`, `play-measured`,
   `telemetry`, `static-census`, `track-model`, `heuristic`. Reports do this automatically; keep it in prose.
3. **Read-only by default.** Auditing never modifies a place. Tools whose description starts with `WRITES`
   need the user's go-ahead for that place; say what will be created and how to undo it first.
4. **Topology follows the game.** Three lanes is one option among several. Generate several candidates,
   audit them, and recommend with stated trade-offs.
5. **Greybox, audit, iterate, then art.** The art pass never changes collision; the polish tool proves it.
6. **Small targeted changes.** Fix the finding, re-audit, compare, check regressions. No speculative rebuilds.
7. **Never claim what was not done.** No invented FPS, device, retention or fun claims. A heuristic score
   is not a prediction. If a tool did not run, say so. Human multiplayer playtests remain necessary.
8. **Clean up.** Debug geometry lives in `Workspace.__RLD_Debug` (never saved, excluded from analysis);
   remove it and any telemetry opt-in when finished.
9. Never publish, delete existing maps, touch unrelated systems, enable persistent telemetry, or install
   dependencies without explicit authorization.

## Every game: joins and spawning (install once, in the foundation)

Every new game ships `modules/join/JoinGuard.luau` (server, `JoinGuard.start()` from the entry point) and
`modules/join/JoinCover.client.luau` (ReplicatedFirst). Every spawn-time move of a character (plot, pad, lobby,
checkpoint, respawn) goes through `JoinGuard.teleport(player, character, cframe)`, never a bare `PivotTo`. Without
them players see under the map for a long time at join, sometimes forever, on live servers only (Studio joins are
instant, so playtests never show it). Why and how: `references/joins-and-spawning.md`.

## Pick the mode

Decide from the request; combine modes when the request spans them (e.g. "design and build" = DESIGN then BUILD
then AUDIT). Read the workflow file for the mode before acting, and only the references it routes you to.

| Mode | The user wants | Workflow | Changes the place? |
|---|---|---|---|
| DESIGN | A new map from a concept, mechanics or constraints | `workflows/design.md` | No (files only) |
| BUILD | A greybox or map constructed in Studio | `workflows/build.md` | Yes - needs authorization |
| AUDIT | Problems found in an existing map, with evidence | `workflows/audit.md` | No |
| POLISH | A greybox turned into a distinctive, readable environment | `workflows/polish.md` | Yes - needs authorization |
| OPTIMIZE | Telemetry analysed, fixes applied, versions compared | `workflows/optimize.md` | Only approved fixes |

Typical requests: "design and build a 16-player hero shooter map" -> DESIGN + BUILD + AUDIT. "Audit for spawn
camping, do not modify anything" -> AUDIT only, export + offline + engine checks, no write tools. "Design a racing
track" -> DESIGN with the `circuit` path and `rld.py racing`. "Polish this greybox into a futuristic city" ->
POLISH. "Why do players avoid areas?" -> OPTIMIZE (`telemetry explain`). "Did the change improve fairness?" ->
OPTIMIZE (`compare`).

## Step 0 for every mode: the game profile

`python scripts/rld.py profile-init --genre <genre> --out profile.json`, then replace assumed values:

- In Studio, run the `probe` tool (read-only): Workspace/StarterPlayer/Lighting settings, teams, tags, and a
  `profile_fragment` with `measured` provenance. Search scripts (`script_grep`) for `WalkSpeed`, `JumpPower`,
  `JumpHeight`, sprint, dash, fly, teleport, grapple, weapon range and respawn code; they often override settings.
- In Play mode, `playtest_probe` measures the real rig: height, width, speed, jump apex, running-jump reach.
- Ask the user only for what cannot be measured (audience, modes, intended feel, ranges not in code).
- One archetype per movement or combat kit (melee, ranged, flyer, dasher, vehicle). Schema:
  `schemas/game-profile.schema.json`; template with examples: `templates/game-profile.template.json`.
- `python scripts/rld.py profile-check profile.json` lists what is still assumed. State those assumptions in
  the deliverable. The built-in default is the usual default place (JumpPower 50, apex about 6.4 studs); games that use JumpHeight 7.2 or custom controllers differ, so probe it.

## Offline tools (`python scripts/rld.py ...`)

| Command | Use |
|---|---|
| `metrics --profile p.json` | Door, cover, wall, gap, lane and track dimensions derived from the profile |
| `candidates --profile p.json --out dir` | Generate several layouts, audit, score and rank them |
| `generate <template> --profile p.json --out layout.json` | One greybox layout: `lanes`, `arena_ffa`, `hub_spoke`, `circuit`, `obby_linear`, `sim_hub`, `open_world` |
| `plan layout.json --out dir` | Annotated top-down plan and elevations (no analysis) |
| `analyze layout.json --profile p.json --out dir` | Full audit: sightlines, exposure, spawns, traversal per archetype, cover, chokepoints, dead ends, access, traps; `analysis.json`, `report.md/html`, SVG heatmaps |
| `racing layout.json --profile p.json --out dir` | Track audit: curvature, speed, racing line, overtaking, drift corners, jumps, checkpoints, shortcuts |
| `obby course.json --profile p.json --out dir` | Jump sequence vs the jump envelope of the first archetype: percent of reach, bands, checkpoints |
| `perf census.json --out dir` | Static complexity census vs heuristic budgets and clutter hotspots (not FPS) |
| `telemetry heatmap/summary/explain/all events --layout --analysis --out dir` | Traffic, death, combat, dwell heatmaps; per-archetype tables; why areas are avoided |
| `simulate layout.json --profile p.json --out events.jsonl` | Synthetic route-following bots (pipeline testing only) |
| `score results... --rubric <genre>` | Evidence-gated rubric score (withheld below 70% evidence coverage) |
| `compare before.json after.json --out dir` | Metric deltas, resolved and new findings, regressions, fairness verdict |
| `contrast shot.png --pair x,y,w,h:x,y,w,h` | Screenshot readability proxies (needs Pillow) |
| `luau <tool> --set k=v --out f.luau` / `luau --list` | Bundle a Studio tool with its config |
| `bridge --dir out/` | Localhost helper: serves the Studio tools and saves their results as files |
| `ingest files... --out result.json` | Merge saved Studio tool output (whole or chunked) |
| `engine-report result.json --layout l.json --out dir` | Figures and tables from a Studio tool result |
| `debug-config analysis.json --out cfg.json [--verify]` | Config for the debug overlay, or segments to re-verify with engine rays |
| `selftest` | Run the skill's automated tests |

The layout JSON (`schemas/layout.schema.json`) is one format for planned layouts, build input, geometry exported
from Studio and test fixtures. Analysis output: `schemas/analysis.schema.json`.

## Studio tools (Luau, run through the Studio MCP)

First discover what the session offers: `list_roblox_studios` (pick the instance by name; confirm with the user
before modifying), then use the actual tools present - typically `execute_luau`, `search_game_tree`,
`inspect_instance`, `script_grep`/`script_read`, `screen_capture`, `start_stop_play`, `character_navigation`,
`get_console_output`. Do not assume a tool exists; if `execute_luau` is missing, work offline and say so.
Also call `list_roblox_skills` and load a Roblox skill when the work enters its area (profiling, device simulator).

`python scripts/rld.py luau --list` shows every tool with a READ-ONLY / WRITES / PLAY MODE label:

| Tool | Label | Purpose |
|---|---|---|
| `probe` | read-only | Session capabilities and measured game settings |
| `export` | read-only | Geometry + markers -> layout JSON for `analyze` |
| `sightlines` | read-only | Engine-raycast sightline, exposure and spawn audit |
| `verify` | read-only | Re-test offline findings with real rays (confirm or refute) |
| `pathfinding` | read-only | PathfindingService route lengths and times |
| `boundary_check` | read-only | Escapes from the intended bounds, void edges |
| `perf_census` | read-only | Static complexity census for `perf` |
| `playtest_probe` | Play mode | Real character size, speed, jump, reach, timed legs |
| `telemetry_dump` | Play mode | Pull recorded playtest events |
| `build_layout` | WRITES | Batched, undoable greybox build from a layout |
| `make_kit` | WRITES | Modular greybox kit for `prefab` elements |
| `polish_pass` | WRITES | Theme, trims, landmark lights, lighting preset; collision-preserving |
| `debug_draw` | WRITES (temporary) | Findings, sightlines, routes in the viewport |
| `install_recorder` | WRITES | Opt-in in-memory playtest telemetry |
| `cleanup` | WRITES (own output only) | Remove debug geometry, polish output, a generated build |

**Running a tool.** Three ways, cheapest first; details and fallbacks in `workflows/build.md`:

1. *Bridge* (if `probe` reports `loadstring` true and localhost HTTP works): `python scripts/rld.py bridge --dir out/`
   prints a 4-line bootstrap. Paste it into `execute_luau`; the tool is fetched from localhost and its result is
   saved to `out/` as a file. Nothing large passes through the conversation.
2. *Bundle once, recall after*: `rld.py luau <tool> --set ... --out f.luau`, pass the file contents as `code`.
   The tool registers itself in `shared`, so later runs (other config, next page) use `rld.py luau <tool> --recall`.
3. *Paged return*: large results come back as `{"rld":"chunk","page":k,"pages":n,...}`. Save each page's text
   to a file, re-run with `page=<k>`, then `rld.py ingest`.

Map convention used by build, export and audits: `Workspace/<Parent>/<MapName>/{Gameplay, Decor, Markers, Boundary}`,
CollectionService tags `MapSpawn`, `MapObjective`, `MapCheckpoint`, `MapPickup`, `MapLandmark`, `MapShop`, `MapPOI`,
`MapJump`, `MapTeleporter`, `MapCover`, `MapBoundary`, `MapDecor`, `MapKill`, attributes `RLD_Kind`, `Team`, `Index`.
Existing maps do not need the convention: `export` also discovers geometry by class, size and name, and accepts
`kind_tags` / `marker_tags` config to map a project's own tags.

## Reading results

- Start with `report.md` (or `report.html`): findings sorted by severity, each with exact coordinates, evidence
  numbers, method, a recommended fix and a **false-positive check**. Run that check before reporting a finding as
  a defect; offline geometry approximates meshes, unions and terrain by bounding boxes (the report says how many).
- Confirm offline sightline and spawn findings with `verify` (engine rays) when Studio is available.
- Geometric visibility is not weapon effectiveness; travel time is a kinematic estimate; neither is behaviour.
- Scores: `references/scoring-rubrics.md`. Present a score with its coverage and unscored categories, never alone.
- Genre gating: for non-combat genres, combat findings are suppressed and listed in the report notes.

## References (load only the rows you need)

| Need | File |
|---|---|
| Principles, scale, topology choice, pacing | `references/design-fundamentals.md` |
| Arena / competitive shooters | `references/multiplayer-fps.md` |
| Mixed-mobility casts, flyers, abilities | `references/hero-shooters.md` |
| Melee/ability brawlers, top-down brawlers | `references/battlegrounds.md` |
| Tracks, jumps, checkpoints, shortcuts | `references/racing.md` |
| Obbies, towers, social hangouts | `references/obstacle-courses.md` |
| Simulators, tycoons, incremental loops | `references/simulators.md` |
| Open worlds, survival, streaming | `references/open-world.md` |
| Joins, spawn placement, slow / stuck avatar loads, streaming-safe teleports | `references/joins-and-spawning.md` |
| Proportions, modular kits, shape language | `references/architectural-design.md` |
| Theme, materials, props, storytelling | `references/environmental-art.md` |
| Lighting, value, colour, focal points | `references/lighting-and-composition.md` |
| Landmarks, route clarity, readability | `references/wayfinding.md` |
| Touch controls, small screens | `references/mobile-first-design.md` |
| Cost of instances, lights, streaming | `references/performance.md` |
| Test ladder, telemetry, sample sizes | `references/playtesting.md` |
| Rubrics, weights, thresholds, metric definitions | `references/scoring-rubrics.md` |
| Where a claim comes from (grep, do not load) | `references/sources.md` |

Reference files tag claims as sourced, `[convention]` or `[synthesis]`. Ranges in them are starting points to
tune by playtest. Where a reference and a tool disagree on what a metric means, `scoring-rubrics.md` is correct.

## Working without Studio

Everything except building, engine rays and Play-mode probes works offline: design, generation, plans, audits of
planned layouts or of geometry previously exported, racing, obby, perf from a saved census, telemetry, scoring and
comparison. Say which checks were skipped and what would confirm them. If the user can run one command in Studio's
command bar, the `export` bundle gives you a layout to audit.

## Deliverables

Write outputs under one run folder the user can open (for example `rld-runs/<map>-<date>/`): the profile used,
layouts, `analysis.json`, `report.md`/`report.html`, figures, and for changes a `compare.md`. In the final message
give the headline findings with coordinates, what was measured versus assumed, what was changed and how to undo it,
what was not tested, and the human playtest you recommend next (`templates/playtest-plan.md`).
