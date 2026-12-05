# Multiplayer FPS maps (competitive and arena shooters)

Load when: designing, auditing or tuning a team or free-for-all shooter map - lanes, spawns, sightlines, cover, objectives, rotations, or a small instant-respawn arena.

## Contents
- What the tools can and cannot tell you
- Fix these inputs before drawing anything
- Topologies and when each fits
- Timing both teams to first contact
- Engagement distances and sightlines
- Cover rhythm
- Flanks and rotation times
- Spawn systems and spawn-camp prevention
- Objectives and entrances
- High ground and counterplay
- Encounter frequency vs player count
- Small fast Roblox arena shooters
- Templates and workflow
- Metrics and thresholds
- Common failure patterns
- Review checklist

## What the tools can and cannot tell you
- `python scripts/rld.py analyze layout.json --profile profile.json --out out/` writes `analysis.json` with metrics and findings. It measures geometry: lines of sight, walk times, cover spacing, graph structure.
- Geometric visibility is not weapon effectiveness. A 300-stud line is harmless with shotguns and oppressive with hitscan rifles. Always read `sight.*` against `combat.short_range / mid_range / long_range / max_sightline` in the profile, and set those from the real weapon stats (falloff, spread, projectile speed).
- The analyzer does not model aim skill, latency, sound, team coordination, abilities chained together, or mobile vs PC input. Human multiplayer playtests at the target player count remain required before calling a map balanced. Treat a clean report as "no geometric red flags", nothing more.
- Check the metric definitions and units in `scoring-rubrics.md` before comparing against the ranges in "Metrics and thresholds".

## Fix these inputs before drawing anything
1. Measure the real character: width W, height H, crouch height if any, walk and sprint speed, jump height (`playtest_probe` in Play mode). Roblox defaults: WalkSpeed 16 studs/s, JumpPower 50 with UseJumpPower true (apex about 6.4 studs; JumpHeight 7.2 applies only when it drives the jump), Gravity 196.2, FieldOfView 70 [Roblox docs]. Avatar size is not published - measure it. Worked example used below: W = 4, H = 5.5 studs (an assumption, replace with your measurement).
2. Write the profile: weapon ranges, `players.max / typical`, `respawn.mode`, `respawn.protection_seconds`, one `archetypes[]` entry per distinct movement kit.
3. Decide mode and win condition first; topology follows from it ("Topologies and when each fits").
4. Express every distance as time (distance / speed) or as multiples of W and H [Level Design Book]. Numbers from other engines are converted to seconds or player multiples, never pasted in as studs.

Time-to-distance at default speed: 5 s = 80 studs, 10 s = 160 studs, 20 s = 320 studs. Recompute if the game sprints.

## Topologies and when each fits
| Topology | Shape | Fits | Weak when | Template |
|---|---|---|---|---|
| Lanes | 2-3 roughly parallel routes between team bases, joined by cross connectors [Level Design Book] | Team deathmatch, CTF, beginner-readable team modes; the Roblox laser-tag sample is three lanes with mirrored halves [Roblox curriculum] | Lanes never connect (three separate duels) or connect so often the lanes vanish | `lanes` |
| Connector / pivot | Several routes meet in a contested middle space that lets its holder rotate quickly [Level Design Book] | Control point, king of the hill, bomb modes that want one readable fight | The pivot has one entrance per team: becomes a meat grinder | `hub_spoke` |
| Figure-8 | Two loops sharing one crossing [Level Design Book] | Small team or FFA maps wanting constant flow and no dead ends | Crossing is sniper-visible from both loops; nobody leaves it | Hand-author (no template; `arena_ffa` is the nearest start) |
| Arena ring | Loop around a central feature with short spokes and level changes [convention] | FFA, duels, pickup-driven play | Ring is too long for the player count; players orbit without meeting | `arena_ffa` |
| Asymmetric attack / defend | Defender spawn close to sites, attackers choose among routes, sites linked by a defender rotation [Bauer 2004] | Bomb, payload-like, assault modes with side swap | No side swap, or attackers have one route per site | Hand-author (start from `lanes` and break symmetry) |

Rules that apply to all:
- Any open zone needs at least 2 entries [Bauer 2004]. A room with one door is a dead end unless it is a deliberate spawn room or a risk/reward pocket.
- Prefer loops to dead ends; `space.loops` >= 1 per major area, `space.dead_ends` near zero in the combat zone [synthesis].
- Mirror or rotate symmetric maps, then differentiate halves with team colour and distinct landmarks so players know which side they are on [Roblox curriculum].
- `circuit` (a racing loop), `obby_linear`, `sim_hub` and `open_world` are not shooter templates.

