# Map performance

Load when: budgeting a new map, reading `rld.py perf` output, a map stutters, crashes or loads slowly, choosing fidelity / streaming / lighting settings, or deciding what to cut for low-end phones.

## Contents
- Ground rules: published facts vs heuristics
- Cost model: what costs what
- Default mobile-first budgets (heuristic)
- Census-to-action table
- Reading `rld.py perf` output
- Streaming settings and model streaming modes
- Lighting, shadows and effects
- Getting measured data in Studio and on devices
- Optimization order
- Review checklist

## Ground rules: published facts vs heuristics
Roblox publishes NO official budget for part count, draw calls, scene triangles, lights, particles or mobile memory [Roblox perf docs]. Do not tell a user that a map "meets Roblox's limits" for any of those.

What Roblox does publish [Roblox perf docs]:
| Fact | Value |
|---|---|
| Frame time at 60 FPS | 16.67 ms for everything (render, physics, scripts) |
| Triangles per imported mesh | 20,000 maximum |
| Texture size | usually 512x512 or less; a 1024 texture uses 4x the memory of a 512 |
| RenderFidelity Automatic detail bands | change at 250 and 500 studs from the camera |
| Shadows | disabled below client quality level 4 |
| Minimum draw distance | about 500 studs at the lowest quality level (recalled; not among the facts listed in `sources.md` - confirm on the docs page) |
| Light Range | capped by the engine (documented as 120 studs in the Lighting docs; confirm the per-light maximum in Studio) |
| Server memory | 6.25 GiB + 100 MiB per peak player; stay under about 50% (recalled; not listed in `sources.md` - confirm on the docs page) |
| Instancing | identical MeshId + material batch together |
| Partial transparency | called out as costly; avoid where possible |

The docs' line about staying under 1,000 draw calls and 1,000,000 triangles is an illustrative example of one developer's own baseline, not a platform budget [Roblox perf docs] (recalled wording; confirm on the docs page). Never cite it as a limit.

Therefore:
- Every budget in this file is a configurable starting heuristic of this skill, tagged `[synthesis]`, implemented in `scripts/rldlib/perf.py` (`BUDGETS`) and overridable with `perf --budgets file.json`.
- Replace heuristics with numbers MEASURED on the project's own baseline device as soon as they exist ("Getting measured data in Studio and on devices"), and record the replacement in project notes.
- `rld.py perf` is a static complexity census. It is NOT a runtime measurement and cannot report FPS, frame time or memory.
- Never invent FPS figures or device-specific claims. Report only what was measured, on which device, at which spot.

## Cost model: what costs what
Direction and relative weight are from [Roblox perf docs] unless tagged; magnitudes are project-specific and must be measured.

