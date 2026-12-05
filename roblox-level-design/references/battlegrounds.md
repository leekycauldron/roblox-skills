# Battlegrounds and brawler arenas (melee/ability brawlers, top-down mobile brawlers)

Load when: building or auditing an open arena for a Roblox "battlegrounds"-style melee and ability brawler, or a small top-down / fixed-camera team brawler aimed at mobile.

## Contents
- Scope, evidence and tool limits
- Two sub-genres, different maps
- Profile setup for melee and abilities
- Arena size vs player count and time-to-fight
- Floor, knockback and boundaries
- Ring-outs and hazards
- Cover: hard, soft, destructible, movable
- Symmetry and fairness
- Spawns in FFA and team modes
- Safe zones and AFK areas
- Visual clarity under many effects
- Camera constraints
- Templates and workflow
- Metrics and thresholds
- Common failure patterns
- Review checklist

## Scope, evidence and tool limits
- There is no official published map-design source for Roblox battlegrounds games or for commercial mobile brawlers in this skill's bibliography. Everything in this file is `[synthesis]` unless tagged otherwise, and nothing here describes or reproduces a specific commercial map. Treat every number as a starting point for playtests.
- Borrowed sourced rules: any open zone needs at least 2 entries [Bauer 2004]; spawn points at 2-3x player count [Burkart]; walls at least 10 studs high and passages at least 10 studs wide in the Roblox sample [Roblox curriculum]; most Roblox users are on mobile and the bottom screen corners are reserved for thumbstick and jump [Roblox design-for-roblox].
- `python scripts/rld.py analyze layout.json --profile profile.json --out out/` measures sight, travel, cover and spawn geometry. It does not simulate knockback, hitstun, destruction, ability hitboxes or camera occlusion. Geometric visibility is not weapon effectiveness: in a melee game, seeing a player 200 studs away means "target found", not "under threat".
- Human multiplayer playtests at real server population remain required; knockback and ring-out behaviour can only be judged live.

## Two sub-genres, different maps
| | Battlegrounds brawler | Top-down mobile brawler |
|---|---|---|
| Camera | Third-person follow, player controlled | Fixed or locked high angle |
| Players | FFA, often 10-20+ in one server, drop-in | Small teams (2-5 per side) or small FFA, short matches |
| Core space | One large open arena, mostly flat, few solid props | Compact mirrored field with walls and concealment patches |
| Map's job | Give room for knockback and combos, spread fights, keep effects readable | Create lanes, ambush spots and objective pressure on a small screen |
| Structure | Low: openness is the feature | High: wall and soft-cover placement is the design |
| Template | `arena_ffa` | `arena_ffa` (FFA) or `lanes` / `hub_spoke` (team objective) |

Decide which one you are building before anything else. A battlegrounds arena filled with walls kills combos; a top-down brawler without walls has no decisions.

## Profile setup for melee and abilities
- Measure the real character (width W, height H); avatar size is not published. Example values used here: W = 4, H = 5.5 studs. Default movement: WalkSpeed 16 studs/s, JumpPower 50 (apex about 6.4 studs; JumpHeight 7.2 applies only when it drives the jump) [Roblox docs]; brawlers usually add sprint and dashes, so read the game's own values.
- Set `combat.short_range` to melee reach plus lunge, `mid_range` to typical ability range, `long_range` to the longest projectile or beam, `max_sightline` to the distance beyond which a target is irrelevant.
- `archetypes[]`: one per movement class with `dash{distance,cooldown,time}`, `teleport`, `can_fly` where characters have them, and `weapon.kind` set for melee vs ranged kits.
- Record three knockback numbers from the combat code, in studs: typical hit K_hit, combo finisher K_fin, strongest ability K_max. The analyzer does not use them, but most thresholds below are multiples of them.
- `respawn.mode` and `respawn.protection_seconds` drive spawn checks; `players.typical` matters more than `players.max` because drop-in servers are rarely full.

