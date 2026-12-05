# Obstacle courses, towers and social spaces

Load when: designing, auditing or tuning an obby, tower, parkour course or jump sequence, reading `rld.py obby` output, or laying out a social/hangout space.

## Contents
- Evidence status and tool limits
- Measure the real jump envelope
- Jump kinematics
- Gap difficulty bands
- Dead-zone buffer around capability thresholds
- Difficulty ramp and tiers
- Teach, test, twist
- Checkpoints and recovery friction
- Readability: walkable versus hazard
- Moving, rotating and timed obstacles
- Camera problems
- Mobile jump accuracy
- Stage identity
- Towers (no-checkpoint climbs)
- Workflow
- Social and hangout spaces
- Metrics and thresholds
- Common failure patterns
- Review checklist

## Evidence status and tool limits
- There is no official or peer-reviewed source for obby difficulty curves in this skill's bibliography. The physics is standard kinematics; the band percentages are an idea adapted from the MIT-licensed LevelDesignSkill by Scouten2 and re-expressed here; ramp shapes, stage counts and timings are `[synthesis]`.
- `python scripts/rld.py obby course.json --profile profile.json --out out/` checks a platform list against the jump envelope of the profile's first archetype and reports each edge-to-edge gap as a percentage of kinematic reach at that rise, with its band (`obby.json`, `report.md`). It can prove a jump is geometrically impossible or trivially easy. It cannot judge fun, perceived difficulty, frustration, camera comfort or how a moving obstacle feels.
- `rld.py analyze` adds reachability (`access.reachable_share`, `unreachable_marker`, `player_trap`, `floor_gap`, `inaccessible_region`); `rld.py telemetry` adds death heatmaps and checkpoint-failure tables from real play. Human playtests settle everything subjective.

## Measure the real jump envelope
Defaults: WalkSpeed 16 studs/s, JumpPower 50, JumpHeight 7.2 studs, Gravity 196.2 studs/s^2, MaxSlopeAngle 89 [Roblox Humanoid, Workspace]. A default place was checked in Studio with CharacterUseJumpPower = true, so JumpPower 50 drives the jump: apex about 6.4 studs and flat running-jump reach about 8.2 studs at WalkSpeed 16 [Roblox Humanoid; cross-checked SyphoDev profile]. The 7.2-stud apex (reach about 8.7) applies only when JumpHeight drives the jump. One curriculum page states a 5-stud jump height - so probe it: always measure in Play mode (`playtest_probe` reports size, speed, jump apex and running-jump reach).

Procedure (repeat for every archetype: default, speed coil, double jump, mobile):
1. Read the live values: `Humanoid.WalkSpeed`, `JumpHeight`, `JumpPower`, `UseJumpPower`, `Workspace.Gravity`, plus any custom controller settings.
2. Flat reach: run off a ruler strip of 1-stud markers at full speed, jump at the edge, record the landing point. Take the best of 10 and the median of 10.
3. Max step-up: the highest ledge reachable from a running jump, in 0.5-stud increments.
4. Reach at dy = +2, +4, -4, -10 studs to check the formula against the controller.
5. Measure the real character: collision width/height and how far feet can overhang an edge (avatar dimensions are not published [Roblox Humanoid]).
6. Write the measured numbers into `profile.json`; use the median for mandatory jumps and the best for "must be impossible" checks.

Things that break the formula: air control (mid-air steering), coyote time, jump buffering, custom controllers, momentum carried from conveyors or slopes, ping. Hence: formula for first estimate, measurement for truth.

## Jump kinematics
- Take-off speed: `v0 = JumpPower` when UseJumpPower is true (default place: 50 studs/s, apex h = v0^2 / 2g = about 6.4 studs); otherwise `v0 = sqrt(2 g h)` from JumpHeight (7.2 gives about 53.2 studs/s).
- Time to land on a surface dy above take-off (dy negative when lower): `t = (v0 + sqrt(v0^2 - 2 g dy)) / g`. No real solution when dy > h: unreachable.
- Horizontal reach = speed x t.

