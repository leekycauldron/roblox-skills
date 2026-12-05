# Design Fundamentals

Load when: starting a new map, choosing a layout topology, sizing spaces, or judging whether a greybox plays the way the game needs before any art is added.

## Contents
- Source tags used here
- Experience goals and pillars
- Scale from metrics
- Space types
- Routes, loops and shortcuts
- Risk and reward
- Pacing and downtime
- Density
- Verticality
- Choosing a topology from the game
- Generate several candidates, then test
- Greybox-first iteration
- Tool-checked vs human-checked
- Review checklist

## Source tags used here
`[Roblox docs]` engine reference, `[Roblox curriculum]` Creator Hub tutorials, `[Level Design Book]`, `[Bauer]`, `[Luban]`, `[Burkart]`, `[World of Level Design]`, `[Riot]`, `[Blizzard]`, `[BotW CEDEC 2017]`, `[Russell]`, `[PCG book]` - all listed in `sources.md`. `[convention]` = widely used practice. `[synthesis]` = practitioner judgment in this skill, not a sourced fact; treat every `[synthesis]` number as a configurable starting point.

## Experience goals and pillars
Write these down before placing a part. They are the test every later decision is judged against.

1. **Player experience statement** (one sentence): who the player is, what they do every 10 seconds, what they should feel. Example form: "Two teams of N trade short fights over one contested point; a comeback is always possible."
2. **Three to five pillars**: short, falsifiable properties, e.g. "no fight lasts longer than the respawn walk", "every route is learnable in two rounds", "readable on a phone".
3. **One geometric goal for this map**: a single spatial idea the map explores (a height split, a long cross view, a rotating centre). One strong idea per map keeps a map pool distinct [Riot].
4. **Anti-goals**: what the map must not do (spawn camping, sniping the full length, mandatory precision jumps on mobile).
5. **Game profile JSON**: player count, team count, mode, movement values, weapon ranges, target round length. `python scripts/rld.py metrics` derives door widths, jump reach and lane lengths from it; every later tool reads it.

Decision rule: if a proposed space, route or prop cannot be linked to a pillar, cut it or mark it decor-only [synthesis].

## Scale from metrics
Size everything as a multiple of the player, not by eye [Level Design Book] [Bauer].

**Measure first.** Default avatar height and width are not published and experiences change scale, so measure the real character in Play mode with the `playtest_probe` tool (size, speed, jump apex, running-jump reach); `probe` reads the configured settings in Edit mode. Call the results **W** (collider width) and **H** (standing height). The common case is roughly W = 2, H = 5 studs; use that only as an example.

Engine defaults [Roblox docs]: WalkSpeed 16 studs/s, JumpPower 50 with UseJumpPower true, JumpHeight 7.2 studs, Gravity 196.2, MaxSlopeAngle 89 deg, FieldOfView 70 (vertical), 1 stud = 0.28 m. A default place was checked in Studio with CharacterUseJumpPower = true and JumpPower 50, so the effective default apex is about 6.4 studs, not 7.2; 7.2 applies only when JumpHeight drives the jump. The greybox tutorial quotes a 5-stud jump. Probe it in the project; never assume.

| Quantity | How to get it | Example (W=2, H=5, defaults) |
|---|---|---|
| Time-to-distance | distance = speed x seconds | 10 s walk = 160 studs |
| Flat jump reach | speed x 2 x sqrt(2 x apex / Gravity), apex as measured | about 8.2 studs at the default JumpPower 50 (8.7 only if JumpHeight 7.2 drives the jump) |
| Combat door / hall width | Roblox tutorial floor | >= 10 studs = 5W [Roblox curriculum] |
| Wall height | Roblox tutorial floor | >= 10 studs = 2H [Roblox curriculum] |
| Build grid | snap increment | 5 studs [Roblox curriculum] |
| Jump-proof ledge | measured apex + margin | > 6.4 studs by default (> 7.2 with JumpHeight); add a buffer, never sit on the threshold [synthesis] |