## Timing both teams to first contact
Goal: both teams reach the intended contact line at the same moment, with their first cover already in reach [Level Design Book].

Procedure:
1. Mark spawn markers, objectives and the intended contact line on each route.
2. Run `analyze`. Read `trav.contact_seconds`, `trav.spawn_to_objective_mean`, `trav.spawn_to_objective_max`, `trav.asymmetry_max`.
3. Symmetric modes: per-route arrival times should match between teams. Fix `unequal_traversal` by moving a spawn or lengthening the faster route, not by adding random obstacles.
4. Asymmetric modes: defenders should reach each site before attackers by enough time to take a position, but not so early that they can push into attacker spawn. Start with a lead of 2-4 s and tune [synthesis].
5. A commonly quoted competitive band for spawn-to-objective is roughly 8-12 s [synthesis; recalled from the Level Design Book, not a fact listed in `sources.md`]; treat that as a starting band for round-based modes, shorter for instant-respawn arenas ("Small fast Roblox arena shooters").
6. If the game has sprint or mobility archetypes, the analyzer reports per-archetype times; check the fastest archetype cannot reach the enemy spawn exit before the slowest enemy leaves it (`spawn_rush`, `instant_contact`).

## Engagement distances and sightlines
- Decide the intended mix first. Example intent for a rifle-centric game: most fights at mid range, a few long lanes, close-quarters pockets on flanks [synthesis].
- Read `sight.share_short / share_mid / share_long / share_over_long` and `sight.longest`. `share_over_long` is geometry no weapon in the profile uses well: usually waste or an unanswerable sniper lane.
- Every weapon class needs places where it is the right tool: close pockets for shotguns and melee (`sight.close_quarters_area_share`), mid lanes for rifles, at least one but few long lines for precision weapons [Bauer 2004 principle; proportions are synthesis].
- A long sightline is acceptable when (a) it has an answer route that avoids it, (b) the far end has cover, and (c) it does not include a spawn exit or an objective plant spot. Otherwise treat `long_sightline` as a defect.
- Break lines with offset doorways, S-bends, height breaks or a full-height prop, not with fog. Walls must actually block: the Roblox sample uses walls at least 10 studs high so a jumping player cannot see over [Roblox curriculum]. General rule: full cover >= H + measured jump apex (example: 5.5 + 6.4 = 11.9 studs at the default JumpPower 50) if peeking by jump is unwanted [synthesis].
- `sight.exposure_median` and `sight.exposure_p90` describe how many other positions can see a typical and a worst-case position. A high p90 with a low median means a few terrible spots: find them via `exposed_area` findings.
- `sight.indoor_area_share` and `sight.open_area_share` should both be non-trivial unless the theme demands otherwise; contrast gives weapon variety [synthesis].

## Cover rhythm
- Cover should come in a rhythm: a player crossing the map moves cover-to-cover in short exposed dashes, with occasional deliberate open crossings that cost risk [Level Design Book].
- Start with a dash of at most 2-3 s between usable cover on main routes (32-48 studs at default speed) [synthesis]. `space.max_cover_distance` is the farthest any playable cell is from cover, so about half that gap: 16-24 studs.
- The Roblox sample deliberately leaves cross lanes without cover so that changing lane is a risk [Roblox curriculum]. Keep `exposed_crossing` findings that are intentional; mark them in the layout notes so later passes do not "fix" them.
- Cover sizes in player multiples [convention]: low cover about 0.5-0.6 H (crouch or partial), full cover >= 1.2 H, width >= 1.5 W so a strafing player is hidden. Example: 3-stud low wall, 7-stud+ crate, 6 studs wide.
- Avoid cover that only helps one side (visible from behind for one team). Mirror cover orientation with the map symmetry.
- `space.cover_density` too high makes sightlines unreadable and favours campers; too low makes spawn-side weapons dominant. Tune by playtest.
- Doors and halls: at least 10 studs wide in the Roblox sample [Roblox curriculum]; that is 2.5 W in the worked example. Narrower passages become grenade and area-damage traps.

