# Hero shooter maps (casts with different movement and range)

Load when: the game has characters or classes that differ in speed, jump, flight, dash, teleport, grapple, melee vs ranged reach or area abilities, and the map must stay fair and readable for all of them.

## Contents
- Scope, sources and tool limits
- Describe the cast in the profile
- Per-archetype analysis loop
- Melee vs ranged viability
- Mobility characters and shortcuts
- Flyers, ceilings and containment
- Teleports and blinks
- Grapples
- Area abilities vs room size and choke width
- Escape routes
- Power positions and contestability
- Objective geometry: payload, push, control
- Templates and when to hand-author
- Metrics and thresholds
- Common failure patterns
- Review checklist

## Scope, sources and tool limits
- Read `multiplayer-fps.md` first; everything there (timing, spawns, cover, entrances) still applies. This file adds what changes when players do not share one movement kit.
- Sourced principles are limited: give each map one clear geometric idea [Riot, Split]; plan boundaries around the most mobile character first [Game Developer 2018, Overwatch]; keep key high ground stable and differentiate mirrored halves with warm/cool colour [Blizzard OW2]. Almost every number below is `[synthesis]`. There is no verified official map-design source for Marvel Rivals or similar titles; nothing here describes a specific commercial map.
- The analyzer computes travel times per archetype and flags geometry-driven advantages. Its limits: flying uses a coarse 3D lattice (thin gaps and low ceilings can be misjudged), teleport and grapple are modelled as one use per route (no chaining, no cooldown cycling), abilities that create geometry or move other players are not modelled.
- Geometric visibility is not weapon effectiveness: a flyer that sees 60 percent of the map with a short-range weapon is not dominant; a sniper on the same lattice may be. Read sight metrics against each archetype's `weapon.effective_range`.
- Human multiplayer playtests with the full cast remain required. Ability combinations break maps in ways no single-route model finds.

## Describe the cast in the profile
One `archetypes[]` entry per distinct movement or range class, not per skin. Fields: `walk_speed`, `sprint_speed`, `jump_height`, `can_fly`, `fly_speed`, `dash{distance,cooldown,time}`, `teleport{range,cooldown,requires_los}`, `grapple{range,speed}`, `weapon{effective_range,kind}`.
- Always include a baseline archetype first in the list (default Roblox: WalkSpeed 16, JumpPower 50, i.e. a jump apex of about 6.4 studs; 7.2 only if JumpHeight drives the jump [Roblox docs]; probe it) so ratios have a reference.
- Include the extremes: slowest, fastest ground, highest jump, the flyer, the longest teleport, the longest grapple, shortest and longest weapon reach.
- Take values from the game's code (`probe`, `script_grep`) or measure in Play mode (`playtest_probe`). Measure character width W and height H too; avatar dimensions are not published.
- If two characters share movement but differ in weapon, add both only if `effective_range` differs by a range band.

## Per-archetype analysis loop
1. `python scripts/rld.py analyze layout.json --profile profile.json --out out/`.
2. Reachability: `access.reachable_share` (one map-wide value: cells reachable by at least one archetype) and, per archetype, `archetype_blocked` findings. Decide for each blocked area: intended class-only space, or defect.
3. Speed advantage: `trav.mobility_best_ratio` (smallest archetype time / base archetype time over key routes; 1.0 = no advantage, lower = bigger advantage) and `trav.mobility_shortcuts` (count of `mobility_shortcut` findings: <= 60% of base time, saving >= 3 s, beyond plain speed difference). Review every `mobility_shortcut` finding by hand.
4. First contact: `trav.contact_seconds` (base archetype, two or more teams) and `spawn.enemy_reach_seconds_min`; for faster archetypes look for `spawn_rush`, `instant_contact` and any `mobility_shortcut` that ends at a spawn.
5. Sight vs reach: for each archetype compare `sight.share_short / mid / long` to its `weapon.effective_range`.
6. Change geometry, re-run, then playtest. Record intended shortcuts in the layout notes so later audits do not remove them.