Rules:
- Run `metrics` once per game profile and build from its output; rerun when WalkSpeed, JumpPower / JumpHeight, vehicles or abilities change.
- Keep a dead zone around every capability threshold (a gap is either clearly makeable or clearly not). Gaps within a few percent of maximum reach feel random across devices and frame rates [synthesis].
- Third-person cameras need more room than the character: tight interiors that fit the collider still fail when the camera clips. The 10-stud minimum above is a camera-driven number as much as a collider one [synthesis].
- Distances are designed in seconds first, studs second: decide "spawn to first contact = T seconds", then convert [Bauer] [Level Design Book].

## Space types
Name the job of every space; unnamed space is usually wasted space [synthesis].

| Type | Job | Typical signature in `analyze` |
|---|---|---|
| Spawn / safe zone | Orient, choose a route, no enemy view | spawn.visible_share_max near 0; at least 2 exits [Roblox curriculum] |
| Corridor / connector | Move players, limit choices, hide transitions | high space.corridor_share, short sight lines |
| Arena / combat pocket | Hold a fight; cover, several entries | <= 3 entrances per pocket in the Roblox sample [Roblox curriculum] |
| Objective room | Attack/defend focus | 1-2 entrances per defended objective [sources.md section 5] |
| Chokepoint | Forces contact, sets tempo | `chokepoint` finding, space.chokepoints |
| Open zone / crossing | Risky transit, long views | >= 2 entries [sources.md section 5]; `exposed_crossing`, sight.open_area_share |
| Vantage / power position | Reward with view or height | `dominant_position`, high exposure outward |
| Refuge / downtime pocket | Recover, regroup, shop | low sight.exposure_median locally |
| Landmark / vista | Orientation, reveal | not in `analyze`; see `wayfinding.md` |

Alternate types along any route: narrow then wide, enclosed then exposed. A map made of one type has no rhythm [Level Design Book].

## Routes, loops and shortcuts
- **Minimum choice**: every important destination reachable by at least two routes that differ in length, exposure or skill [Level Design Book]. Check space.route_diversity_min.
- **Loops over dead ends**: a loop lets a player keep moving and re-engage; a dead end stops flow and traps. Dead ends are acceptable only when they hold a reward or a deliberate ambush risk. Check space.loops, space.dead_ends, and `dead_end` / `player_trap` findings.
- **Flank routes** should cost more time than the direct route, or the direct route dies. Read trav.flank_ratio_mean; a ratio near 1 means the flank is free, a very high ratio means nobody takes it [synthesis].
- **Shortcuts** are earned (skill jump, unlock, one-way drop) and must be an intended part of the route graph. `mobility_shortcut` findings flag key routes that one archetype covers in <= 60% of the base archetype's time (jump reach, dash, flight, teleport); decide whether each is intended.
- **One-way moves** (drops, slides) add direction and pace; verify they cannot strand a player (`player_trap`, `unreachable_marker`).
- **Symmetry of travel**: in competitive modes both sides should reach contested space in comparable time [Bauer]. Check trav.asymmetry_max and `unequal_traversal`; fix geometry or spawn position, not by hand-waving.
- **Chokepoints** need an answer: a second route, cover on approach, or a time cost for holding it [World of Level Design]. A choke with no alternative is a stalemate generator.

## Risk and reward
Pair every advantage with an exposure or time cost [Level Design Book] [synthesis].

| Advantage offered | Cost to attach |
|---|---|
| High ground / long view | Few covers on top, visible silhouette, slow or exposed access |
| Shortest route | Crosses an open zone (`exposed_crossing`) |
| Strong pickup / objective | Central, visible from several entries |
| Safe flank | Longer travel (flank ratio > 1) |
| Skill shortcut | Failure costs time, not a round |

Rules: a position that is both safest and strongest is a `dominant_position` finding - add a counter route, lower its cover, or open a sight line onto it. Keep key high ground stable and legible across iterations so players can learn it [Blizzard]. Never make the reward invisible: the player must see what the risk buys before committing [synthesis].