## Arena size vs player count and time-to-fight
Size by time, then check density.
- Time-to-fight: a spawning player should reach a fight in about 3-8 s at sprint speed in a battlegrounds FFA; 5-10 s to first team contact in a round-based top-down brawler. Check with `trav.contact_seconds` (computed only when there are two or more teams) or, in free-for-all, `trav.spawn_to_objective_mean` to a central objective or poi marker.
- Longest crossing: edge to edge in roughly 15-25 s on foot for a battlegrounds arena. At 16 studs/s that is 240-400 studs; with a 24 studs/s sprint, 360-600 studs. Compute from your speeds, do not copy the studs.
- Density check: playable floor area per player at `players.typical`. Rule: each concurrent duel needs a clear disc of radius about 1.5 x K_fin, and the arena should hold (players / 2) such discs without overlap, plus 30-50 percent spare for movement. Worked example: K_fin = 30 studs, 16 players -> 8 discs of radius 45 studs (about 6,400 studs^2 each) -> ~51,000 studs^2 plus spare -> ~70,000 studs^2, e.g. a 265 x 265 stud floor.
- Too small: third-partying is constant, spawns are always in a fight (`instant_contact`, `dynamic_spawn_unsafe`). Too large: players run more than they fight and low-population servers feel dead.
- Low-population answer: a compact central arena with optional outer districts, so 4 players and 20 players both find fights. Landmarks pull players together; place one strong central landmark visible from every spawn.
- Top-down brawler: the field should fit in about 2-3 screen heights along its long axis for team modes, so the whole match state stays near-visible; convert via the camera's ground footprint ("Camera constraints").

## Floor, knockback and boundaries
- Flat, uninterrupted floor is the primary play surface. Small steps, kerbs and debris interrupt dashes, break combos and snag knockback trajectories. Remove lips under about 0.5 studs or make them real ramps.
- Keep clear combat discs (radius ~1.5 x K_fin) free of solid props; put props at disc edges where they become wall-bounce or cover features on purpose.
- Boundary types and when to use each:
  - Hard wall: predictable, enables wall combos; make it at least H + highest jump tall and extend an invisible wall above so knock-ups cannot clear it. The Roblox sample's 10-stud wall [Roblox curriculum] is too low once knock-ups exist.
  - Invisible wall: avoid as the only boundary; players read it as a bug. Pair with a visible low edge (fence, cliff, water line).
  - Void or kill plane: creates ring-outs ("Ring-outs and hazards").
  - Soft return (water that teleports back, wind push): forgiving, good for casual FFA.
- Thin walls leak: fast knockback can tunnel through thin parts. Keep boundary collision at least 4 studs thick and test with K_max at the worst angle.
- Check `access.reachable_share` is about 1.0 for the arena (>= 0.98; prop tops lower it) and that no `player_trap` exists behind props or between boundary layers; knocked players end up in places walkers never reach, so also inspect gaps wider than W manually.
- Corners are combo traps. Either round or chamfer the arena outline, or accept corners as high-risk areas and keep spawns away from them.

## Ring-outs and hazards
- Decide explicitly: ring-outs on or off. If the game rewards combos and long fights, a cheap ring-out feels unfair; if it is a party brawler, ring-outs are the highlight.
- If on: edge distance from the centre of main fight areas should be at least 2 x K_fin so one finisher from neutral does not kill; only deliberate edge play does. Edges must be visible from the default camera (contrast band, railing gaps, colour change within 1-2 W of the lip).
- Give a recovery chance where the kit allows it (ledge below the lip, climbable face), or make the kill instant and clear. Slow ambiguous falls waste time.
- Symmetry: every team or spawn sector has the same distance to hazards.
- Interior hazards (pits, lava, crushers) act as area denial; keep them out of spawn sectors and at least K_hit away from any spawn point.
- Kill planes need a matching credit rule in code (last hitter gets the kill); flag this to the scripter - it is not a map problem but maps expose it.

## Cover: hard, soft, destructible, movable
| Type | Blocks movement | Blocks sight | Blocks attacks | Use |
|---|---|---|---|---|
| Hard cover (walls, pillars) | Yes | Yes | Yes | Lanes, chokes, breaking long ranged lines |
| Soft cover (bushes, smoke, tall grass) | No | Yes, conceals occupants | No | Ambush, approach for melee, mind games |
| Low obstacle (water, railing, pit) | Yes or slows | No | No | Lets ranged kits shoot across while melee must path around |
| Destructible | Until broken | Until broken | Until broken | Map opens up as match goes on; anti-camp |
| Movable (physics props) | Briefly | Partly | Partly | Spectacle in battlegrounds; unreliable as cover |