## Flanks and rotation times
- Every main route needs a flank that costs more time but less exposure. `trav.flank_ratio_mean` is flank time over direct time; start at 1.3-1.8 [synthesis]. Below ~1.2 the flank is just another main lane; above ~2.5 nobody takes it.
- `trav.routes_min` >= 2 between any spawn and any objective; `space.route_diversity_min` shows whether those routes are really distinct or share a choke.
- Rotations: in bomb-style modes, defenders must be able to move between sites in time to matter. A rule of thumb is no more than about 10-20 s against a 60 s fuse [synthesis; recalled from Bauer, not a fact listed in `sources.md`], i.e. roughly one sixth to one third of the fuse. Scale by your own fuse or capture time, not by the raw seconds.
- A rotation route should not cross the attackers' main approach in the open, or rotating is suicide and sites play as isolated maps.
- Chokepoints are required for defensible objectives but each needs a bypass. `space.chokepoints_major` counts major `chokepoint` findings (a passage <= 6 studs wide that is the only connection on a key route): aim for none [synthesis].

## Spawn systems and spawn-camp prevention
| System | Use for | Geometry rules |
|---|---|---|
| Team rooms | Round-based and team modes | Enclosed or walled-off area; 2 exits minimum, facing different lanes [Roblox curriculum]; no line of sight from enemy-reachable ground into the room or onto exits; exits not visible from one single enemy position |
| Wave spawn | Objective modes with timed respawn | Same as team rooms, plus a forward spawn only if it cannot see the objective |
| FFA dynamic | Deathmatch, instant respawn | Many points spread over the map, chosen at runtime by distance and line of sight to enemies |

Checks:
- Count: provide 2-3x as many spawn points as players [Burkart] (single source; treat as a floor for FFA). `spawn_count` flags fewer spawn points than `players.max`.
- `spawn.visible_share_max`: share of the map that can see the worst spawn; lower is safer. `exposed_spawn` and `spawn_sees_spawn` must be fixed, not waived.
- `spawn.enemy_los_seconds_min`: shortest time before an enemy can have line of sight to a fresh spawn; should exceed `respawn.protection_seconds` plus about 1 s of orientation [synthesis].
- `spawn.enemy_reach_seconds_min`: shortest enemy travel time to a spawn. If it is below your respawn delay, spawn rushing is trivially repeatable (`spawn_rush` is raised under 6 s by default).
- `spawn.exits_min` >= 2 (`spawn_single_exit`).
- FFA: `spawn.p_any_safe` is the share of 300 seeded random enemy placements in which at least one spawn is unseen and >= 30 studs from every enemy; start >= 0.95 [synthesis] (`dynamic_spawn_unsafe` is raised below 0.9). Enemies default to `players.typical` - 1; for the full-server case pass `analyze --options` with `{"spawns": {"enemies": N}}`, N = `players.max` - 1. `dynamic_spawn_unsafe` and `spawn_clustering` mean points are too few or too bunched.
- Non-geometric protections (invulnerability, one-way doors, spawn turrets) hide bad geometry rather than fix it; add them after the layout passes.
- Face spawns toward the first decision, with the exits visible on spawn.

## Objectives and entrances
- Each defended objective gets 1-2 attacker entrances, and one defender position should be able to watch both [World of Level Design]. A third entrance usually needs a second defender; decide on purpose.
- Combat pockets in the Roblox sample have at most 3 entrances [Roblox curriculum]; more than that and a holder is always shot from behind.
- Put the objective itself off the main sightline, with cover within one dash, and at least one position that sees the objective from outside the room for retakes [synthesis].
- Neutral objectives (control, flag at mid) sit equidistant in time from both teams: verify with `trav.asymmetry_max`, not by eye.
- CTF: flag room has 2 exits; the carrier's shortest escape should pass at least one defensible choke so defenders can recover [synthesis].
- Attackers need a staging area just outside each entrance that defenders cannot see into [Bauer 2004 principle].

## High ground and counterplay
- High ground gives vision and head-height cover. Every power position needs at least two of: a second access route, a flank that sees it from behind or the side, no overhead cover against lobbed weapons, a limited view (cannot see both the objective and a spawn exit) [synthesis].
- `sight.dominant_positions` and `dominant_position` findings list elevated positions that see >= 30% of samples from >= 5 studs above them with no equal-height line back onto them. Keep at most one or two per side, each with a listed counter.
- Height should cost time: reaching the perch should take longer than the ground route it overlooks.
- Ramps and stairs are readable from a distance; ladders and truss climbs leave the climber defenceless. Use climbs for flanks, ramps for main access [convention].
- If a higher-jumping or faster archetype gets somewhere in <= 60% of the base archetype's time, the analyzer reports `mobility_shortcut`; either endorse it and mirror it, or raise the ledge beyond that archetype's reach with margin. The default jump apex is about 6.4 studs (JumpPower 50): probe it.