## Pacing and downtime
- Pacing is alternation of intensity, not constant intensity [Level Design Book] [Russell]. Plan a beat chart per route: orient -> travel -> approach -> contact -> resolve -> recover.
- **Time to first contact** sets the round tempo. Read trav.contact_seconds and trav.spawn_to_objective_mean; pick the target from the game profile (respawn time, round length, time-to-kill). A respawn walk much longer than a fight makes deaths feel expensive; much shorter makes kills meaningless [synthesis].
- **Downtime is designed**: safe pockets after high-exposure crossings, a breath before the objective, spawn areas with a view of the choice ahead.
- Non-combat genres: obby = teach, test, twist, rest per stage group; simulator = effort then payoff per zone; open world = points of interest spaced so something new is always in view and one reveal leads to the next [BotW CEDEC 2017]. Specific cadence numbers for these genres are not sourced; set them from playtests [synthesis].
- Check pacing with `telemetry` (where players die, idle, quit a route) once real sessions exist; before that, time routes by walking them in Play mode.

## Density
Density = meaningful decisions and occluders per unit of travel, not prop count.

- Cover: read space.cover_density and space.max_cover_distance. Convert the maximum cover-to-cover gap to seconds of exposed running at WalkSpeed and judge it against weapon lethality in the profile [synthesis].
- Mix of ranges: sight.close_quarters_area_share vs sight.open_area_share should match the weapon set; sight.longest must not exceed the longest intended engagement range (`long_sightline` finding).
- Deliberately coverless lanes are valid as high-risk crossings if alternatives exist; the Roblox sample leaves its cross lanes open on purpose [Roblox curriculum].
- Player count scales area: too few players per area means no contact, too many means no downtime. Derive lane lengths from `metrics`, then verify with contact time, not with area alone [synthesis].
- Too dense reads as noise; on phones small occluders vanish. Prefer fewer, larger, clearly shaped pieces [synthesis].

## Verticality
- Use height for a reason: view advantage, route separation, landmarking, or a skill test. Height without a route job is decoration.
- Every elevated position needs at least two ways up or one way up plus a counter sight line [synthesis]; otherwise expect `dominant_position`.
- Plan containment for the most mobile character or tool first (highest jump, dash, vehicle, glider), then confirm slower movers still have routes [Blizzard]. `mobility_shortcut` (too fast) and `archetype_blocked` / `unreachable_marker` (cannot get there) findings report both failure directions.
- Default MaxSlopeAngle is 89, so almost any slope is walkable unless the project lowers it [Roblox docs]. Do not rely on steepness to block players; use height above jump reach or a MapBoundary volume.
- A jumping character briefly raises its head by the jump height, and a third-person camera sits above the head: a wall of exactly 2H does not guarantee a sight block. Test with `screen_capture` in Play mode [synthesis].
- Falls: decide per drop whether it is free, costly or lethal and make the three look different (see `wayfinding.md`).

## Choosing a topology from the game
Do not default to three lanes. Three-lane is one option that suits symmetric two-team modes; the Roblox laser-tag sample uses it [Roblox curriculum]. Choose from the verbs, team structure and objective.

| Game situation | Topologies to shortlist | Why |
|---|---|---|
| 2 teams, symmetric objective | lanes, mirrored arena, figure-8 | fair travel time, clear fronts [sources.md section 5] |
| Attack / defend | funnel to objectives with 1-2 entries each, connector between sites | defenders rotate, attackers choose [sources.md section 5] |
| Free-for-all | ring or figure-8 loops, no dead ends, many spawns | constant motion, no back line [synthesis] |
| King of the hill / control | central hub ringed by connected rooms (`hub_spoke` template), layered rings | all routes converge, flanks are rings [synthesis] |
| Obby / platformer | linear gauntlet with checkpoints, optional branches | skill curve along one axis [Roblox curriculum: progressive gaps] |
| Racing | closed circuit or point-to-point; see `racing` command | racing line and width rule the layout |
| Simulator / tycoon | hub with gated zones | progression visible from the hub [synthesis] |
| Open world / exploration | landmark field with occluders and chained reveals | curiosity pulls the route [BotW CEDEC 2017] |
| Social / roleplay | districts around nodes | meeting places first, routes second [synthesis] |

Procedure: list the game's verbs and win condition -> shortlist 2-3 topologies -> sketch each as a node graph (spaces = nodes, routes = edges, with seconds on edges) -> reject any that break a pillar -> generate candidates for the survivors.

## Generate several candidates, then test
One layout proves nothing; compare several under the same measurements. Generate-and-test is the standard search-based approach to layout generation [PCG book].