Guidance:
- Top-down brawlers: the ratio of the three static types sets which kits win. More hard walls favours lobbed and melee kits, more open ground favours long range, more soft cover favours ambush and short range. Aim for a mix where each range class has a home region, and put contested objectives where regions meet.
- Soft cover patches: large enough to hide a team only if you want team ambushes; several small patches (2-3 W across) create guessing games without hiding a whole push. Do not place soft cover touching a spawn area or directly on an objective.
- The analyzer treats cover as sight-blocking geometry. Model soft cover as sight-blocking but walkable: a layout element with `collide: false` and `attrs.BlocksSight: true`. Concealment that hides only its occupants is not modelled; if in doubt run two analyses (soft cover present, soft cover absent) and read both.
- Hard cover in battlegrounds arenas: sparse. A few large, simple, very solid landmarks (pillars, a monument, a building shell) beat many small props. `space.cover_density` should be low; `space.open_share` high. This is a design target that differs from the `battlegrounds` rubric default (cover density 0.25-0.7, open share 0.2-0.7 for full marks), which is set for arenas with some structure: a deliberately bare arena loses cover score; say so or re-weight.
- Destructible cover: run the analysis on the intact and the fully destroyed layout. Both states must pass spawn and sightline checks; the destroyed state usually exposes spawns (`exposed_spawn`) and creates `long_sightline` findings. Keep an indestructible skeleton (boundary, spawn shields, one or two anchors).
- Debris from destruction should despawn fast or be non-colliding; lingering rubble breaks the flat-floor rule and costs performance.
- Movable props: cap the count, anchor anything larger than about 2 W, and never rely on them to block a spawn sightline.
- Any walled pocket still needs 2 entries [Bauer 2004]; in a brawler a one-door room is a corner trap with a roof.

## Symmetry and fairness
- Team modes: mirror (two teams) or rotational symmetry (three or more spawn sectors). Verify with `trav.asymmetry_max` to each objective and to the centre; fix `unequal_traversal` before tuning anything else.
- With a fixed top-down camera, mirror symmetry across the screen's horizontal axis is not perceptually equal: the team at the bottom of the screen sees further ahead of itself than the team at the top, or UI covers different parts. Either rotate the view per team so both play "upward", or prefer left-right symmetry.
- FFA: exact symmetry is unnecessary; equalize instead: similar distance from each spawn sector to the nearest landmark, hazard and cover.
- Differentiate mirrored halves with colour and landmark so players can call positions and re-orient after knockback [Roblox curriculum].

## Spawns in FFA and team modes
- FFA: spawn points at 2-3x `players.max` [Burkart], spread around the arena perimeter and mid-ring, chosen at runtime away from current fights. `spawn_count` (fewer points than players) and `spawn_clustering` (many points within 16 studs) flag shortfalls; `spawn.p_any_safe` (share of 300 random enemy placements leaving at least one spawn unseen and >= 30 studs from every enemy) should stay high with the `enemies` option set to `players.max` - 1 (default: `players.typical` - 1).
- In an open arena every spawn is visible from far away; that is acceptable for melee. What matters is reach time: `spawn.enemy_reach_seconds_min` should exceed `respawn.protection_seconds` plus about 1-2 s, counting the fastest dash or teleport archetype. Use `spawn.enemy_los_seconds_min` instead when ranged kits are common. The analyzer still raises `exposed_spawn` in free-for-all at a visible share >= 30%, and the rubric scores `spawn.visible_share_max` (0.15 full marks, 0.5 zero).
- Do not spawn inside a combat disc centre, next to a ring-out edge (keep >= K_fin away), in a corner, or facing a wall. Face spawns toward the central landmark.
- A small hard-cover screen beside a spawn cluster gives a ranged-protected first second without building a room.
- Team brawlers: each team spawns in a protected strip at its end with at least 2 exits [Roblox curriculum] or a full-width open edge; enemies must not be able to hit the spawn strip from soft cover. Check `spawn_sees_spawn` on small maps.
- Spawn-camp prevention in drop-in FFA relies on spread and protection time more than walls; verify by playtest at full population.

## Safe zones and AFK areas
- Persistent battlegrounds servers need a non-combat space: lobby, character select, shop, AFK spot. Place it outside or above the arena, not as a bubble in the middle of it.
- Entering combat should be a deliberate one-way act (drop, portal, ramp past a line) with spawn protection starting on entry; returning to safety should not be instant from mid-fight, or players escape every lost duel. Use a channel time, a distant exit, or death as the only way back.
- No attacks across the boundary in either direction: block line of sight between safe zone and arena, or disable damage by zone in code and make the edge visually unmistakable.
- Safe-zone exits into the arena are spawns: run them through "Spawns in FFA and team modes" checks (multiple drop points, not campable, `spawn_single_exit` otherwise).
- AFK players cost rendering and streaming budget; keep the safe zone visually cheap and far enough that arena effects are not in view.
- The analyzer has no safe-zone exclusion: analyse the arena as its own layout (export the map without the lobby), or the lobby interior will distort `sight.*` and `space.*` shares.