| Item | Costs | Cheaper choice |
|---|---|---|
| Instance count | Memory, replication / join time, streaming work, per-part bookkeeping | Merge decor into fewer meshes; delete unseen parts; avoid deep Model nesting for decor `[synthesis]` |
| Draw calls | CPU render time; one batch per unique MeshId + material combination | Reuse the same MeshId with the same material so copies instance; limit unique assets and material variants |
| Triangles in view | GPU time, mesh memory | Stay well under 20,000 per mesh; lower RenderFidelity for decor; rely on Automatic bands at 250 / 500 studs |
| RenderFidelity | Precise keeps full detail at all distances; Automatic drops detail by distance; Performance favours the low-detail version | Automatic by default; Performance for background decor; Precise only for hero pieces near play `[synthesis]` |
| CollisionFidelity | Physics and memory; cost order Box < Hull < Default < PreciseConvexDecomposition [Roblox collisions] | Box for decor and anything players only bump; Hull for simple props; Precise only where players walk on concave shapes |
| Decor collisions and queries | Physics broad-phase, raycast work | CanCollide, CanTouch and CanQuery off for unreachable decor |
| Unions | Own geometry and collision data per union, do not batch like repeated meshes `[synthesis]`; fidelity defaults can be expensive | Convert repeated unions to one MeshPart reused many times; set CollisionFidelity deliberately |
| Textures / SurfaceAppearance | Memory (the main mobile crash risk); SurfaceAppearance carries up to four maps per material | <= 512 px by default; 1024 only for large hero surfaces; share one SurfaceAppearance set across many meshes |
| Transparency (0 < T < 1) | Overdraw: every layer is shaded again; breaks some batching | Opaque or fully invisible; use cutout-style textures sparingly; never stack glass panes along a sightline |
| CastShadow | Shadow pass cost per caster | Off for small decor, ground-hugging detail, interior clutter, anything under other casters |
| Lights | Per-light shading; shadow-casting lights are far more expensive | Few, wide, non-shadowing fill lights; Shadows on only for key lights; keep Range modest (the engine caps it; `polish_pass` never sets more than 60) |
| ParticleEmitters | Overdraw and simulation; cost scales with Rate x Lifetime x on-screen size | Lower Rate and Lifetime; small sprites; disable when no player is near |
| Beams / Trails | Transparent geometry, overdraw | Short, few segments, not layered |
| Terrain | Voxel memory at 4-stud resolution [Roblox engine reference]; water and decoration (grass) add GPU cost | Only where it is seen or walked on; no hidden terrain under builds |
| Physics | Unanchored assemblies are simulated and replicated every step | Anchor all static geometry; weld groups into one assembly; unanchor only gameplay objects |
| Scripts per decorative object | One script instance and one or more connections each; per-frame loops multiply | One controller script driving tagged objects (CollectionService); no Heartbeat loop per prop |
| Server memory | Whole place plus per-player state | Keep under ~50% of 6.25 GiB + 100 MiB per peak player |

## Default mobile-first budgets (heuristic)
All rows `[synthesis]`. These are this skill's defaults, not Roblox limits. Override them with `perf --budgets file.json` and replace them with values measured on the project's baseline device. Keys are the `BUDGETS` entries in `scripts/rldlib/perf.py`.

| Metric | Default budget | Why it is tracked |
|---|---|---|
| BaseParts in the map (`baseparts`) | <= 20,000 | Memory, join time, streaming load |
| Estimated triangles in the whole map (`triangles_est`) | <= 500,000 | GPU time on phones |
| Unique MeshId + material combinations (`unique_mesh_material`) | <= 400 | Proxy for draw calls (batches) |
| Shadow-casting lights (`shadow_lights`) | <= 8 | Shadow pass cost |
| Lights total (`lights`) | <= 64 | Per-light shading |
| ParticleEmitters (`particle_emitters`) | <= 40 | Overdraw, simulation |
| Semi-transparent parts, 0 < Transparency < 1 (`semi_transparent`) | <= 300 | Overdraw |
| Unanchored parts (`unanchored`) | <= 100 | Physics and replication |
| Meshes with PreciseConvexDecomposition (`precise_collision`) | <= 20 | Collision cost and memory |
| Textures above 1024 px (`textures_large`) | <= 10 | Texture memory. Not measurable from scripts: the row stays "not measured"; check by hand |
| Decor density in the play space (`clutter_per_sqstud`) | <= 1 small decor prop per 40 square studs in any 64-stud window | Clutter: cost and readability |

Notes:
- Triangles are a whole-map estimate from the census, not what the renderer drew: primitives are counted by shape, and MeshPart triangle counts are not script-readable, so each MeshPart is ASSUMED to be 1,500 triangles unless it carries a numeric `Triangles` attribute. Occlusion, streaming, quality level and LOD all change the real figure.
- A map can pass every row and still run badly (one script loop, one giant texture set), or fail a row and run well on the target device. The budgets exist to rank what to look at first.
- `perf --target desktop` switches to this skill's looser desktop defaults (about 3x the mobile ones, equally heuristic). Beyond that, raise budgets only after measuring; do not scale them by guesswork.