| Landing height dy (studs) | Air time (s) | Reach at 16 studs/s (studs) |
|---|---|---|
| +6 | 0.32 | 5.1 |
| +4 | 0.41 | 6.6 |
| +2 | 0.47 | 7.5 |
| 0 | 0.51 | 8.2 |
| -4 | 0.58 | 9.3 |
| -10 | 0.66 | 10.6 |
| -20 | 0.77 | 12.4 |

These are computed for the default place only (JumpPower 50, v0 = 50 studs/s: flat reach about 8.2 studs of air travel; about 8.7 if JumpHeight 7.2 drives the jump). Edge-to-edge gap capacity is slightly larger because the character can overhang both edges: measure in Play mode.

## Gap difficulty bands
Express every gap as a percentage of MEASURED maximum reach for the same dy (adapted from LevelDesignSkill, re-expressed):

| Band | % of measured max reach | Use |
|---|---|---|
| Intro | <= 40% | First stages, teaching a new mechanic, mobile-first paths. |
| Routine | 40-75% (aim for 50-75%) | Bulk of the course; rhythm jumps. |
| Skill check | 75-90% | Stage climaxes; pair with a nearby checkpoint. |
| Optional / expert | 90-100% | Side paths, secrets, hard-mode towers. Never on the only route for a general audience. |
| Forbidden (tool: DEAD ZONE, `obby_dead_zone_jump`) | > 100% to 130% | Looks possible but is not. Never ship. |
| Ambiguous (tool: impossible, `obby_impossible_jump`) | 130-150% | Avoid; still tempts attempts. |
| Obviously impossible (tool: impossible) | >= 150% | Use where a gap must read as "not a route"; the tool still raises `obby_impossible_jump` if it sits between consecutive course platforms. |

- Difficulty is not gap alone. Multiply perceived difficulty by: small landing platform (under about 2 character widths), height gain, moving source or target, blind landing, time pressure, lethal miss `[synthesis]`. A 60% gap onto a 2-stud moving platform over lava is a skill check.
- Landing platform size: intro >= 3 character widths; routine 2-3; skill 1-2 `[synthesis]`.

## Dead-zone buffer around capability thresholds
- Any design that relies on "archetype A can, archetype B cannot" (upgrade gates, walls that must block, ledges that must be climbable) needs margin, because measurement, latency and controller quirks blur the edge.
- Rule (adapted from LevelDesignSkill): must-pass features sit at or below about 93% of the weakest intended archetype's measured capability (-7%); must-block features sit at or above about 115% of the strongest non-intended archetype's capability (+15%). Nothing structural lives inside the -7%/+15% window.
- For visible gaps that must read as blocked, prefer the stricter >= 150% from "Gap difficulty bands", or use a wall.
- Re-run the check whenever WalkSpeed, JumpPower / JumpHeight, gravity or a gear item changes.

## Difficulty ramp and tiers
All `[synthesis]`; Roblox's own curriculum only says to progress platform gaps gradually [Roblox core curriculum].
- Shape: sawtooth, not a straight line. Each tier climbs to a peak, then the next tier opens easier than the previous peak (rest), then climbs higher. This matches general pacing guidance of alternating intensity and rest [Level Design Book].
- Tier template for a 30-stage course: stages 1-5 intro band only; 6-12 routine; 13-20 routine with one skill check per stage; 21-27 skill checks combined with timing; 28-30 finale. Scale proportionally.
- One new variable at a time: raise gap OR shrink platform OR add motion, not all three in one stage.
- The first failure a new player meets should be non-lethal or cost under 5 s.
- First-session flow matters more than late difficulty: Roblox advises judging onboarding by D1 retention and funnel completion and keeping the first-time experience under about 5 minutes [Roblox onboarding] [Roblox retention]. Treat per-stage completion as the funnel.

## Teach, test, twist
For each mechanic (jump pad, conveyor, disappearing block, wall hop, rotating beam) `[convention]`:
1. Teach: safe exposure. Intro-band gaps, wide platforms, a miss costs nothing. Show the mechanic before the player must use it.
2. Test: same mechanic with stakes. Routine to skill band, a real fall.
3. Twist: combine with a previously learned mechanic or invert the expectation (the conveyor now runs against you).
4. Then rest, then introduce the next mechanic.
- Never test before teaching; never introduce two mechanics in the same stage.
- Prefer showing over signage: Roblox onboarding guidance favours visual teaching over text [Roblox onboarding].

