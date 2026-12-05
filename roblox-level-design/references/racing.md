# Racing tracks (kart, arcade, skating and running racers)

Load when: designing, auditing or tuning a race track, circuit, sprint course or foot/skate race, or when reading `rld.py racing` output.

## Contents
- What the tool estimates and what it cannot
- Calibrate the vehicle first
- Track anatomy
- Corners: radius versus speed
- Width
- Straights, braking zones and overtaking
- Racing line
- Drift corners
- Ramps, jumps and landing zones
- Shortcuts
- Checkpoints, respawn and recovery
- Rubber-banding context
- Readability at speed
- Mobile steering accessibility
- Lap length, race duration and player count
- Skating and running racers
- Workflow
- Metrics and thresholds
- Common failure patterns
- Review checklist

## What the tool estimates and what it cannot
- `python scripts/rld.py racing layout.json --profile profile.json --out out/` is a point-mass model: it knows top speed, acceleration, braking, lateral grip, size and reaction time. It does not know suspension, collisions, drift boost, items, slipstream, netcode or camera.
- Estimable: lap time (centerline and racing line), corner speeds, full-throttle share, width ratios, braking-zone candidates, jump range versus landing zone, checkpoint order and spacing, cut-through shortcuts, sight distance.
- Needs human playtest: fun, sense of speed, perceived fairness of items and catch-up, motion comfort (camera shake, roll, FOV kick), whether drifting feels good, mobile steering fatigue.
- Never report a tool lap time as fact. Label it "model estimate", then validate with timed laps in Play mode (target: model within about 10% of a competent human lap; if not, recalibrate the profile, not the track) `[synthesis]`.

## Calibrate the vehicle first
Fill `archetypes[0].vehicle` from the real vehicle, in studs and seconds (1 stud = 0.28 m [Roblox units]):

| Key | How to measure in Play mode |
|---|---|
| `top_speed` | Hold throttle on a long flat straight; read `AssemblyLinearVelocity.Magnitude` once stable. |
| `accel` | top_speed / time from rest to about 90% top speed (first-order approximation). |
| `brake` | (v^2) / (2 x stopping distance) from top speed. |
| `lateral_accel` | Drive the tightest steady circle at a known speed without sliding: a_lat = v^2 / r. Repeat at 2 speeds. |
| `width`, `length` | Bounding box of the collision shape, not the visual mesh. |
| `drift` | True if the handling model has a drift state; note the extra a_lat or boost it grants. |
| `reaction_seconds` | Start at 1.0 for general audience, 1.5 if the target is young/mobile players `[synthesis]`. |

Re-run the analysis whenever handling is retuned: a published kart-racing interview notes that course widths had to be reworked when the handling model changed [Nintendo Everything: MK8 interview].

## Track anatomy
- Start/finish straight: widest part of the track; grid must fit the full player count ("Lap length, race duration and player count").
- Sectors: 2-4 groups of corners with distinct character (fast sweepers, technical, stop-and-go). One memorable feature per sector `[synthesis]`.
- Corner types: hairpin (about 180 degrees, slowest), 90-degree, sweeper (large radius, near flat-out), chicane (quick left-right), esses (linked sweepers), increasing-radius (opens, forgiving), decreasing-radius (tightens, punishing; signpost it) `[convention]`.
- Runoff: flat recoverable ground outside corners. Arcade racers replace gravel with walls or soft slow-down surfaces; choose one rule and keep it everywhere.
- Skyline landmarks visible from most of the lap keep players oriented on twisting or anti-gravity layouts [Nintendo Everything: MK8 interview].

## Corners: radius versus speed
- Maximum steady corner speed: `v = sqrt(a_lat * r)` (the centripetal limit v = sqrt(mu g r) with mu g replaced by the measured `lateral_accel`) [OpenStax]. Rearranged: `r = v^2 / a_lat`.
- Use it both ways: pick the speed you want the corner taken at, derive the centerline radius; or read the corner table in `report.md` / `racing.json` and compare each corner speed to `top_speed` (`track.corners` counts corners of >= 12 degrees; `track.hairpins` those >= 150 degrees).
- Worked example: a_lat 60 studs/s^2, top speed 80 studs/s. Flat-out radius = 80^2 / 60 = about 107 studs. A 30-stud hairpin gives sqrt(60 x 30) = about 42 studs/s, i.e. a brake from 80 to 42.
- Braking distance into a corner: `d = (v_in^2 - v_corner^2) / (2 * brake)`. This is the braking zone length; it must fit on the preceding straight.
- Banking raises the usable limit [OpenStax]; the point-mass tool ignores it, so banked corners will be faster in play than modelled.
- Corner speed ratio (corner speed / top speed) guide `[synthesis]`: > 0.9 = flat-out kink (adds flow, not challenge); 0.6-0.9 = lift or drift corner; 0.35-0.6 = real braking corner; < 0.35 = hairpin, use 1-3 per lap.