## Visual clarity under many effects
- Ability effects are the foreground. The arena is the backdrop: mid-value, low-saturation floor and walls, large simple shapes, few emissive or animated environment parts.
- Reserve colour: team colours, hazard colour and ability colour families should not appear in environment art. Check mirrored-half tinting does not collide with ability colours.
- Floor contrast: characters and ground indicators (ability telegraphs, range circles) must read against the floor in every area; avoid high-frequency floor textures and strong baked shadow patterns.
- Keep environment particles, transparent layers and dynamic lights minimal in fight spaces; combat already spends the budget, and partial transparency is costly on mobile [Roblox docs].
- Height of props near fight spaces: nothing between a third-person camera and the player at typical camera distance; in top-down, nothing taller than the camera can see past ("Camera constraints").
- Test worst case: maximum players casting at once in the densest spot on a low-end phone, then cut environment detail until characters and telegraphs remain readable.

## Camera constraints
Third-person battlegrounds:
- Avoid low ceilings, tight interiors and overhangs in fight spaces; the camera collides and zooms in. Interiors, if any, need ceilings of at least about 3 H and rooms wider than 2 x K_hit.
- Thin poles, trees and hanging props between camera and character cause popping occlusion; keep fight-space props chunky and sparse.
- Knock-ups and aerial combos need clear sky: no roof over main combat discs.

Top-down / fixed angle:
- Compute the camera's ground footprint (width x depth in studs at the gameplay plane) from FieldOfView (default 70 vertical [Roblox docs]), camera height and tilt, for the narrowest supported aspect ratio. All range and size decisions follow from it: the longest attack should be shorter than the half-footprint in the direction of fire, or players get hit from off-screen.
- Tilted cameras hide the near side of tall walls. Keep walls low (about 1-1.5 H), fade or cut away occluding walls, and never put pickups, soft cover or objectives directly behind a tall wall on the camera side.
- Portrait vs landscape changes the footprint; lay the map's long axis along the screen's long axis.
- Touch controls cover the bottom corners [Roblox design-for-roblox]; with a player-centred camera this hides ground near the bottom corners, so threats approaching from there are seen late. Offset the camera forward or keep UI compact.
- Elevation is hard to read from above; use it sparingly, with strong edge highlights, or keep gameplay on one plane.