## Checkpoints and recovery friction
- Space checkpoints at least about 10 s of play apart (denser is noise) and never respawn a player behind a checkpoint they already touched (adapted from LevelDesignSkill).
- Upper bound `[synthesis]`: about 20-40 s of successful play between checkpoints in a general-audience obby; shorter after skill checks; longer only in deliberately hard modes. Tool defaults: `obby_checkpoint_close` (info) under 10 s, `obby_checkpoint_gap` (major) over 45 s of clean play; change with `--set min_checkpoint_seconds=... --set max_checkpoint_seconds=...`.
- Recovery friction = respawn delay + walk-back time + redo time. Keep it under about 15 s for routine stages `[synthesis]`. Use `rld.py analyze` travel-time tables between checkpoint markers to read walk-back.
- Checkpoint placement: on wide safe ground, before (not after) a skill check, facing the next obstacle, never where a moving hazard sweeps the spawn.
- Kill volumes under every drop: a long fall before respawn is hidden friction. Avoid survivable pits that become `player_trap` findings.
- Telemetry: a checkpoint where failures spike relative to neighbours is a difficulty spike or a readability bug; inspect before nerfing.

## Readability: walkable versus hazard
- A player must classify every surface in under a second: safe, lethal, moving, timed, decoration. Use signifiers that are consistent across the whole course [Norman 2008].
- Convention on Roblox `[convention]`: saturated red/neon = lethal; keep that colour off safe surfaces and decoration.
- Do not rely on hue alone: add shape (spikes, stripes), motion or material so colour-blind players and low graphics settings still read it.
- Decoration must not look standable; standable parts must have collision; lethal parts must not be thin or hidden behind edges.
- Value contrast between platform tops and the background/skybox; avoid dark platforms over a dark void.
- The next platform and the next checkpoint should be visible from the current one. If the route turns, place a landmark or light on the turn [Level Design Book].

## Moving, rotating and timed obstacles
All thresholds `[synthesis]`; verify by playtest.
- Period: a full cycle of 2-4 s is readable; under about 1.5 s reads as random; over about 6 s is waiting, not skill.
- Safe window must exceed traverse time: window >= (distance / speed) x 1.5 for routine, x 1.2 for skill checks.
- Give a tell before state change (blink, sound, colour ramp) at least 0.5 s ahead.
- Moving platforms: effective gap is worst-case position; compute the band at the far end of travel. Riding relies on physics replication, so test with 2+ clients and on high ping.
- Rotating beams: tangential speed = angular speed x radius; keep the tip slower than run speed where players must outrun it, and put the jump timing in the readable band.
- Sync cycles so that a clean run flows without waiting; desync only as an explicit twist.
- Server-driven versus client-driven motion looks different to each player; pick one deliberately and test the laggy case.

## Camera problems
- Low ceilings and tight shafts push the third-person camera into the character; keep headroom of several character heights where jumps occur, or leave one side open `[synthesis]`.
- Wraparound and spiral towers hide the landing behind the tower: wind consistently in one direction and keep the outer side open.
- Avoid forcing a 180-degree camera turn immediately before a skill-check jump.
- Decoration between the default camera position and the player occludes or pops the camera in; keep that volume clear or set parts to not occlude.
- Blind drops: show the landing (window, light, pickup trail) before the leap.
- Default vertical field of view is 70 degrees [Roblox Camera]; jumps that need looking steeply up or down are harder on touch.

## Mobile jump accuracy
- Most Roblox users are on mobile; thumbstick and jump occupy the bottom corners [Roblox design-for-roblox]. Touch players have less precise direction control and usually cannot adjust camera while steering and jumping.
- Mobile-safe main path `[synthesis]`: gaps <= 75% of measured reach, landing platforms >= 2 character widths, no camera rotation required mid-sequence, no jumps that need a diagonal approach onto a thin beam.
- Measure the envelope on a phone too; if mobile median reach is lower, bands use the mobile number for the main path.
- Keep precision-heavy content on optional paths, or offer an easier parallel route.