## Census-to-action table
| Census signal (rows marked "manual" are not in the census: query them with a custom `execute_luau` script) | Likely cost | First action | Verify with |
|---|---|---|---|
| BaseParts over budget | Memory, join time | Find top models by part count (`top_models` in the census JSON); merge or mesh decor; delete hidden parts | Re-run census; Developer Console memory |
| Many unique MeshId + material combos | Draw calls | Consolidate into a kit; reuse the same mesh and material; remove one-off variants and per-part material overrides | Re-run census; render stats draw calls |
| Triangle estimate over budget | GPU time | Sort meshes by triangles x count; reduce or swap the top ten; set decor RenderFidelity to Automatic or Performance | MicroProfiler GPU / render timings |
| Precise RenderFidelity on many decor meshes (manual) | Triangles at distance | Switch to Automatic | Census, visual check at 250 and 500 studs |
| PreciseConvexDecomposition count high | Physics, memory | Box or Hull for anything not walked on; invisible simple collision proxies for complex walkables | Walk the surfaces in Play mode |
| Decor with CanCollide / CanQuery on (manual) | Physics, raycasts | Turn off for unreachable decor | `analyze` to confirm no route depends on it |
| Unions repeated many times | Draw calls, memory | Replace with a reused MeshPart | Census unique-combo count |
| Textures above 1024 px (manual) | Memory | Downscale to 512 unless a hero surface; share texture sets | Developer Console memory |
| Many distinct SurfaceAppearance sets | Memory | Limit material library; reuse | Developer Console memory |
| Semi-transparent count high, or stacked along a lane | Overdraw | Make opaque, remove layers, shrink panes | Frame time while looking down the lane |
| Shadow-casting lights over budget | Shadow cost | Shadows off on all but key lights | Compare frame time with shadows toggled |
| Lights total over budget, or Range above the engine cap (manual) | Shading; capped range is wasted intent | Remove overlapping fills; shorten Range | Visual check, frame time |
| CastShadow on small decor | Shadow pass | Bulk set false by size / tag | Visual check |
| ParticleEmitters over budget or high Rate x Lifetime | Overdraw | Cut Rate, Lifetime, size; gate by proximity | Frame time near the emitters |
| Unanchored parts over budget | Physics, network | Anchor; weld; keep only gameplay objects free | MicroProfiler physics timings |
| Scripts inside many decor instances | Script time, memory | One tagged controller | MicroProfiler script timings |
| Density hotspot cell | Local triangles, draw calls, clutter | Thin decor; move detail off the critical path and out of contested sightlines | Measure at that spot on device |
| Large terrain extent with few visitors | Memory | Trim unseen terrain | Telemetry traffic heatmap, memory |
| Atomic or Persistent on large models (manual) | Streaming spikes, memory | Narrow to the smallest model that truly needs it | Streaming test on baseline device |

## Reading `rld.py perf` output
Produce the census in Studio Edit mode: run the `perf_census` tool (`scripts/inspection/perf_census.luau`, read-only; config `root`, `window`, `top`) via the Studio MCP `execute_luau`, save the returned JSON as `census.json` (`rld.py ingest` merges paged output), then run `python scripts/rld.py perf census.json --out dir [--target mobile|desktop] [--budgets file.json]`. It writes `perf.json`, `report.md` and `perf_hotspots.svg`. A `layout.json` also works but only gives geometry-level counts (no mesh, texture or light detail).

Read it in this order:
1. Header of `report.md`: the static-estimate disclaimer and the census source. The census JSON's `notes` say how many MeshParts had their triangles assumed. If budgets are the defaults, say so in any report.
2. "Census vs heuristic budget (<target>-first)" table: Item, Value, Budget, Ratio, Status (`ok`, `near` above 0.8, `over` above 1.0, `not measured`). Treat status as triage priority, not pass / fail of the map. `perf.over_budget` counts the `over` rows.
3. Findings: one per over-budget item (major above 1.5x), `clutter`, and `perf_streaming` when streaming is off on a large map. The offline report has no top-offenders section; the largest models are in `top_models` of the Studio census JSON. Fix from the top; a handful of assets usually dominates [synthesis].
4. `perf_hotspots.svg`: BaseParts per 64-stud window over the map. Cross-check hotspots against routes and contested areas from `rld.py analyze`: a hotspot on the critical path or in a fight zone matters more than one in a backdrop.
5. Clutter: `perf.clutter_windows` counts 64-stud windows with more than 1 small decor prop per 40 square studs (the `clutter` finding names the worst). These are both performance and readability flags (see `mobile-first-design.md`).