## Templates and workflow
1. `python scripts/rld.py generate arena_ffa` (ring arena, contestable centre deck, perimeter spawn pockets) for battlegrounds arenas and FFA brawls; `lanes` or `hub_spoke` for team objective brawlers (mirrored lanes with cross connectors; a central objective hub ringed by connected rooms). `circuit` (a racing loop), `obby_linear`, `sim_hub`, `open_world` do not apply (use `sim_hub` ideas only for the lobby).
2. Strip generated cover down for battlegrounds; add wall / soft-cover patterns by hand for top-down.
3. `analyze`; fix reachability and traps, then spawns, then symmetry, then sight and cover.
4. Greybox in Studio (`build_layout`, with the user's go-ahead; `boundary_check` for escapes), test knockback at every boundary and prop with K_max, then playtest at typical and max population.
Hand-author when the arena outline is the theme (a named landmark, a crater), when destruction states matter, or for any top-down map: wall and concealment placement there is the design and no template captures it.

## Metrics and thresholds
All ranges are starting points to tune by playtest. All are `[synthesis]` unless tagged. "Rubric" = the `battlegrounds` rule in `templates/rubrics/` (full marks / zero).

| Design intent | Metric | Suggested starting range |
|---|---|---|
| Fights start fast after spawn | `trav.spawn_to_objective_mean` (FFA), `trav.contact_seconds` (teams) | 3-8 s battlegrounds FFA (rubric 3-8 s); 5-10 s round-based team brawler |
| Arena fits the population | floor area vs duel discs (radius 1.5 x K_fin) | players / 2 discs plus 30-50 percent spare, at `players.typical` |
| Open floor for combos (battlegrounds) | `space.open_share`, `space.corridor_share` | Open share dominant (above the rubric's 0.2-0.7 band on purpose); corridor share near 0 |
| Sparse solid cover (battlegrounds) | `space.cover_density`, `space.max_cover_distance` | Low; a few large landmarks (below the rubric's 0.25-0.7 band and 24 / 70 stud cover distance on purpose) |
| Structured field (top-down) | `space.cover_density`, `space.chokepoints`, `sight.close_quarters_area_share` | Moderate; each range class has a home region |
| No stuck spots after knockback | `access.reachable_share`, `player_trap` | >= 0.98 (rubric); zero traps |
| Spawn count | `spawn.count` vs `players.max` | 2-3x [Burkart]; rubric 16 points / 4 points |
| Spawn survives arrival | `spawn.enemy_reach_seconds_min` | > `respawn.protection_seconds` + 1-2 s for fastest archetype |
| A safe spawn always exists | `spawn.p_any_safe` | >= 0.95 (rubric full marks; 0.6 zero); `dynamic_spawn_unsafe` is raised below 0.9 |
| Spawns spread | `spawn_clustering` findings | None |
| Team fairness | `trav.asymmetry_max` | Near zero to every objective |
| Ring-out needs intent | edge distance from fight centres | >= 2 x K_fin; spawns >= K_fin from edges |
| Boundary holds | wall height / thickness | >= H + max jump plus invisible cap; >= 4 studs thick; never under 10 studs high [Roblox curriculum] |
| Walled pockets not traps | entries per enclosed zone, `dead_end` | >= 2 [Bauer 2004] |
| Ranged kits not oppressive | `sight.longest`, `sight.share_over_long` | Longest near `combat.long_range`; top-down: under half the camera footprint |
| Destruction keeps map valid | all of the above on destroyed layout | Same ranges pass in both states |

## Common failure patterns
| Symptom in play | Finding type | Fix |
|---|---|---|
| Spawned into a fight or combo | `instant_contact`, `dynamic_spawn_unsafe` | More and wider-spread points, larger arena, runtime selection away from fights |
| Everyone respawns in one area | `spawn_clustering`, `spawn_count` | Spread around perimeter and mid-ring; raise to 2-3x players |
| Players camped at the safe-zone drop | `spawn_single_exit`, `spawn_rush` | Multiple drop points, protection on entry, block view onto drops |
| Knocked into a gap and stuck | `player_trap`, `inaccessible_region` | Fill gaps wider than W, add kill or return volume, thicken boundary |
| Ranged kit farms from across the map | `long_sightline`, `exposed_area` | Add a few large hard-cover landmarks or soft cover along approaches |
| One team reaches the objective first | `unequal_traversal` | Re-mirror; check ramps, soft cover and hazards on both sides |
| Corner or room where combos never end | `dead_end` | Chamfer the corner, add a second entry, remove the room |
| One door decides the team fight | `chokepoint` | Widen, add a flank, or replace wall with low obstacle |
| After walls break, spawns are exposed | `exposed_spawn`, `spawn_sees_spawn` (destroyed layout) | Indestructible spawn screens and skeleton cover |
| Dash or teleport character skips the field | `mobility_shortcut` | Thicken or heighten walls, or mirror and endorse the route |
| Server feels empty at low population | long `trav.spawn_to_objective_mean`; low `telemetry.used_area_share` | Compact core with optional outer areas; central landmark |

## Review checklist
- [ ] Sub-genre chosen (battlegrounds vs top-down) and the right template or hand-authoring used.
- [ ] Character measured; K_hit, K_fin, K_max recorded; profile ranges set from the combat code.
- [ ] Arena sized by time-to-fight and duel-disc count at `players.typical`, rechecked at `players.max`.
- [ ] Floor flat and clear in combat discs; no small lips or snag props.
- [ ] Boundary type chosen on purpose; walls tall and thick enough for K_max; no leaks or stuck gaps.
- [ ] Ring-out rule decided; edges visible; edge distances meet the K_fin multiples.
- [ ] Cover mix matches the sub-genre; soft cover away from spawns and objectives.
- [ ] Destructible maps analysed intact and destroyed.
- [ ] Symmetry verified by `trav.asymmetry_max`; top-down camera bias addressed.
- [ ] Spawns: 2-3x count, spread, not near edges or corners, reach time above protection.
- [ ] Safe zone separated, one-way entry, no cross-boundary attacks, exits treated as spawns.
- [ ] Environment palette leaves colour and brightness headroom for effects; tested at peak load on a low-end phone.
- [ ] Camera checked: no occluders, ceilings, or off-screen attack ranges.
- [ ] Human multiplayer playtest done at typical and full population.