Design order [Game Developer 2018 principle]: block out for the most mobile character first (where can it get, what stops it), then make sure the least mobile character still has a route and a role everywhere that matters.

## Melee vs ranged viability
Melee and short-range characters need to arrive alive; ranged characters need lines worth holding. Both must exist on the same map.
- Every long line should have a parallel covered approach whose exit is within a short dash of the ranged position [synthesis]. Check that `space.max_cover_distance` along that approach is within about 2 s of travel for the slowest melee archetype.
- Keep a real share of close-quarters space near objectives: `sight.close_quarters_area_share` not near zero, and at least one objective approach that is mostly `sight.share_short` [synthesis].
- Avoid maps that are all corridors (ranged cannot use range, area abilities dominate) or all open (melee never arrives). Use `space.corridor_share` and `space.open_share` as the contrast pair.
- Corners matter more than cover blocks for melee: a ranged player holding an angle should have a second angle within melee engage distance that they cannot watch at the same time.
- `sight.exposure_p90` positions are where melee dies in transit; add cover or an alternative there before anywhere else.
- Vertical separation is range: a perch that melee needs 6 s to climb is a sniper nest. Give perches a fast back route or a low enough height for the cast's common jump.

## Mobility characters and shortcuts
- A mobility advantage should buy position or tempo, not skip the map. Starting limits [synthesis]: best archetype reaches the first contact line no more than about 30-40 percent sooner than baseline (`trav.mobility_best_ratio` no lower than about 0.6-0.7; it is archetype time / base time, so lower means a bigger advantage), and never reaches an enemy spawn exit before baseline enemies have left it.
- Classify each `mobility_shortcut`:
  - Endorsed: mirrored for both teams, visible to opponents on arrival, lands in a spot with a counter. Keep.
  - Skip: bypasses a choke or objective entrance entirely. Add a ceiling, extend a wall, widen the gap beyond reach with margin, or add a second defender sightline onto the landing.
  - Trap: one-way in with no way out for that archetype. Add an exit or block entry (`player_trap`).
- Leave a margin around capability thresholds: a gap that is 95-105 percent of an archetype's reach will work on some frames and devices and not others. Make it clearly reachable (<= 85 percent) or clearly not (>= 115 percent) [synthesis].
- Dash through thin walls or under low beams: check `dash.distance` against wall thickness and gap widths; engine collision may let fast movers clip thin parts. Keep blocking walls at least 2 studs thick and test in-engine [synthesis].
- High-jump characters change what counts as full cover and what counts as a wall. Evaluate cover against the highest `jump_height` in the cast, not the default.

## Flyers, ceilings and containment
- Decide the flight envelope before art: a maximum height and a hard boundary. Enforce both with invisible collision or a physical ceiling, and make the limit readable (rooflines, cables, canopy) so players do not discover it by bumping [Game Developer 2018 principle; details synthesis].
- Skybox height trade: higher gives flyers more angles onto ground players and more places to hide; lower forces them into ground weapon range. Start with free air of about 3-5 H above the highest walkable surface in open areas, then tune [synthesis]. Example with H = 5.5: 17-28 studs.
- Mix indoor and outdoor. `sight.indoor_area_share` is the flyer's counter: roofed objectives, arcades and interiors where flight gives nothing. Aim for objectives that are at least partly roofed or that have overhead cover within one dash [synthesis].
- Roofs are floor for flyers and jumpers. For every roof: either make it legitimate play space (cover, access for others, sightlines checked) or block it. Unplanned roofs are the usual source of `dominant_position` findings for flying archetypes.
- Close the map: no gaps between boundary buildings, no route over the outer wall, kill or return volumes beyond. In Studio run the `boundary_check` tool for escapes from the intended bounds, and look in the `analyze` reachability figure for flyer-reachable area outside the intended play space.
- Spawn rooms need roofs and exits that cannot be watched from the air; check `spawn.visible_share_max` with the flyer archetype present.
- Ground players need answers: sightlines upward from covered positions, and vertical cover (overhangs) spaced along main routes.

