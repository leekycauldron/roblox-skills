# Open-world and survival maps

Load when: designing, auditing or tuning a large explorable map - regions, landmarks, points of interest, resource and danger distribution, traversal - or dealing with StreamingEnabled on a big place.

## Contents
- Evidence status and tool limits
- Regional identity and districts
- Landmark hierarchy and chained reveals
- Occluders in three sizes
- Points of interest and gravity
- POI spacing as travel time
- Exploration incentives
- Resource distribution and risk gradients
- Safe versus dangerous regions
- Traversal variety
- Environmental storytelling
- Roblox streaming constraints
- Workflow
- Metrics and thresholds
- Common failure patterns
- Review checklist

## Evidence status and tool limits
- Verified sources used here: Nintendo's CEDEC 2017 field-design talk (via a fan translation) for occluders, reveals, gravity and heatmap-driven fixes; Lynch for the mental-map vocabulary; The Level Design Book for wayfinding and pacing; Roblox docs for streaming. POI cadence numbers, resource curves and risk tiers are `[synthesis]`.
- Tools can estimate: travel time from spawns to poi, shop, pickup and objective markers (base archetype for `trav.spawn_to_objective_*`; other archetypes are compared against it), reachability, dead ends and off-route space (`python scripts/rld.py analyze`); traffic, death and dwell heatmaps from recorded events (`rld.py telemetry`); a static complexity census (`rld.py perf`, not FPS).
- Tools cannot estimate: curiosity, sense of discovery, whether a vista is striking, perceived danger, boredom on a long walk. Those need playtests; watch where testers go without prompting.
- Scale reminder: 1 stud = 0.28 m; default walk 16 studs/s [Roblox units, Humanoid]. A 60 s walk is about 960 studs, already close to the default streaming target radius.

## Regional identity and districts
- Split the map into regions a player can name. A region is recognisable from inside by 3+ simultaneous cues: terrain shape, palette, vegetation/prop set, lighting or atmosphere, ambient sound, enemy or resource type `[synthesis]`.
- Use the five mental-map elements: paths (roads, rivers), edges (cliffs, coast, walls), districts (regions), nodes (crossroads, towns), landmarks [Lynch 1960].
- Edges between regions: hard edges (cliff, river, wall) make crossing an event; soft transitions (blend bands) feel natural but weaken identity. Use hard edges where danger tier changes.
- Region count follows map size and session length: start with 4-7 regions around a central or coastal start `[synthesis]`. Each region gets one main landmark, one settlement/safe node, several minor POIs and one signature resource or threat.
- Squint test: a top-down screenshot with labels removed should still show the regions by colour and shape.
- `python scripts/rld.py generate open_world` gives a starting block-in to edit: districts, spaced POIs, roads (a tree plus loops), occluding hills and one tall landmark.

## Landmark hierarchy and chained reveals
- Three tiers `[synthesis]`, consistent with landmark guidance in [Lynch 1960] and [Level Design Book]:
  - Global: 1-3 per map, visible from most places (mountain, tower, giant tree). Orientation and long-term goal.
  - Regional: one per region, visible across that region. Tells you which region you are in.
  - Local: per POI, visible from the nearest path. Pulls the last stretch.
- Each landmark needs a unique silhouette against the sky and asymmetry so players can tell which side they are on.
- Chained reveal: arriving at one attraction should expose the next one or two, never the whole map. Height (towers, ridges) is the natural reveal device: climb, see several new targets, choose [Nintendo CEDEC 2017].
- From any POI exit, at least one further attraction should be in view. Check manually from each POI marker; fix gaps with a new local landmark or by lowering an occluder.
- Roblox caveat: content beyond the streaming target radius does not exist on the client ("Roblox streaming constraints"). Global landmarks must be handled explicitly or they vanish.

## Occluders in three sizes
Paraphrased from [Nintendo CEDEC 2017]: terrain is built from triangle-like masses (hills, rock outcrops) that do two jobs - they hide what is behind them so it is revealed gradually as the player moves, and they pose a route choice (climb over or go around).
- Large: mountain-scale masses that act as landmarks and split regions.
- Medium: hills and outcrops that block the view ahead and hide the next POI until the player crests or rounds them.
- Small: rocks and mounds that vary the rhythm of walking and give cover and micro-choices.
- Application:
  - Place a medium occluder between consecutive POIs on the main approach so each arrives as a reveal.
  - Leave the tip of a landmark visible above occluders: goal known, route unknown.
  - Avoid flat open plains where everything is visible at once; avoid canyon corridors where nothing is.
  - Triangular profiles keep the top reachable or roundable; vertical walls only where a hard edge is intended.