## Stage identity
- Each stage or tier needs one identifying theme: colour family, material, mechanic and a landmark `[synthesis]`. Players navigate and talk by identity ("the ice stage").
- Stage number visible at each checkpoint; progress visible (tower height, next tier in view) as aspiration.
- Vary rhythm, not only difficulty: alternate precision, speed, timing and rest stages.

## Towers (no-checkpoint climbs)
- Without checkpoints, fall cost grows with height. Add catch floors or safety nets at tier boundaries so a late fall costs one tier, or accept full reset as an explicit hard-mode promise `[synthesis]`.
- Keep the forbidden band rule absolute; one impossible-looking jump near the top wastes a whole run.
- Timer-bound towers: sum modelled traverse times, then set the round timer at roughly 2-3x a competent clean run and tune from completion data `[synthesis]`.

## Workflow
1. Measure the envelope ("Measure the real jump envelope") into `profile.json`.
2. `python scripts/rld.py generate obby_linear --profile profile.json --out course.json` for a starting block-in (gaps ramp from the intro band to the skill-check band), or describe the place's course as `{"platforms": [{id, pos, size, checkpoint}]}` (or platform elements with an `order` attribute in an exported layout).
3. `python scripts/rld.py obby course.json --profile profile.json --out out/`; fix `obby_impossible_jump` and `obby_dead_zone_jump` first, then `obby_difficulty_spike`, `obby_precision_stack`, `obby_flat_difficulty` and band order against the intended tier. It reads only the first archetype: re-run with each archetype first.
4. `rld.py analyze` for reachability and traps; `rld.py perf` for static complexity (not FPS).
5. Playtest on PC and phone; record `rld.py telemetry` and review death heatmaps and checkpoint-failure tables.