## Width
- Express width as multiples of vehicle width, never raw studs. `track.min_width_ratio` = narrowest width / vehicle width.
- Calibration: real circuits require a minimum width of 12 m on new permanent tracks [FIA App. O]; for a car roughly 2 m wide that is about 6 vehicle widths `[synthesis]`. Copy the ratio idea, not the metres.
- Starting ratios `[synthesis]`: < 2 = single file, contact inevitable; 3 = side-by-side possible (`narrow_track` is raised below 3, major below 2); 4-6 = normal racing width; 6-8 at start grid, first corner, item-box rows and landing zones; widen corners on the inside by the racing-line offset.
- Chaos scales with players: with 12+ karts and items, bias one step wider than a time-trial track.
- Width change is a tool: narrow after a wide straight to create a braking contest; never narrow inside a blind section.

## Straights, braking zones and overtaking
- Passing happens where speed differences appear: end-of-straight braking zones, corner exits onto long straights, wide multi-line corners, item/boost pickups, alternate routes `[synthesis]`.
- A candidate overtaking zone = straight long enough to draw alongside + braking corner (speed ratio < 0.6) + width >= 3-4 vehicle widths at turn-in. `track.overtaking_zones` counts braking zones with a speed drop >= 25% of top speed, >= 1.5 s of flat-out running before them and width >= 2.5 vehicle widths; 0 raises `no_overtaking`.
- Straight length in seconds, not studs: real rules cap straights at 2 km [FIA App. O], which at racing speed is well under a minute. For arcade pacing start with the longest straight at 4-8 s at top speed and `track.full_throttle_share` (share of distance at >= 97% of top speed) between 0.45 and 0.65 `[synthesis]`.
- Too much full throttle = no skill expression; too little = stop-start fatigue and no room for items or slipstream.
- Follow a slow corner with a straight so a better exit is rewarded with a pass.

## Racing line
- The fast line widens the corner arc: enter at the outside edge, clip the apex on the inside, exit to the outside [Wikipedia: Racing line].
- Late apex: turn in later, apex past the geometric midpoint, straighter exit and earlier throttle; preferred before a long straight [Wikipedia: Racing line].
- Design uses: place boost pads, item boxes or coins on the ideal line to teach it; place hazards on the lazy inside line to punish cutting; make exit kerbs drivable so outside exits are safe.
- `track.lap_seconds_racing_line` versus `track.lap_seconds_centerline`: the gap is the skill headroom from line choice. Near zero = track too narrow or too straight to reward lines; start by wanting 5-12% `[synthesis]`.
- Linked corners: the exit of one fixes the entry of the next, so the first is sacrificed. That trade is where technical sections get depth.

## Drift corners
- Only relevant when `vehicle.drift` is true. A drift corner must last long enough to initiate, hold and release the drift: target 1.5 s or more of sustained arc, medium radius (speed ratio about 0.5-0.85), constant or opening radius `[synthesis]`.
- `track.drift_corners` counts corners of >= 60 degrees lasting >= 0.8 s at corner speed (looser than the 1.5 s target above); `few_drift_corners` (fewer than 2 when `vehicle.drift` is true) means the handling model's main skill has nowhere to be used. Start with 3-6 per lap, mixing left and right `[synthesis]`.
- Chain drifts with a short straight (0.5-1 s) between opposite-direction corners so players can transition.
- Avoid drift corners that end in a narrow exit or immediately into a jump: boost release needs room.