## Teleports and blinks
- Line-of-sight teleports (`requires_los: true`) are limited by walls and corners; non-LOS teleports are limited only by `range`. For non-LOS, treat every wall thinner than `range` as a door for that archetype.
- Protect with thickness or with void: spawn rooms, objective back walls and choke bypasses should be separated from enemy ground by more than the longest non-LOS teleport range, or by a buffer that is not standable.
- LOS teleport onto high ground is an access route. Count it when judging whether a power position has enough entries, and make sure the arrival point is visible to defenders.
- Windows, grates and railings: decide per material whether they block LOS for abilities and keep it consistent across the map. Inconsistent see-through blockers are a top source of "it worked there but not here" reports [synthesis].
- The analyzer models one teleport per route. If cooldown is shorter than a typical route time, estimate chained use by hand: route time / cooldown x range gives the extra distance skipped.

## Grapples
- A grapple needs an anchor in `range` and a clear line. Geometry decides where it works, so grapple access can be authored precisely: place overhangs, poles and ledges where you want it, smooth walls where you do not.
- Grapple travel is predictable and exposed. Arrival ledges should be visible from at least one defender position; swing paths should cross open air rather than hug cover [synthesis].
- Check `grapple.range` against ceiling height in interiors: a low ceiling turns every room into a grapple zone; a high one removes it.
- Out-of-bounds risk: any tall boundary element inside `range` is a way over the wall. Use the containment volumes from "Flyers, ceilings and containment".
- If only one archetype can reach a ledge, give that ledge a limited view (`sight.dominant_positions` should not list it) or a second access for others.

## Area abilities vs room size and choke width
Let R be the radius of the largest common area effect and W the measured player width.
- Chokes: a passage narrower than 2R is fully covered by one ability. Main objective entrances should be wider than 2R or come in pairs so one cast cannot seal the approach; flank doors may be narrow on purpose [synthesis]. The Roblox sample's 10-stud minimum for doors and halls [Roblox curriculum] is a floor, not a target, once area abilities exist.
- Rooms: a room whose short side is under about 3R leaves no place to stand outside an effect; objective rooms should have floor area of several effect footprints plus at least one piece of full cover that blocks effect line of sight [synthesis].
- Corridors amplify linear and piercing abilities. Keep long straight corridors off the only route to an objective; add an elbow or side alcove every 2-3 s of travel.
- Low ceilings amplify splash and deny lobbed arcs; high ceilings help arcs clear cover. Set ceiling height deliberately for each fight space.
- Knockback and pull abilities turn ledges and pits into kill tools. Near objectives, either rail the edges or accept environmental kills as a feature and make it symmetric.
- Deployables (walls, turrets, shields): leave flat floor and wall segments of known width at chokes if deployables are meant to work there, and make sure every choke a deployable can fully seal has a bypass (`trav.routes_min` >= 2, `space.chokepoints_major` reviewed).
- Many simultaneous effects need visual headroom: plain floor and wall materials in fight spaces, saturated colour reserved for abilities and team identity [synthesis].

## Escape routes
- Low-mobility characters need geometric escapes because they have no ability escapes: from any main fight position, full cover or a corner within about 2 s of their travel [synthesis].
- High-mobility characters will escape anyway; the map's job is to make the escape lead somewhere contestable (not into an unreachable perch or back into spawn protection).
- No dead ends near objectives (`dead_end`); a retreat that ends in a wall is a kill box for area abilities.
- Health or resource pickups, if any, sit off the main line and behind a corner so retreating costs time, and equidistant in time for both teams.
- Spawn-side retreat: the defender's fallback path from the objective should not be visible from the attackers' power position.