What the output cannot tell you: frame time, memory, streaming behaviour, script cost, network cost, thermal behaviour, or whether occlusion hides the expensive area. State this whenever reporting `perf` results. Use `python scripts/rld.py compare before/perf.json after/perf.json --out dir` to show the `perf.*` deltas after an optimization pass.

## Streaming settings and model streaming modes
- StreamingEnabled is on for new places and can only be set in Studio; it is not scriptable [Roblox streaming]. Keep it on for mobile-first maps [synthesis].
- Defaults: StreamingMinRadius 64, StreamingTargetRadius 1024 [Roblox streaming]. Min radius is the high-priority area around the player; target radius is how far the engine tries to stream when the device can afford it. Weak devices may get little beyond the minimum.
- Lowering StreamingTargetRadius reduces memory and load on weak devices but increases pop-in; tune on the baseline device, not by guess [synthesis].
- Client raycasts and pathfinding miss unstreamed regions [Roblox streaming]. Any client-side line-of-sight, aim or nav logic must tolerate missing geometry, or run on the server.
- `RequestStreamAroundAsync` pre-streams a destination before a teleport or respawn far from the current position [Roblox streaming].

| ModelStreamingMode | Behaviour | Use for | Risk |
|---|---|---|---|
| Default | Engine decides; parts may arrive piecemeal | Most environment geometry | Client scripts cannot assume all children exist |
| Atomic | Whole model streams in and out as one unit | Doors, vehicles, puzzle sets whose scripts need every part | Large atomic models cause streaming spikes |
| Persistent | Loaded at join, never streamed out, for all players | Small gameplay-critical objects, far landmarks that must always exist | Permanent memory cost for everyone |
| PersistentPerPlayer | Persistent only for chosen players | Per-player objectives or personal spaces | Extra bookkeeping |

Design rules [synthesis]: keep Persistent content tiny; build far landmarks from few low-triangle parts; never make a route depend on geometry beyond the minimum radius being present at the moment the player arrives at speed (vehicles outrun streaming).

## Lighting, shadows and effects
- `Lighting.Technology` is deprecated; use `LightingStyle` (Realistic or Soft) with `PrioritizeLightingQuality` [Roblox lighting]. Do not write new guidance in terms of Technology values.
- Shadows are off below quality level 4, so low-end devices see none [Roblox perf docs]. Lighting that looks right only with shadows will look flat on phones: check the map with shadows disabled and make sure paths, depth and hazards still read.
- Light Range is capped by the engine (documented as 120 studs in the Lighting docs; confirm the per-light maximum in Studio) [Roblox perf docs]; light a large space with several lights or with ambient / environment settings instead.
- Prefer baked-looking colour and material contrast over many dynamic lights for readability on weak devices [synthesis].
- Budget effects by where the player looks: particles, beams and glass along the main sightline cost every frame; the same effects behind the player cost little [synthesis].

