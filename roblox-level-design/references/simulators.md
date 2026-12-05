# Simulator, incremental and tycoon maps

Load when: designing, auditing or tuning the map of a simulator, clicker/incremental, pet-collection or tycoon game - loop geography, zones, shops, hub, onboarding path.

## Contents
- Evidence status and tool limits
- The map is the loop
- Time to first meaningful interaction
- Core loop geography
- Travel friction between loop stations
- Progression visibility and aspirational views
- Zone unlock sequencing
- Resource density
- Shop and upgrade placement
- Onboarding flow
- Hub layout
- AFK and trading spaces
- Tycoon plots
- Mobile reachability
- Workflow
- Metrics and thresholds
- Common failure patterns
- Review checklist

## Evidence status and tool limits
- This skill's bibliography has no official source for simulator zone pacing, unlock cost curves or loop timing. Everything numeric here is practitioner `[synthesis]` unless tagged otherwise. Roblox's own guidance covers onboarding and retention measurement only [Roblox onboarding] [Roblox retention].
- Never quote retention or revenue figures as targets; none are published in the sources. Measure your own funnel.
- Tools can estimate: travel times from spawns to shop, pickup, poi and objective markers (`python scripts/rld.py analyze`; base archetype for the `trav.spawn_to_objective_*` metrics), reachability, dead ends, off-route space; traffic and dwell heatmaps from recorded events (`rld.py telemetry`); static complexity (`rld.py perf`, not FPS).
- Tools cannot estimate: whether the loop is satisfying, whether numbers feel rewarding, economy balance, social pull. Those need playtests and live analytics.

## The map is the loop
- A simulator map is a physical diagram of the economy: collect -> sell/convert -> upgrade -> unlock -> collect better. Every station of that loop is a place, and the walking between places is the pacing.
- Design order: write the loop as a station list, give each station a marker, decide target seconds between consecutive stations at each progression stage, then draw geometry that produces those times.
- Represent stations as markers for `rld.py analyze`: spawn, shop (sell point, upgrade shop, egg/pet shop, rebirth), poi (collection fields, zone gates), objective (next unlock).

## Time to first meaningful interaction
- Definition: seconds from character spawn to the first action that changes a number the player cares about (first collect, first click on a resource, first drop claimed).
- Target `[synthesis]`: under about 10 s with zero menus in the way; first full loop (collect -> sell -> first upgrade bought) inside the first 60-90 s; first zone unlock inside the first session.
- Context: Roblox recommends the first-time experience finish in under about 5 minutes and be judged by D1 retention and funnel completion [Roblox onboarding] [Roblox retention]. The first loop is the opening steps of that funnel.
- Map levers: spawn facing the first resource with it in view; first resource within a few seconds' walk; first sell point visible from the first resource; no door, stairs or jump before the first collect.
- Measure: `rld.py analyze` travel-time table spawn -> first poi -> first shop, plus `trav.spawn_to_objective_mean`. Then stopwatch a new player without instructions.

## Core loop geography
- Triangle rule `[synthesis]`: collect field, sell point and upgrade shop form a small triangle; the player should see the next station from the current one.
- The loop return point is where a full backpack or a finished run naturally ends. Put the sell point on the path back, and upgrades next to the sell point, so spending follows earning with no detour.
- Each zone repeats the triangle at larger scale or links back to the hub. Decide per game:
  - Hub-return model: all selling/upgrading in the hub; zones are spokes. Strong social density in the hub; travel grows with progression, so teleports or speed upgrades must offset it.
  - Local-station model: each zone has its own sell point; hub is for rare actions (rebirth, trading, eggs). Short loops; hub can feel empty.
- Capacity sets rhythm: bag size / collection rate = seconds of collecting before a forced return. Early game 15-40 s of collecting per trip, stretching as upgrades arrive `[synthesis]`.