## Power positions and contestability
- Keep the important high ground stable and learnable: fixed, clearly bounded platforms rather than incidental prop tops [Blizzard OW2 principle].
- Contestable means every role has an answer. For each `dominant_position`, list: ground route and its time, mobility routes, the sightline that counters it, and whether an area ability can clear it. If any role has no answer within about 5-8 s, change the geometry [synthesis].
- Give power positions a cost: partial view only, no overhead cover, or a back that is open to a flank.
- Access asymmetry is acceptable if the reward is symmetric in value: a perch only flyers reach should be weaker than the perch everyone reaches.
- Do not stack advantages: height + cover + view of the objective + view of a spawn exit in one spot is a redesign, not a tuning problem.

## Objective geometry: payload, push, control
General patterns only [synthesis]:
- Escort / payload: a path through alternating open and tight sections. Each section offers defenders a hold position with a retreat to the next one, and attackers a flank that arrives beside or behind it. Use `trav.flank_ratio_mean` per section. The moving objective is cover: check sightlines with it at several stops, not only at the start. Spawn distances shift as the objective advances; verify `trav.spawn_to_objective_*` for each checkpoint as a separate analysis run.
- Push (two-way escort): symmetric about the centre; the map is long, so mid-path side routes and forward spawns keep `trav.contact_seconds` stable as the objective moves. Test the worst case: objective deep in one side.
- Control: one compact point with 1-2 main entrances per team plus a flank each, mirrored; one defender spot should not see all entrances at once, or the first team in never leaves [World of Level Design for the 1-2 entrance baseline]. Verify equal arrival with `trav.asymmetry_max`. Partial roof or overhead cover on the point if the cast has flyers.
- For all three: one clear geometric idea per map (a dominant height, a split, a bridge) keeps the map learnable and gives abilities something to interact with [Riot, Split].
- Differentiate mirrored halves by warm vs cool colour and distinct landmarks so players in a chaotic fight know which way is home [Blizzard OW2].

## Templates and when to hand-author
- `hub_spoke`: control maps (a central objective hub ringed by connected rooms with offset doors).
- `lanes`: symmetric push or team-fight maps (mirrored lanes, cross connectors, sight baffles, optional mezzanine); also a first pass for a single payload section.
- `arena_ffa`: hero FFA and small skirmish modes (ring arena, contestable centre deck, perimeter spawn pockets).
- `circuit` (racing loop), `obby_linear`, `sim_hub`, `open_world`: not suitable.
Hand-author when the mode is escort (a directed, asymmetric path), when verticality is the core idea, or when ability-specific geometry (grapple anchors, flight ceilings, teleport buffers) must be placed exactly. Templates are movement-agnostic and mostly single-level; expect to add most vertical structure by hand.

## Metrics and thresholds
All ranges are starting points to tune by playtest with the full cast. "Rubric" = the `hero_shooter` rule in `templates/rubrics/` (full marks / zero).