## Getting measured data in Studio and on devices
| Tool | Where | Gives | Limits |
|---|---|---|---|
| `perf_census` tool via `execute_luau` | Studio Edit mode | Static counts for `rld.py perf` | Not runtime; texture sizes and MeshPart triangles are not readable |
| MicroProfiler | Studio Play mode or live client (toggle from the settings menu or its shortcut; confirm the current shortcut with the docs) | Per-frame timings by task: render, physics, scripts; frame spikes | On the dev PC it reflects the PC, not a phone |
| Developer Console, Memory tab (F9 in a running session) | Play mode or live client / server | Memory by category for client and server | Studio memory includes editor overhead |
| Render stats overlay | Studio / client debug stats | Draw calls and triangles actually submitted | PC quality level differs from a phone's |
| Studio device emulation | Studio | Screen size, aspect ratio, touch UI layout | Does not reproduce device CPU, GPU, memory or thermals; never report emulated frame rates as device performance [synthesis] |
| Studio MCP skills `rbx-perf-profiling` and `rbx-scene-analysis` | Studio via MCP, when listed by `list_roblox_skills` | MicroProfiler-based CPU / GPU bottlenecks; rendering, memory and instance analysis of the place | Load the skill and follow it; still the dev machine |
| Studio MCP `rbx-device-simulator-lua`, `rbx-network-simulator` | Studio via MCP, when listed | UI across device shapes; latency / loss simulation | Layout and network only, not device speed |
| Real baseline device | Published or private test place | The only valid source for mobile frame time, memory, heat and crash behaviour | Needs a human and a device |

Measurement procedure [synthesis]:
1. Name the baseline device (weakest supported phone) in project notes.
2. Pick 3-5 fixed measurement spots: spawn, densest hotspot from `rld.py perf`, longest sightline, busiest fight or traffic area from telemetry, and one typical spot.
3. At each spot record frame time (target under 16.67 ms for 60 FPS, or the project's chosen target), draw calls, triangles and client memory; note quality level and player count.
4. Run a 10+ minute session and note memory growth and any throttling.
5. Derive project budgets from the worst spot that still meets the target, write them into a budgets JSON for `perf --budgets`, and stop using the defaults.
6. After each optimization pass repeat the same spots and compare; never compare different spots or devices.

## Optimization order
Work in this order; stop when the baseline device meets the target [synthesis]:
1. Measure ("Getting measured data in Studio and on devices") and find whether the bottleneck is memory, CPU render (draw calls), GPU (triangles, overdraw, shadows), physics or scripts.
2. Free wins: anchor static parts; CastShadow off on small decor; collisions and queries off on unreachable decor; Box / Hull collision fidelity; shadows off on fill lights.
3. Memory: downscale textures to 512; share SurfaceAppearance sets; trim terrain; shrink Persistent content.
4. Draw calls: consolidate unique meshes and materials into a reusable kit.
5. Triangles: reduce top offenders; Automatic RenderFidelity; thin hotspots.
6. Overdraw: remove stacked transparency, trim particles and beams on main sightlines.
7. Streaming: tune radii and model modes on the device.
8. Only then cut gameplay-relevant geometry, and re-run `analyze` and `compare` to catch regressions in routes, cover and sightlines.

## Review checklist
- [ ] No budget presented as a Roblox limit; every budget number tagged `[synthesis]` and marked default or measured.
- [ ] The 1,000 draw call / 1,000,000 triangle line is not cited as a platform budget.
- [ ] `rld.py perf` output reported as a static census, not as runtime performance.
- [ ] Baseline device named; fixed measurement spots defined; measured numbers recorded with device, spot and quality level.
- [ ] No invented FPS, memory or device claims; emulation results not reported as device results.
- [ ] Static geometry anchored; unanchored count justified.
- [ ] Collision fidelity chosen per asset; PreciseConvexDecomposition only on walked-on concave shapes.
- [ ] Unique MeshId + material combinations consolidated; no mesh over 20,000 triangles.
- [ ] Textures <= 512 px unless justified; count above 1024 px checked by hand (the census cannot measure it).
- [ ] Semi-transparent parts, particles, beams not stacked on main sightlines.
- [ ] Shadow-casting lights limited; Range within the engine cap; map readable with shadows off and at ~500 studs draw distance.
- [ ] StreamingEnabled on; Atomic / Persistent used narrowly; client raycast / nav logic tolerates unstreamed regions.
- [ ] `LightingStyle` used, not `Lighting.Technology`.
- [ ] Hotspots cross-checked against routes and contested areas; clutter windows resolved.
- [ ] Before / after census compared with `rld.py compare`; server memory under ~50% of its limit.