- Occluders also help performance by hiding distant detail, but Roblox publishes no occlusion or draw budgets [Roblox performance docs]; verify on device.

## Points of interest and gravity
- Every POI has a pull ("gravity") on players that depends on how visible it is and how much the player wants what it offers; layout work is arranging these pulls so players drift along interesting routes and get diverted on the way [Nintendo CEDEC 2017].
- POI classes by pull `[synthesis]`: major (settlement, dungeon, boss, tower - visible from afar, strong reward), medium (camp, cave, puzzle, vendor), minor (chest, resource cluster, vista, lore prop).
- Mix needs: different players are pulled by different things (loot, safety, height, novelty). Each region should offer several kinds.
- Night/condition-dependent pulls (lights, fires, glow) keep gravity working when visibility drops.
- Diversion pattern: between the player and a major POI, place 1-2 medium/minor POIs slightly off the direct line so the trip becomes a chain of small decisions.
- Verify with traffic heatmaps, as the source team did: where paths bunch up or regions stay cold, adjust attraction placement or sightlines rather than adding signage [Nintendo CEDEC 2017].

## POI spacing as travel time
- Measure spacing in seconds for the slowest common archetype, not in studs. Use `rld.py analyze` spawn-to-marker travel times, and the `pathfinding` Studio tool for POI-to-POI legs (PathfindingService has a 3,000-stud straight-line limit per path [Roblox docs]); to read a mounted or vehicle archetype, put it first in `profile.json` and re-run.
- A widely repeated press claim says one open-world team aimed for something of interest about every 40 seconds of travel; this skill could not open the source, so treat the number as `[unverified]`.
- Starting cadence `[synthesis]`: something noticeable (minor POI, resource, vista, encounter) every 20-40 s on foot; a medium POI every 60-120 s; a major POI every 3-6 minutes; nothing-happens stretches over about 60 s only when deliberate (desert crossing, sea voyage) and then give a view or threat.
- Density should vary: tight near the start and settlements, sparse in wilderness. Uniform spacing reads as a grid.
- Faster traversal compresses time: when a mount or vehicle unlocks, the map effectively shrinks. Space late-game regions for the late-game speed.
- `trav.spawn_to_objective_mean` and the spawn -> first poi time bound the opening: first POI inside about 15-30 s of spawn `[synthesis]`; Roblox onboarding guidance wants the first-time experience under about 5 minutes [Roblox onboarding].

## Exploration incentives
All `[synthesis]`.
- Reward the detour: off-path spots must pay out (loot, shortcut, view, lore) often enough that players learn that curiosity works. Empty dead ends teach the opposite; check `space.dead_ends` and give each one a reward or remove it.
- Visible-but-not-yet-reachable goals (ledge above, island offshore, locked door) create return trips after upgrades.
- Breadcrumbs: paths, lights, smoke columns, bird flocks, colour accents leading to POIs. Prefer world cues over UI markers [Roblox onboarding].
- Map/compass unlocks by visiting (towers, beacons) tie orientation tools to exploration.
- `space.off_route_share` high plus cold telemetry = scenery nobody visits: add a pull or cut the area.

## Resource distribution and risk gradients
All `[synthesis]`.
- Basic survival resources (wood, stone, food, water) within 20-40 s of every spawn or bed location; players must never be starved by geography in the first minutes.
- Value rises with distance from safety and with danger tier. Rare resources sit in one or two regions each, giving every region an economic reason to exist and creating trade/travel.
- Co-locate complementary needs imperfectly: the best ore far from the best fuel creates routes and base-location decisions.
- Cluster, do not sprinkle: resource patches as readable places (a grove, a quarry) rather than uniform noise, so players learn locations.
- Respawn and contention: size patch count for peak players per region; contested rare nodes are a PvP driver, uncontested staples reduce griefing.
- Risk gradient should be legible before commitment: visual tier cues (palette, weather, skulls, enemy silhouettes) at the edge, not after the player is dead.

## Safe versus dangerous regions
- Concentric or directional danger `[synthesis]`: start region safe, danger rising with distance or along an axis (inland, north, downward). Avoid top-tier danger adjacent to spawn without a hard edge.
- Safe nodes (settlements, campfires, respawn points) are refuge with a view out: enclosed back, open front [Appleton 1975]. Space them so a death walk-back is bounded: read respawn -> death hot spot travel time from `rld.py analyze` and death heatmaps; start with under 60-90 s `[synthesis]`.
- Transitions: a threshold (bridge, gate, tree line) plus a cue change marks entry into danger. Give one safe look into the dangerous region before entering.
- Alternate intensity with rest along long routes [Level Design Book].
- PvP survival: safe zones need more than one exit to prevent spawn camping; avoid a single chokepoint between spawn and resources. `player_trap` and `inaccessible_region` findings matter more here because bases and terrain edits create pockets.