## Social and hangout spaces
Guidance here is `[synthesis]` informed by wayfinding sources; no official metric source exists.
- Accessible spawn: spawn on flat open ground facing the main gathering node, with it visible within the first second; no jump, door or corridor between spawn and the hub. Spread spawn points so arrivals do not stack.
- Gathering nodes: 1 primary node (plaza, stage, fountain) plus 2-4 secondary nodes with different moods (quiet nook, viewpoint, game table). Nodes and landmarks anchor the mental map [Lynch 1960].
- Sightlines to activity: people gather where they can see other people. Keep the primary node visible from spawn and from each secondary node; edges with a view over the centre while having a wall behind are preferred resting spots (prospect-refuge) [Appleton 1975].
- Seating and emote spots: seats in arcs or facing pairs within chat-bubble reading distance, not rows facing a wall; open flat patches beside seats for emotes and dances; photo spots with a clean backdrop.
- Low traversal friction: no lethal hazards, no mandatory jumps on main paths, ramps beside stairs, door openings several character widths wide (Roblox's sample uses >= 10 studs for doors and halls [Roblox environmental art curriculum]); travel from spawn to any node in a few seconds - read it from `rld.py analyze` travel-time tables and `trav.spawn_to_objective_mean`.
- Avoid `space.dead_ends` with no reward or seat; loops beat cul-de-sacs for strolling.
- Performance with many avatars: avatars are the dominant, uncontrollable cost in a full server, so spend less on the environment around gathering nodes - fewer dynamic lights and particles, no heavy partial transparency, instanced repeated meshes [Roblox performance docs]. Roblox publishes no part or avatar budgets; `rld.py perf` is a static census, so test with a full server on a low-end phone.
- Telemetry dwell heatmaps show where people actually gather; move seats and attractions to those places rather than fighting them.

## Metrics and thresholds
All ranges are starting points to tune by playtest. "Rubric" = the `obby` (or `social`) rule in `templates/rubrics/` (full marks / zero).

| Design intent | Metric or measurement | Suggested starting range |
|---|---|---|
| Jump is possible | `obby.dead_zone`, `obby.impossible`, `obby.max_percent` | 0 and 0; never > 100% and < 130% of reach (adapted LevelDesignSkill) |
| Onboarding gaps | gap % band | <= 40% (adapted LevelDesignSkill) |
| Main-path gaps | gap % band | 50-75%; skill checks 75-90% (adapted LevelDesignSkill) |
| Gate holds | capability margin | pass <= 93%, block >= 115% (adapted LevelDesignSkill) |
| Reads as not a route | gap % | >= 150% (adapted LevelDesignSkill) |
| Checkpoint rhythm | `obby.checkpoint_gap_max_seconds` (clean-run estimate) | >= 10 s apart (adapted LevelDesignSkill); 20-40 s upper `[synthesis]`; rubric 20 s / 60 s, so the top of that band costs score by design |
| Low recovery friction | respawn + walk-back + redo time | < 15 s routine stages `[synthesis]` |
| Whole course reachable | `access.reachable_share`, `unreachable_marker`, `floor_gap` | >= 0.98 (rubric); 0 findings |
| No soft locks | `player_trap`, `inaccessible_region` | 0 |
| Timed obstacle fair | safe window / traverse time | >= 1.5 routine, >= 1.2 skill `[synthesis]` |
| Readable cycle | obstacle period | 2-4 s `[synthesis]` |
| First session completes | stage funnel, D1 | first-time flow < about 5 min [Roblox onboarding] |
| Difficulty ramps without spikes | `obby.ramp_points`, `obby.spikes`; telemetry checkpoint fail-rate table | ramp >= 20 points (rubric 20 / 0); 0 spikes (rubric 0 / 3); no stage far above its neighbours `[synthesis]` |
| Hangout hub reachable | `trav.spawn_to_objective_mean` | a few seconds `[synthesis]`; `social` rubric 5 s / 20 s |

## Common failure patterns
| Symptom | Finding / tool | Fix |
|---|---|---|
| Everyone quits at one stage | telemetry checkpoint-failure spike; `rld.py obby` band | Check for forbidden-band gap, blind landing or camera block before nerfing. |
| Jump "sometimes" works | gap at 93-115% of reach; `obby_dead_zone_jump`, `obby_precision_stack` | Move out of the dead zone: shorten to <= 90% or make clearly impossible. |
| Players skip stages | manual reach check from earlier platforms (`rld.py obby` tests consecutive platforms only); route trace | Raise walls, widen spacing to >= 150%, or add a checkpoint gate. |
| Stuck alive in a pit | `player_trap` | Add kill volume or exit. |
| Deaths on a safe-looking part | death heatmap; manual read | Fix signifier: hazard colour/shape, remove lookalike decoration. |
| Mobile completion far below PC | device-split telemetry | Mobile-safe main path ("Mobile jump accuracy"). |
| Respawn then long walk | travel-time table checkpoint -> obstacle | Move checkpoint forward; never behind progress. |
| Moving platform desync deaths | 2-client test | Change motion ownership, widen windows, slow period. |
| Camera clips, blind jumps | manual playtest | Open one side, raise ceiling, show landing. |
| Hub feels empty | dwell heatmap, `space.dead_ends` | Concentrate attractions in one visible node; remove dead ends. |

## Review checklist
- [ ] Jump envelope measured in Play mode for every archetype and on mobile; real character measured.
- [ ] Every gap expressed as % of measured reach at its dy; none in > 100% to < 130%.
- [ ] Capability gates outside the -7%/+15% dead zone.
- [ ] Tiers follow a sawtooth; one new variable at a time.
- [ ] Each mechanic taught safely, tested, then twisted.
- [ ] Checkpoints >= about 10 s apart, before skill checks, never behind progress; kill volumes under drops.
- [ ] Hazard language consistent and not hue-only; decoration unambiguous.
- [ ] Timed/moving obstacles: readable period, tell, window margin, multi-client tested.
- [ ] Camera checked in shafts, spirals and blind drops.
- [ ] Mobile-safe main path; phone playtest done.
- [ ] Each stage has identity; progress visible.
- [ ] Social spaces: spawn sees the hub, nodes have seats and sightlines, no friction on main paths, full-server test done.
- [ ] Tool results separated from playtest judgments; `[synthesis]` values treated as tunable.