## Ramps, jumps and landing zones
- Launch at speed v and ramp angle th, landing `drop` studs below take-off: `t = (v sin th + sqrt((v sin th)^2 + 2 g drop)) / g`, `range = v cos th * t`. Same-height shortcut: `range = v^2 sin(2 th) / g`. g = Workspace.Gravity (196.2 studs/s^2 default [Roblox Workspace]) unless the vehicle applies its own.
- Compute range twice: at the slowest plausible launch speed (bumped, no boost) and the fastest (boost, drift release). The landing zone must cover both. `track.jumps_unsafe` / `unsafe_jump` flag jump markers (`ramp_angle`, `landing_start`, `landing_length`, optional `speed` / `min_speed`) whose slow (55%) or fast arc lands off the track, short of or past the landing zone, on a non-driving surface, with less clear road than speed x reaction time, harder than a 24-stud fall, or from a ramp over 30 degrees.
- Prefer table-tops (solid ground under the arc) over true gaps for mandatory jumps: slow players roll through instead of falling. Reserve true gaps for optional shortcuts.
- Landing zone: widen to 6-8 vehicle widths, keep it straight for at least 1 s of travel after touchdown, slope it down slightly along the flight path to soften impact, no corner or wall inside the landing scatter `[synthesis]`.
- The approach must be straight and visible for at least reaction time x speed so players can line up.
- Validate every jump in Play mode at min and max speed; physics vehicles pitch and bounce in ways a point mass does not.

## Shortcuts
No verified primary source on kart shortcut balance exists in this skill's bibliography; everything here is `[synthesis]`.
- Types: skill shortcut (hard line, jump, narrow gap), resource shortcut (needs a boost item to cross slow terrain), knowledge shortcut (hidden path), and unintended cut (geometry lets players skip track).
- Risk-reward: time saved on success should be modest (start at 1-3 s, or under about 5% of lap) and the failure cost should be roughly 1-2x the saving. If success is near-certain it becomes the main line and the real track dies; if it is never worth it, remove it.
- Every shortcut must rejoin before the next checkpoint or pass through its own checkpoint. `track_shortcut` / `track.shortcuts` report places where a cut of <= 1.5 track widths over clear ground skips >= 80 studs of track and saves >= 2 s; `track.shortcuts_unprotected` counts those with no checkpoint in the skipped section (major). Intended shortcuts built this way are counted too: record them.
- Fix unintended cuts with a checkpoint on the skipped section, a wall, or a slow surface. Do not rely on invisible walls where the cut looks driveable.
- Entrances to intended shortcuts should be visible but only readable at speed after a lap or two.

## Checkpoints, respawn and recovery
- Checkpoints do three jobs: lap validation (anti-cut), position ranking, and respawn anchoring. Markers carry `index`, `yaw`, `width`.
- Rules checked by the tool: indices ascending along the centerline (`checkpoint_order`), marker on the track (`checkpoint_off_track`), gate at least as wide as the track there (`checkpoint_narrow`, otherwise players pass beside it), spacing in seconds (`checkpoint_gap` above 12 s by default, `track.max_checkpoint_gap_seconds`), a gate turned away from the track direction (`checkpoint_facing`, info), and a track with no checkpoints at all (`checkpoint_missing`). A skippable section without a checkpoint shows up as an unprotected `track_shortcut`.
- Starting spacing: one checkpoint every 4-8 s of driving, denser around jumps, shortcuts and fall hazards `[synthesis]`.
- Respawn: place the kart on the centerline at the last passed checkpoint, facing `yaw` (down-track), with a short invulnerability/ghost window and partial speed. Never respawn into a wall, on a ramp lip, mid-corner apex, or facing backwards.
- Recovery cost should be about 2-4 s lost: enough to matter, not enough to end the race `[synthesis]`. Falls on mandatory sections should cost less than falls on optional shortcuts.
- Add a manual "reset" for stuck vehicles and an out-of-bounds/kill volume under every drop.

## Rubber-banding context
- Catch-up systems are a deliberate design requirement for keeping a mixed-skill field in contact, not a cheat to be hidden [Mark 2010]. They are tuned in code and items, but the track sets how much is needed.
- Track levers that reduce the need for strong rubber-banding `[synthesis]`: enough overtaking zones, item boxes placed before overtaking zones, slipstream-length straights, shortcuts usable with catch-up items, laps short enough that the field re-compresses.
- A track with zero overtaking zones forces all comeback potential into items and speed scaling, which players read as unfair.