## Traversal variety
All `[synthesis]`.
- Vary the verb every few minutes: walk, climb, swim, glide, ride, boat, zipline, teleport. Each region should favour a different traversal.
- Provide three route grades between major nodes: road (safe, slow, readable), direct (faster, harder terrain), secret (fastest, needs knowledge or a tool).
- Slope and climb limits: default MaxSlopeAngle is 89 degrees [Roblox Humanoid], so characters walk up almost anything unless you change it; cliffs meant as edges need real walls, overhangs or a lowered slope limit. Measure with the real character.
- Terrain voxels are 4 studs [Roblox Terrain]: features thinner than that will not hold; bridge gaps and cave mouths need margin. Check `floor_gap` findings on terrain seams.
- Fast travel unlocks after first visit keep early exploration on foot and late play convenient.
- Water, lava and void edges need consistent rules and kill volumes or recovery.

## Environmental storytelling
- Tell small stories with arrangement: a camp, a trail of dropped items, a collapsed bridge with a boat beside it. One readable idea per POI; cause and effect visible in the props `[convention]`.
- Stories should also instruct: scorch marks near a trap, bones before a predator den. This is signifier use, not decoration [Norman 2008].
- Layer history: who built it, what happened, who lives here now. Three props that agree beat thirty that do not.
- Keep storytelling props off the collision-critical path and cheap; instanced repeated meshes cost less than unique ones [Roblox performance docs].

## Roblox streaming constraints
Facts from [Roblox streaming] and [Roblox raycasting] unless tagged.
- `Workspace.StreamingEnabled` sends each client only the content around its character. Defaults: `StreamingMinRadius` 64 studs (highest-priority area), `StreamingTargetRadius` 1024 studs (the furthest the engine tries to stream to). Device memory and network can keep a client below the target.
- Clients cannot see, index or raycast content that is not streamed in. Client raycasts miss unstreamed parts; client scripts will find those instances missing.
- Design consequences:
  - A landmark more than about 1024 studs away is invisible to the player unless handled. Options: set that model's `ModelStreamingMode` to Persistent (always present; keep it very cheap and use sparingly), keep the reveal chain within the target radius, or use a lower-detail stand-in `[synthesis]`.
  - Vistas: at 16 studs/s the default target radius is about 64 s of walking. Plan reveal distances and POI spacing with that horizon in mind.
  - Raising the target radius trades memory and bandwidth for view distance; there is no published budget, so test on low-end phones [Roblox performance docs].
- `ModelStreamingMode`: Atomic streams a model and all descendants in and out together - use for anything scripts treat as a unit (doors, vehicles, puzzle rigs, NPC bases). Persistent models load at join and never stream out - use for global landmarks and essential gameplay anchors only. Leave scenery on the default.
- `StreamOutBehavior` controls whether far content is removed; choose deliberately for memory-limited devices.
- Teleports and fast travel: call `Player:RequestStreamAroundAsync(position)` on the server before moving the character, then move. It is a request with a timeout, not a guarantee `[unverified detail; confirm on the docs page]`, so also keep an Atomic/Persistent landing floor and briefly anchor or hold the character.
- Server sees the whole world. Do authoritative raycasts, line-of-sight and hit validation on the server; client-side long-range checks (sniping, pings, map scans) will miss unstreamed geometry.
- Client scripts: use WaitForChild or streaming-aware signals for world objects; never assume a far instance exists.
- Minimap and world map: bake from the server or from Studio data, not from client-visible parts.
- Spawn areas and safe nodes: keep the essential floor and walls simple and within the 64-stud minimum radius of the spawn point, so arrival never drops players through unloaded ground.
- Studio analysis runs with everything loaded. `rld.py analyze` results describe the full map, not what a client has streamed; validate sightline-dependent design in a Play test with streaming on.

## Workflow
1. Define regions, danger axis and the global landmark set on paper; assign each region its cues.
2. `python scripts/rld.py generate open_world`, then block out large and medium occluders before props.
3. Place spawn, poi, shop, checkpoint (respawn) and objective markers; run `rld.py analyze` with on-foot and fast-travel archetypes; read travel-time tables and fix `unreachable_marker`, `inaccessible_region`, `player_trap`, `floor_gap`.
4. Walk every POI exit and confirm a next attraction is in view, with streaming enabled.
5. Set streaming modes; test teleports; run `rld.py perf` for a static census (not FPS) and test on a low-end device.
6. Playtest unguided; run `rld.py telemetry`; adjust gravity and occluders where heatmaps disagree with intent.