## Encounter frequency vs player count
- Map size is set by time between fights, not by area. Target: a respawning player finds a fight within roughly the same time as the spawn-to-objective band for the mode [synthesis].
- Too large for the count: long `trav.contact_seconds`, players wander. Too small: `instant_contact`, spawns always seen, `spawn.p_any_safe` collapses.
- Check both `players.typical` and `players.max` (spawn simulation `enemies` option, `spawn_count`). Roblox servers are often part-full; a map tuned only for max feels empty at typical.
- Scaling options: close a lane or wing with a gate at low counts, or ship size variants. Do not scale by widening corridors only.
- More players need more routes, not just more floor: add a lane or a vertical layer before adding length [synthesis].

## Small fast Roblox arena shooters
A distinct case: instant or near-instant respawn, short time-to-kill, rotating weapons, 8-16+ players, many on mobile. No published map-design source exists for games of this kind; everything here is `[synthesis]`.
- Time to first contact after respawn: about 3-6 s. The fun is fight density, so walk time is cost.
- Dynamic spawns everywhere, 2-3x player count at least [Burkart], several per room, each facing an exit, none in a corridor mouth.
- Because weapons change per life, no single range may dominate: aim for a real three-way mix in `sight.share_*` and keep `sight.longest` near `combat.long_range`, not `max_sightline`.
- Many small loops, no dead ends, 2-3 height levels reachable by ramps and jumps; a kill should rarely be more than one room from the next fight.
- Spawn protection is short, so `spawn.enemy_los_seconds_min` matters more than `enemy_reach_seconds_min`.
- Keep geometry chunky and readable: wide doors (>= 10 studs [Roblox curriculum]), few thin props, strong silhouette contrast. Touch-aim players lose fights to visual noise.
- Symmetry is optional in FFA; evenness of spawn safety is not.