## Travel friction between loop stations
- Friction is a dial, not an evil: a little travel gives breathing room and makes speed upgrades valuable; too much turns the game into walking.
- Starting ratios `[synthesis]`: one-way travel between consecutive loop stations 3-8 s early game; travel share of total loop time under about 25-30%; anything over 15 s of mandatory travel needs a teleport, portal, vehicle or speed upgrade as the answer.
- Default walk speed is 16 studs/s [Roblox Humanoid], so 5 s is about 80 studs at base speed. Recompute for every speed tier you sell: archetypes in `profile.json` should include base and upgraded speeds.
- Remove micro-friction on loop paths: no mandatory jumps, no narrow doors where crowds jam (Roblox's sample environment uses doors and halls of at least 10 studs [Roblox environmental art curriculum]), no stairs without ramps, no proximity prompts that require stopping when a touch pad would do.
- `space.off_route_share` shows walkable area that no station-to-station route uses: either give it a purpose (secret, AFK spot, decoration with value) or shrink it.
- Vertical travel is expensive on mobile: keep loop stations on one level or link with ramps/pads.

## Progression visibility and aspirational views
- The player should always see something they cannot yet reach and understand what reaching it requires.
- Techniques: gates with the price on them and a window through to the next zone; taller, brighter or more exotic landmarks for later zones so a hierarchy is readable from the hub [Lynch 1960]; a view from spawn that stacks 2-3 future zones in depth; high-tier players' pets, tools and plots visible in shared space as living advertisement.
- Reveal in a chain: reaching one zone exposes the gate and silhouette of the next, not the whole map [Nintendo CEDEC 2017].
- Locked content must look locked, not broken: consistent gate signifier across all zones [Norman 2008].
- Check from spawn and from each sell point: is a locked aspiration in view? Roblox streaming can hide far zones on clients (default target radius 1024 studs [Roblox streaming]); keep aspirational views inside that radius or make the landmark model Persistent and cheap.

## Zone unlock sequencing
All `[synthesis]`.
- Order zones along a line or ring so the next gate is physically adjacent to where the player currently farms; avoid backtracking across cleared zones to reach a new gate.
- Time-to-unlock should grow, but perceived progress should not stall: first unlock in minutes, later ones longer, with smaller sub-goals (new tool, new pet tier) between gates.
- Each zone needs one new thing beyond bigger numbers: a new resource type, hazard, mini-mechanic or view.
- Zone size tracks dwell time: a zone farmed for 5 minutes can be small; one farmed for hours needs variety and more spawn points to avoid crowding.
- Provide a fast return from every zone to the hub (portal by the gate) once unlocked.
- Keep gates off loop paths' narrowest points so crowds at a gate do not block farmers.

## Resource density
- Density = collectible nodes per area and their respawn rate, against concurrent players in the zone. Too sparse: players compete and wait. Too dense: no movement, no decisions.
- Starting point `[synthesis]`: at expected peak occupancy a player should reach a fresh node within 1-3 s of finishing the last one; idle waiting for respawn under 10% of collecting time. Compute nodes needed = players x collection rate x respawn time, then add margin.
- Place higher-value nodes further from the sell point or behind light traversal, creating a risk/effort gradient inside one zone.
- Keep nodes off paths and out of shop entrances; keep clear ground between clusters so mobile players can tap targets.
- Per-player (client-sided) resources remove contention entirely; then density is about travel rhythm only.
- Verify with `rld.py telemetry` traffic/dwell heatmaps: cold fields are too far or too poor; hot spots with queues need more nodes.

## Shop and upgrade placement
- Sell point at the loop return point; upgrade shop within 3-5 s of the sell point; both visible from the zone entrance `[synthesis]`.
- Order along the return path: sell first (now you have currency), then upgrades, then premium or gacha offers, then the path back out to collecting.
- Frequency rule `[synthesis]`: the more often a station is used, the closer it sits to the loop. Sell (every loop) > tool/bag upgrade (every few loops) > pets/eggs (per session) > rebirth (rarely; can be a destination with ceremony).
- Shop fronts need a unique silhouette and icon readable from across the hub; do not rely on text signs [Roblox onboarding].
- Interaction footprint: several players must use a station at once. Use wide pads or zones, not a single-file counter.
- Do not place premium prompts on the mandatory first-loop path before the first upgrade; let the free loop complete first `[synthesis]`.

## Onboarding flow
- The map does the teaching: spawn orientation, a visible first resource, a visible sell point, a visible affordable upgrade. Roblox guidance favours visual teaching over text and a first-time experience under about 5 minutes, evaluated by funnel completion and D1 retention [Roblox onboarding] [Roblox retention].
- Funnel steps to instrument: spawned -> first collect -> first sell -> first upgrade -> second loop -> first zone unlock. The largest drop between adjacent steps points at a map or UI problem at that location.
- Guidance aids in order of preference `[synthesis]`: layout and sightline, lighting/colour contrast, a beam or arrow to the next station, then text.
- New players and veterans share the hub: keep the starter triangle near spawn and uncluttered by late-game stations.
- Returning players spawn at the same place: give them a short path to their current zone (portal wall near spawn).

## Hub layout
- Hub-and-spoke: central plaza with shops on the rim and zone gates radiating out. `python scripts/rld.py generate sim_hub` gives a starting block-in (spawn plaza with shops, gated zones fanning out in unlock order); `hub_spoke` is a combat template, not this.
- The plaza is a node; zone gates are landmarks at the ends of clear paths [Lynch 1960]. Keep the centre open for sightlines across to every shop front.
- Ring order mirrors progression: zone 1 gate nearest spawn, later zones further round or further out.
- Leaderboards, daily rewards and codes sit on the rim near spawn, visible but off the first-loop path.
- Size the plaza for a full server standing in it; crowded hubs are a performance cost (avatars and pets), so keep hub scenery cheaper than zone scenery. Roblox publishes no part or avatar budgets [Roblox performance docs]; test with a full server on a low-end phone.

## AFK and trading spaces
All `[synthesis]`.
- AFK spots: a defined area off the loop paths (so idle avatars do not block farmers) but in view of the hub so it still adds social presence. Flat, safe, no hazards, no pushing physics.
- If AFK earns rewards, make the area visually distinct and its rate visible; keep it small to bound avatar density.
- Trading: a dedicated plaza or booths near the hub with space for pairs to stand, clear sightlines, and distance from noisy effects. Booth layouts should let browsers walk a loop past every booth.
- Both spaces concentrate avatars and pets: lower scenery complexity there and check on mobile.

## Tycoon plots
All `[synthesis]`.
- Plots arranged around a shared centre (ring or two facing rows) so players see each other's progress; claim pads visible from spawn within a few seconds.
- Equal plots: same size, same distance to shared stations, same orientation relative to the centre.
- Inside a plot: collector and first button within a few steps of the plot entrance; buttons appear in a path that walks the player through the building as it grows; the next affordable button always in view.
- Vertical growth is the aspirational view: neighbours' taller tycoons advertise progression.
- Check plot interiors with `rld.py analyze` for `player_trap` and `unreachable_marker` after every build stage, since generated walls often seal players in.

## Mobile reachability
- Most Roblox users are on mobile, with thumb controls in the bottom corners [Roblox design-for-roblox].
- World targets (resources, buttons, prompts) should be large and separated enough to tap without hitting neighbours; prefer walk-on pads over small click targets `[synthesis]`. Screen-space UI should follow touch target guidance [WCAG 2.2].
- Loop paths: flat or ramped, wide, no precision jumps, no camera rotation required to find the next station.
- Long holds and rapid tapping are fatiguing on touch; pair the map with auto-collect ranges or hold-to-collect.
- Run the loop one-handed on a phone: collect, sell, upgrade. Any step that needs two hands or a camera drag is a fix item.

## Workflow
1. Write the loop as stations; set target seconds between them for base and upgraded speed archetypes.
2. Generate or block out (`sim_hub`); place spawn, shop, poi, objective markers.
3. `python scripts/rld.py analyze`: read travel-time tables, `trav.spawn_to_objective_mean`, `access.reachable_share`, `space.dead_ends`, `space.off_route_share`; fix `unreachable_marker`, `player_trap`, `floor_gap`, `inaccessible_region`.
4. Stopwatch a fresh player: time to first interaction, first loop, first unlock.
5. Instrument the funnel; after live play run `rld.py telemetry` and compare traffic/dwell with the intended loop.

## Metrics and thresholds
All ranges are starting points to tune by playtest and live data. "Rubric" = the `simulator` rule in `templates/rubrics/` (full marks / zero).

| Design intent | Metric or measurement | Suggested starting range |
|---|---|---|
| Instant engagement | stopwatch: spawn -> first collect | < 10 s `[synthesis]` |
| First loop early | stopwatch: spawn -> first upgrade bought | 60-90 s `[synthesis]` |
| FTUE length | funnel timing | < about 5 min [Roblox onboarding] |
| Onboarding works | funnel completion, D1 | measure own baseline [Roblox retention] |
| Short loop legs | travel time between consecutive stations (`analyze` spawn-to-marker times; `pathfinding` tool or a stopwatch for station-to-station) | 3-8 s early game `[synthesis]` |
| Walking is not the game | travel time / total loop time | < 25-30% `[synthesis]` |
| Sell-to-upgrade adjacency | travel time sell -> upgrade shop | 3-5 s `[synthesis]` |
| Spawn to goal | `trav.spawn_to_objective_mean`, `trav.spawn_to_objective_max` | rubric: mean 6 s / 25 s, max 15 s / 60 s, over every shop, pickup, poi and objective marker, so far zones lower it; base archetype - re-run with the upgraded-speed archetype first to compare |
| Everything reachable | `access.reachable_share`; findings | >= 0.98 (rubric); 0 findings |
| No wasted floor | `space.off_route_share`, `space.dead_ends` | low, or each given a purpose `[synthesis]`; rubric 0.15 / 0.6 and 0 / 4 |
| No node contention | time to next fresh node at peak occupancy | 1-3 s `[synthesis]` |
| Aspirations visible | manual: locked zone in view from spawn and sell point | always `[synthesis]` |
| Loop used as designed | telemetry traffic/dwell heatmap | hot along intended triangle |

## Common failure patterns
| Symptom | Finding / tool | Fix |
|---|---|---|
| New players wander and leave | long spawn -> first poi time; funnel drop before first collect | Rotate spawn to face the first resource; move it closer; remove blockers. |
| Players collect but never upgrade | funnel drop sell -> upgrade; long sell -> shop travel | Put the upgrade shop beside the sell point on the return path. |
| "Too much walking" feedback | travel share > 30% | Add portals, local sell points or speed tiers; shorten spokes. |
| Later zones empty | telemetry traffic; no aspirational view | Make the gate and next zone visible; move the gate adjacent to the current farm. |
| Crowding and waiting at nodes | dwell hot spot | More nodes, faster respawn, or per-player resources. |
| Players stuck in tycoon rooms | `player_trap`, `unreachable_marker` | Add exits; re-run analysis per build stage. |
| Hub lags on phones | `rld.py perf`: over-budget items, clutter windows in `perf_hotspots.svg` around the hub; full-server test | Cheaper hub scenery; spread AFK/trading; cap effects. |
| AFK crowd blocks paths | traffic vs dwell overlap | Dedicated AFK area off loop paths. |
| Large unused areas | `space.off_route_share`, `space.dead_ends` | Give purpose or remove. |
| Mobile players miss stations | phone playtest | Bigger pads, flatter paths, stronger landmarks. |

## Review checklist
- [ ] Loop written as stations with markers; target seconds set for base and upgraded speeds.
- [ ] Spawn faces the first resource; first collect in under about 10 s; first loop in 60-90 s.
- [ ] Collect, sell and upgrade form a visible triangle; sell point on the return path.
- [ ] Travel share of loop under about 30%; long legs have a teleport or speed answer.
- [ ] A locked aspiration is visible from spawn and from each sell point; gates look locked, show price.
- [ ] Zones ordered so the next gate is adjacent to the current farm; each zone adds one new thing.
- [ ] Resource density sized for peak occupancy; nodes off paths.
- [ ] Stations sized for several simultaneous users.
- [ ] Hub open, shops on rim with unique silhouettes; AFK and trading off loop paths.
- [ ] One-handed phone run of the full loop completed.
- [ ] Reachability findings at zero; off-route and dead-end space justified.
- [ ] Funnel instrumented; telemetry heatmaps compared with the intended loop.
- [ ] All `[synthesis]` numbers treated as starting points; no invented retention or revenue targets.