## Metrics and thresholds
All ranges are starting points to tune by playtest. "Rubric" = the `open_world` rule in `templates/rubrics/` (full marks / zero).

| Design intent | Metric or measurement | Suggested starting range |
|---|---|---|
| Fast first hook | travel time spawn -> nearest poi | 15-30 s `[synthesis]`. `trav.spawn_to_objective_mean` is the mean over all poi, shop, pickup and objective markers; rubric full marks 10-60 s |
| Steady discovery | travel time between adjacent poi markers (on foot) | noticeable thing every 20-40 s; medium POI 60-120 s `[synthesis]`; 40 s press figure `[unverified]` |
| Major goals paced | travel time between major POIs | 3-6 min `[synthesis]` |
| Bounded death walk | respawn checkpoint -> death hot spot travel time | < 60-90 s `[synthesis]` |
| Staples near start | spawn -> basic resource patch | 20-40 s `[synthesis]` |
| Whole map usable | `access.reachable_share`; `unreachable_marker`, `inaccessible_region` | >= 0.98 (rubric); 0 unintended |
| No soft locks | `player_trap`, `floor_gap` | 0 |
| Detours pay | `space.dead_ends` with no reward | 0 `[synthesis]`; the rubric counts every dead end (0 / 6), rewarded or not |
| No ignored land | `space.off_route_share` vs telemetry traffic | each cold area has a pull or is cut `[synthesis]` |
| Regions distinct | manual: cues per region; squint test | >= 3 cues `[synthesis]` |
| Chained reveal | manual: attractions visible from each POI exit | >= 1, not all [Nintendo CEDEC 2017] |
| Landmarks survive streaming | distance to landmark vs `StreamingTargetRadius` | <= 1024 studs default, or Persistent [Roblox streaming] |
| Safe arrival | teleport test with streaming on | RequestStreamAroundAsync before move [Roblox streaming] |
| Players go where intended | telemetry traffic/dwell heatmaps | matches gravity plan [Nintendo CEDEC 2017] |

## Common failure patterns
| Symptom | Finding / tool | Fix |
|---|---|---|
| Players do not know where to go | no landmark in view; cold heatmap | Add tiered landmarks; lower an occluder; add breadcrumbs. |
| Everything visible at once, no discovery | manual view check | Add medium occluders between POIs; leave landmark tips visible. |
| Long empty walks | travel-time table gaps > 60 s | Insert minor POIs or resources; add a traversal option. |
| Regions blur together | squint test fails | Strengthen 3+ cues; add a hard edge. |
| Region never visited | traffic heatmap; `space.off_route_share` | Add a unique resource or major POI; open a sightline to it. |
| Deaths clustered at a border | death heatmap | Signal danger tier before the threshold; add a safe overlook. |
| Players fall through world after teleport | streaming test | RequestStreamAroundAsync first; Atomic/Persistent landing; hold character. |
| Distant landmark pops or is missing | distance > target radius | Persistent cheap model, or shorten the reveal distance. |
| Client raycast/ping misses far targets | script review | Move the check to the server. |
| Script errors on far objects | console in Play test | Atomic models; WaitForChild; streaming-aware code. |
| Stuck in terrain pockets | `player_trap`, `inaccessible_region`, `floor_gap` | Fill or open; add recovery. |
| Low-end devices stall | `rld.py perf` (`perf.over_budget`, `perf.baseparts`; rubric 20,000 / 80,000 parts); device test | Reduce Persistent content; simplify hubs; review radius. |

## Review checklist
- [ ] Regions named, each with 3+ identity cues, a landmark, a safe node and a signature resource or threat.
- [ ] Landmark tiers defined; unique silhouettes; at least one attraction visible from every POI exit.
- [ ] Large, medium and small occluders placed; no all-visible plains or blind corridors.
- [ ] POI spacing read as travel time per archetype; cadence varies between dense and sparse.
- [ ] Dead ends and off-route land each have a reward or are removed.
- [ ] Staple resources near spawn; rare resources regional; risk legible before entry.
- [ ] Danger gradient and safe nodes placed; death walk-back bounded; safe zones have multiple exits.
- [ ] Each region favours a different traversal; cliffs meant as edges actually block the real character.
- [ ] Environmental stories readable, one idea per POI.
- [ ] Streaming: Atomic for scripted units, Persistent only for essentials, landmarks checked against target radius, teleports pre-stream, long-range logic on server.
- [ ] Play test with streaming on and on a low-end phone.
- [ ] Reachability findings resolved; telemetry heatmaps compared with the gravity plan.
- [ ] `[synthesis]` and `[unverified]` values treated as tunable starting points.