## Templates and workflow
1. `python scripts/rld.py generate <template> --profile profile.json --out layout.json`: `lanes` (mirrored team lanes with cross connectors, sight baffles and an optional mezzanine), `arena_ffa` (ring arena with a contestable centre deck and perimeter spawn pockets), `hub_spoke` (central objective hub ringed by connected rooms with offset doors). Or `candidates` to generate, audit and rank several.
2. Edit the generated `layout.json`: set spawn and objective markers, cover, heights.
3. `analyze` with the profile; fix findings in this order: reachability (`unreachable_marker`, `inaccessible_region`, `player_trap`), spawns, timing, sightlines, cover.
4. Greybox in Studio (`build_layout`, with the user's go-ahead), measure again in-engine (`export`, `sightlines`, `verify`), playtest with humans, iterate.
Hand-author instead when the mode is asymmetric, when the theme dictates the footprint, when vertical layering is the core idea, or when the template would need more than about half its geometry replaced.

## Metrics and thresholds
All ranges are starting points to tune by playtest, not pass/fail law. Where a row names a rubric default, it is the `competitive_shooter` rule in `templates/rubrics/` (full marks / zero); a design target that differs is deliberate and said so.

| Design intent | Metric | Suggested starting range |
|---|---|---|
| Teams meet at the contact line together | `trav.asymmetry_max` | As close to zero as the grid allows in symmetric modes; investigate anything a player would notice (about 1 s) [synthesis] |
| Time to objective, round-based | `trav.spawn_to_objective_mean` | 8-12 s [synthesis] |
| Time to first fight | `trav.contact_seconds` | Rubric default 5-12 s; instant-respawn arenas target 3-6 s, shorter than the rubric on purpose (walk time is pure cost there) [synthesis] |
| Site rotation for defenders | route time between objectives | <= 1/6 to 1/3 of fuse (10-20 s of 60 s) [synthesis] |
| Route choice | `trav.routes_min`, `space.route_diversity_min` | >= 2 distinct is the floor [Bauer 2004 for open zones; synthesis for routes]; the rubric gives full marks at 3 and zero at 1 |
| Flank is a real trade | `trav.flank_ratio_mean` (alternative time / best time) | 1.3-1.8 [synthesis]; the rubric scores 1.1-1.6 as full marks, so a 1.7-1.8 flank loses a little score by design |
| No unusable sniper lanes | `sight.longest`, `sight.share_over_long` | longest <= `combat.max_sightline`; over-long share near 0 [synthesis] |
| Range mix matches arsenal | `sight.share_short / mid / long` | Mid largest for rifle games; no bucket under ~0.15 for mixed arsenals [synthesis] |
| Cover-to-cover dash | `space.max_cover_distance` | Dash <= 2-3 s, i.e. no cell more than about 16-24 studs from cover [synthesis]; rubric: 16 studs full marks, 40 zero |
| Deliberate risk when changing lane | `space.exposed_crossings` | >= 1 per cross connector, intentional [Roblox curriculum]. The rubric counts every one against cover (0 full marks, 3 zero): record the intended ones and accept or re-weight |
| Spawn exits | `spawn.exits_min` | >= 2 [Roblox curriculum] |
| Spawn point count | count vs `players.max` | 2-3x players [Burkart] |
| Spawn not watched | `spawn.enemy_los_seconds_min`, `spawn.visible_share_max` | LOS time > `respawn.protection_seconds` + 1 s [synthesis]; rubric: 10 s full marks, 4 s zero; visible share 0.05 full marks, 0.25 zero |
| FFA always has a safe spawn | `spawn.p_any_safe` | >= 0.95 with enemies set to max players - 1 [synthesis] |
| Objective is defensible, not a fortress | entrances per objective | 1-2 [World of Level Design]; <= 3 per combat pocket [Roblox curriculum] |
| Passage width | door / hall width | >= 10 studs [Roblox curriculum] (~2.5 W in the example) |
| Power positions are contestable | `sight.dominant_positions` | <= 1-2 per side, each with a counter route [synthesis]; the rubric gives full marks only at 0 and zero at 2 |
| Everything is reachable | `access.reachable_share`, `access.unreachable_markers` | >= 0.98 (prop tops lower it; read with the findings); 0 unreachable markers |

## Common failure patterns
| Symptom in play | Finding type | Fix |
|---|---|---|
| Killed seconds after spawning | `exposed_spawn`, `spawn_sees_spawn`, `dynamic_spawn_unsafe` | Wall or turn the spawn, add an offset exit, add spawn points out of sight |
| One team pinned in base | `spawn_single_exit`, `spawn_rush` | Second exit to a different lane; lengthen enemy path to the exit; block the view onto exits |
| One side wins the first fight every round | `unequal_traversal` | Equalize route times; move spawn or contact cover |
| Fight starts before players orient | `instant_contact` | Enlarge the map or add an occluder between spawns; push spawns back |
| A sniper controls the whole lane | `long_sightline`, `dominant_position` | Break the line with an offset or height change; add a flank onto the perch |
| Nobody crosses the middle | `exposed_area`, `exposed_crossing` | Add mid cover at dash spacing, or keep it open and add a covered alternative |
| Every fight at one door | `chokepoint` | Add a bypass with flank ratio 1.3-1.8; widen the door |
| Campers in a back room | `dead_end` | Add a second entry or remove the room |
| Players stuck in a pit or behind props | `player_trap`, `inaccessible_region`, `unreachable_marker` | Add an exit ramp, kill volume, or fill the gap |
| A mobile archetype skips a lane | `mobility_shortcut` | Endorse and mirror it, or raise/extend geometry past reach |
| FFA respawns bunch together | `spawn_clustering`, `spawn_count` | Spread points, raise count to 2-3x players |
| A class cannot use part of the map | `archetype_blocked` | Add a ramp or alternative, or mark the area as intentionally class-specific |

## Review checklist
- [ ] Character measured; profile ranges come from real weapon stats.
- [ ] Topology chosen for the mode and stated in the layout notes.
- [ ] Per-route arrival times match (symmetric) or follow the intended defender lead (asymmetric).
- [ ] Every open zone and objective has >= 2 entries; objectives have 1-2 attacker entrances.
- [ ] Sightline shares match the arsenal; no line beyond `combat.max_sightline`; each long line has an answer.
- [ ] Cover dash on main routes within the chosen limit; open crossings are deliberate and recorded.
- [ ] Each main route has a flank with a sensible time cost.
- [ ] Spawns: >= 2 exits, not visible to enemies, 2-3x count in FFA, safe at `players.max`.
- [ ] Dominant positions listed with their counters.
- [ ] No `player_trap`, `unreachable_marker` or unintended `mobility_shortcut` left open.
- [ ] Spawn safety checked at `players.typical` and `players.max` (`enemies` option).
- [ ] Human multiplayer playtest done; ranges above re-tuned from what was observed.