| Design intent | Metric | Suggested starting range |
|---|---|---|
| Every archetype can play the whole map | `access.reachable_share`, `archetype_blocked` | Reachable share >= 0.98 (rubric); no `archetype_blocked` unless deliberate [synthesis] |
| Mobility buys tempo, not a skip | `trav.mobility_best_ratio` (lower = bigger advantage) | >= 0.6-0.7, i.e. the fastest archetype at most 30-40 percent quicker than base on key routes [synthesis]; rubric full marks 0.6-1.0 |
| Shortcuts are deliberate | `trav.mobility_shortcuts`, `mobility_shortcut` | Each one classified endorsed / skip / trap; zero unclassified [synthesis] |
| No spawn dive | `spawn.enemy_reach_seconds_min` for fastest archetype | > respawn delay and > `respawn.protection_seconds` [synthesis] |
| Spawn not watched from air or perch | `spawn.visible_share_max`, `spawn.enemy_los_seconds_min` | As low as layout allows; LOS time > protection + 1 s [synthesis]; rubric: share 0.05 / 0.25, LOS 10 s / 4 s |
| Melee can arrive | `space.max_cover_distance` | <= ~2 s of travel for slowest melee archetype [synthesis]; rubric: 16 studs / 40 studs, stricter than 2 s at speed 16 |
| Close-range roles have space | `sight.close_quarters_area_share`, `sight.share_short` | Close-quarters share 0.25-0.6 (rubric); at least one objective approach mostly short [synthesis] |
| Ranged roles have lines | `sight.share_long`, `sight.longest` | Some long lines, none beyond `combat.max_sightline` [synthesis] |
| Flyers have a counter | `sight.indoor_area_share`, `sight.open_area_share` | Objectives partly roofed; indoor share 0.15-0.6 and open share 0.1-0.5 (rubric) [synthesis] |
| Free air for flight | ceiling height above top walkable surface | 3-5 H in open areas [synthesis] |
| One ability cannot seal an entrance | main entrance width vs effect radius R | > 2R, or paired entrances [synthesis]; never under 10 studs [Roblox curriculum] |
| Objective room survivable | short side vs R | >= 3R plus full cover [synthesis] |
| Capability thresholds are unambiguous | gap or height vs archetype reach | <= 85 percent (reachable) or >= 115 percent (blocked) [synthesis] |
| Objective entrances | entrances per defended objective | 1-2 main [World of Level Design], >= 2 entries to any open zone [Bauer 2004] |
| Power positions contestable | `sight.dominant_positions` | Each has an answer for every role within ~5-8 s [synthesis]; the rubric gives full marks only at 0, zero at 2 |
| Fair arrival | `trav.asymmetry_max` ((max - min) / min between teams) | Near zero on symmetric modes [synthesis]; rubric 0.03 / 0.2 |

## Common failure patterns
| Symptom in play | Finding type | Fix |
|---|---|---|
| Fast character kills players in spawn | `spawn_rush`, `instant_contact` | Lengthen or bend the route, roof and wall the spawn, add teleport buffer |
| Flyer or jumper owns a rooftop | `dominant_position`, `mobility_shortcut` | Block the roof, or legitimize it with access for others and a limited view |
| Players leave the map | escapes from `boundary_check` (Studio tool), `player_trap` | Containment volumes, close boundary gaps, add return or kill volume |
| Slow or melee characters never reach the fight | `exposed_area`, `exposed_crossing`, `long_sightline` | Covered parallel approach, cover at 2 s spacing, break the line |
| One class cannot enter an area everyone else uses | `archetype_blocked` | Add ramp or stair; lower the ledge below the lowest jump with margin |
| One ability shuts an objective entrance | `chokepoint` | Widen past 2R, add a second entrance or bypass |
| Teleport skips the choke | `mobility_shortcut` | Thicken the wall beyond range, or add void buffer; make LOS blockers consistent |
| Team that takes the point first never loses it | `dominant_position`, `chokepoint` | Add a flank, remove overhead cover, split defender sightlines |
| One side reaches control point first | `unequal_traversal` | Equalize per-archetype route times; check asymmetric ramps and jumps |
| Retreat ends in a wall | `dead_end` | Open a second exit or remove the pocket |

## Review checklist
- [ ] Profile has baseline plus every extreme archetype, with measured values.
- [ ] Analysis reviewed per archetype: reachability, contact time, shortcuts, spawn reach.
- [ ] Every `mobility_shortcut` classified and recorded; skips and traps fixed.
- [ ] Flight ceiling and outer boundary enforced and visually readable; roofs either playable or blocked.
- [ ] Teleport buffers around spawns and objective walls; LOS blockers consistent.
- [ ] Grapple anchors placed on purpose; no boundary anchor in range.
- [ ] Main entrances wider than 2R or paired; objective rooms >= 3R with full cover.
- [ ] Melee approach with cover exists for every long line; ranged roles have usable lines.
- [ ] Each power position has a listed answer for every role.
- [ ] Capability thresholds have margin (no 95-105 percent gaps).
- [ ] Objective-mode geometry checked at every checkpoint or objective position.
- [ ] Mirrored halves differentiated by colour and landmark.
- [ ] Full-cast human multiplayer playtest done; ability combinations tried on every choke and perch.