## Readability at speed
- Sight distance needed to react: `d_react = speed x reaction_seconds`. To stop or slow for a hazard add braking distance: `d = v * t_react + (v^2 - v_target^2) / (2 * brake)` (standard kinematics).
- `track.blind_sections` / `blind_section` flag centerline samples where the visible track ahead is shorter than speed x reaction time (crests, walls on corner insides, tunnel exits); set the `camera_height` option to the real camera.
- Fixes: lower or open the inside wall, move the hazard past the crest, add repeated chevrons or a contrasting outside wall that shows corner direction before the track surface is visible, add a landmark above the corner.
- Signal language: one consistent visual each for boost, hazard, slow surface, shortcut entrance. Edges need value contrast against the surface; do not rely on hue alone.
- At high speed players read silhouettes and big shapes, not detail: keep trackside clutter away from decision points.

## Mobile steering accessibility
- Most Roblox users are on mobile and the bottom corners of the screen are reserved for thumb controls [Roblox design-for-roblox]. Thumb or tilt steering is coarser than a stick or keys.
- Track consequences `[synthesis]`: bias one width step wider than a PC-only track; avoid mandatory chicanes tighter than about 1 s between direction changes; avoid sections needing simultaneous steer + drift + item use; make wall contact a scrub of speed, not a full stop or death; keep fall hazards off the first third of the lap.
- Test on a real phone with thumbs covering the corners. HUD elements (minimap, position) must not sit under the thumbs.
- Offer steering assist or auto-accelerate in code; the track should still be completable without them.

## Lap length, race duration and player count
- Race duration = laps x lap time. Choose duration first (session length, mobile attention), then lap count, then lap length. Starting point `[synthesis]`: 2-4 minute races, 3 laps, 40-80 s laps; sprint (point-to-point) courses 60-150 s.
- Short laps (< 30 s) cause lapping and traffic with full lobbies; long laps (> 100 s) are hard to learn and spread the field out of contact.
- Track length sanity: field length at start = rows x (vehicle length + gap). Grid rows of 2-4 karts; the start straight must hold the whole grid plus about 2 s of acceleration before the first braking zone, and the first corner should be wide and medium speed to avoid a pile-up.
- More players -> wider track, more overtaking zones, more item-box rows (each row at least as many boxes as half the lobby), longer start straight.

## Skating and running racers
- The "vehicle" is the character or a board: fill the profile with measured values. Default walk speed is 16 studs/s [Roblox Humanoid]; avatar and board dimensions are not published, so measure the real character.
- Characters turn almost instantly, so corner radius rarely limits speed; difficulty comes from jumps, obstacles, route choice and momentum mechanics. Set `lateral_accel` high and rely on jump/obstacle checks (see `obstacle-courses.md` for jump envelopes).
- Skating with momentum behaves like a low-grip vehicle: measure a_lat by circle test and treat banks and bowls as corners.
- Width in multiples of character width: 6+ at the start, 3+ anywhere players must pass.

## Workflow
1. Measure the vehicle ("Calibrate the vehicle first") and write `profile.json`.
2. `python scripts/rld.py generate circuit --profile profile.json --out layout.json` for a starting closed loop with barriers and checkpoints (no jump is generated: add `jump` markers by hand), or write `track.centerline` (list of [x,y,z]), `track.width`, checkpoint and jump markers into a layout taken from the place.
3. Run `rld.py racing`; fix findings in this order: checkpoint_* and track_shortcut (correctness), unsafe_jump, narrow_track, blind_section, then no_overtaking and few_drift_corners (quality).
4. Timed laps in Play mode by 2+ skill levels; compare with the model and recalibrate.
5. Full-lobby playtest; use `rld.py telemetry` for the falls-and-collisions heatmap and the checkpoint fail-rate table (`telemetry_checkpoint_wall`); `rld.py perf` for a static complexity census (not FPS).

## Metrics and thresholds
All ranges are starting points to tune by playtest. "Rubric" = the `racing` rule in `templates/rubrics/` (full marks / zero).