1. `python scripts/rld.py generate <template>` / `candidates --templates ... --seeds ...` to produce N layouts for the chosen topologies from the game profile (aim for 3-6 distinct ones, not parameter jitter of one) [synthesis]. Templates: `lanes`, `arena_ffa`, `hub_spoke`, `circuit`, `obby_linear`, `sim_hub`, `open_world`.
2. `candidates` audits, scores against the genre rubric and ranks them (`candidates.md`, `candidates.json`). For one layout: `analyze` -> `analysis.json`, `report.md` and SVG heatmaps, then `score --rubric <genre>`. `compare` takes two analysis files and shows which metrics separate them.
3. Read findings, not just the score: a high score with an `exposed_spawn` or `unreachable_marker` is still broken.
4. Pick one, or merge the best region of two and re-run. Record why the losers lost in the written report.
5. Scores are proxies. A candidate wins only after a human walks it (step 11).

Rubric rule: a category with no measured values is left unscored and lowers coverage (the overall score is withheld below 70% coverage); never read a missing metric as a pass, and say which checks were script-verified and which were hand-traced [synthesis].

## Greybox-first iteration
Greybox before art and scripts [Roblox curriculum]; playtest at every step [Roblox curriculum] [Level Design Book].

1. Build the winning candidate in Studio with the `build_layout` tool (WRITES: needs the user's go-ahead) under `Workspace/<Parent>/<MapName>/{Gameplay, Decor, Markers, Boundary}`, plain parts on the 5-stud grid, markers in `Markers` with the skill's tags (MapSpawn, MapObjective, MapCover, MapBoundary).
2. `screen_capture` from spawn eye height and top-down; `inspect_instance` / `search_game_tree` to confirm structure.
3. Run the `export` tool and `analyze` the result (confirm sightline and spawn findings with `verify`); fix blocking findings (unreachable_marker, player_trap, exposed_spawn) first, balance findings second.
4. Human walk: time spawn-to-contact per side, try to break out, try the mobile layout.
5. Change one thing at a time; `compare` before/after so a fix that moves another metric is caught.
6. Freeze the layout only when blocking findings are zero and a human playtest agrees with the pacing targets. Art passes start after the freeze (see `environmental-art.md`).

Greybox colour code [convention]: neutral walkable floor, darker walls, one accent per team/region, a distinct colour for hazards and for unfinished ideas. Keep it readable; do not start texturing "just this room".

## Tool-checked vs human-checked
| Automated proxy (scripts / raycasts) | Needs human perception or play |
|---|---|
| Sight line lengths, exposure, open vs close share | Whether a fight feels fair or fun |
| Reachability, traps, dead ends, loops, chokepoints | Whether routes are understood without a map |
| Spawn visibility, travel time and asymmetry | Whether pacing has tension and relief |
| Jump gap feasibility from kinematics | Whether a jump feels good on touch controls |
| Cover density and max cover gap | Whether cover reads as cover at a glance |
| Candidate ranking by `score` / `compare` | Whether the map has a memorable identity |

## Review checklist
- [ ] Is there a written experience statement, 3-5 pillars and one geometric goal for this map?
- [ ] Were W and H measured from the real character, and was `metrics` run on the current game profile?
- [ ] Are all doors, halls, walls and gaps expressed against W, H and measured jump reach, with no value sitting on a capability threshold?
- [ ] Does every space have a named type and job?
- [ ] Does every important destination have at least two differentiated routes (space.route_diversity_min)?
- [ ] Is every dead end either removed or justified by a reward (space.dead_ends, `dead_end`, `player_trap`)?
- [ ] Does each advantage carry a visible cost, with no unanswered `dominant_position`?
- [ ] Do trav.contact_seconds and trav.asymmetry_max match the pacing and fairness targets in the profile?
- [ ] Is sight.longest within the intended maximum engagement range?
- [ ] Is every spawn hidden from enemy positions with at least two exits (spawn.visible_share_max, `exposed_spawn`)?
- [ ] Was the topology chosen from a shortlist justified by the game's verbs, not defaulted to three lanes?
- [ ] Were at least three distinct candidates analyzed and compared before one was built?
- [ ] Are blocking findings at zero before the layout freeze?
- [ ] Has a human walked the greybox in Play mode, including a touch-control pass, and do the results agree with the metrics?