| Design intent | Metric or measurement | Suggested starting range |
|---|---|---|
| Lap fits session | `track.lap_seconds_racing_line`, timed laps | 40-80 s `[synthesis]` |
| Line choice matters | (centerline - racing line) / centerline lap time | 5-12% `[synthesis]` |
| Speed with rhythm | `track.full_throttle_share` | 0.45-0.65 `[synthesis]`; rubric full marks 0.35-0.65 |
| Straights not boring | `track.longest_straight` / top_speed | 4-8 s `[synthesis]`; real cap 2 km is calibration only [FIA App. O] |
| Room to race | `track.min_width_ratio` | >= 3 everywhere, 4-6 typical `[synthesis]`; rubric 4 / 2; real reference about 6 from 12 m [FIA App. O] |
| Passing exists | `track.overtaking_zones` | >= 2 per lap is the floor `[synthesis]`; rubric full marks at 3, zero at 0 |
| Corner variety | `track.corners`, `track.hairpins` | 8-14 corners (rubric full marks at 8, zero at 2), 1-3 hairpins `[synthesis]` |
| Drift has a home | `track.drift_corners` | 3-6 if drift exists `[synthesis]`; the rubric scores it (3 / 0) even without drift: re-weight `skill_expression` then |
| Jumps always land | `track.jumps_unsafe` | 0 |
| Laps are valid | `track.checkpoint_issues`, `track.shortcuts_unprotected`, `track.shortcuts` | 0 issues, 0 unprotected; the rubric also scores total shortcuts (0 / 4), so intended ones cost a little |
| Cheap recovery | `track.max_checkpoint_gap_seconds` | 4-8 s `[synthesis]`; rubric 8 s / 20 s; `checkpoint_gap` above 12 s |
| Corners readable | `track.blind_sections`; sight >= speed x reaction time | 0 unintended |
| Corner speed | v = sqrt(a_lat * r) per corner | per "Corners: radius versus speed" [OpenStax] |
| Model trustworthy | timed human lap / model lap | 0.9-1.1 `[synthesis]` |

## Common failure patterns
| Symptom | Finding / tool | Fix |
|---|---|---|
| Procession, nobody passes | `no_overtaking`, low `track.overtaking_zones` | Add a straight into a braking corner, widen turn-in, add item row before it. |
| Pile-up at first corner | `narrow_track` near start, telemetry crash heatmap | Widen to 6-8 ratios, lengthen start straight, make turn 1 medium speed. |
| Players fall short or overshoot a jump | `unsafe_jump` | Change to table-top, lengthen landing, straighten approach, cap boost before ramp. |
| Lap counted after cutting across infield | `track_shortcut` (unprotected), `checkpoint_missing` | Add checkpoint on the skipped section or block the cut. |
| Checkpoint skipped by driving beside it | `checkpoint_narrow`, `checkpoint_off_track` | Span full track width plus margin; recentre on the centerline. |
| Respawn far back, players quit | `checkpoint_gap` | Add checkpoints; respawn facing `yaw` with partial speed. |
| Players hit walls they could not see | `blind_section` | Open the inside sightline, add chevrons, move hazard. |
| Drifting feels pointless | `few_drift_corners` | Add medium-radius sustained corners; link opposite pairs. |
| Flat-out everywhere, no skill | `track.full_throttle_share` well above 0.65 | Tighten 2-3 corners below speed ratio 0.6. |
| Model lap far from real lap | timed laps | Re-measure a_lat and brake; check banking and boosts. |
| Mobile players finish last regardless of skill | device-split telemetry, phone playtest | Widen, soften chicanes, reduce wall penalties. |

## Review checklist
- [ ] Vehicle profile measured from the real vehicle in Play mode; units studs and seconds.
- [ ] Every corner has an intended speed and a radius derived from v = sqrt(a_lat * r).
- [ ] Minimum width ratio >= 3; start, first corner and landings widened.
- [ ] At least 2 overtaking zones; longest straight 4-8 s.
- [ ] Racing-line lap is meaningfully faster than the centerline lap.
- [ ] Drift corners present and sustained if the handling model has drift.
- [ ] Every jump lands at both minimum and maximum launch speed; mandatory jumps are table-tops.
- [ ] Shortcuts: intended ones balanced, unintended ones closed, all checkpoint-protected.
- [ ] Checkpoints ordered, full-width, 4-8 s apart; respawn faces down-track on safe ground.
- [ ] No unintended blind sections; signal language consistent.
- [ ] Phone playtest with thumbs done; HUD clear of thumb zones.
- [ ] Race duration, lap count and grid sized for the maximum player count.
- [ ] Tool estimates labelled as estimates; timed laps and full-lobby playtest recorded.
- [ ] Guidance tagged `[synthesis]` treated as tunable, not as rule.
