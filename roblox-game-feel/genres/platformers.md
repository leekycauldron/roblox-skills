# Platformers — game feel guide

The player runs, jumps, lands and corrects, and the game is the character controller: a jump the player can predict, learn and master. The genre sells control and trust. When it works, the character does exactly what the player intended, a mistimed jump feels like the player's mistake, and landing a hard sequence feels earned. Good feels like instant response, a jump that is the same every time, enough mid-air control to rescue a misjudged leap, and forgiveness at the edges so near-misses work.

## What carries the feel

- Movement (weight 24) dominates because jump arc, acceleration, stopping and air control are the core mechanic, not a supporting system.
- Input responsiveness (14) is next: jump timing is the main skill, so a late jump response is felt immediately.
- Camera (12) keeps the landing in view and must not move in a way that hides the next platform.
- Animation (7) and mobile (9) are secondary but matter: readable takeoff and landing poses, and thumb-friendly jump buttons.
- Physics (6) affects moving platforms, conveyors and collisions, where unpredictability destroys the jump rhythm.

## Audit plan

1. `inspect_gameplay` on Edit: record `jump_height_setting` or `jump_power_setting`, `walk_speed_setting`, `gravity`, `auto_jump_enabled` and `camera_type`.
2. `movement_audit` in `drive` mode on 50 or more studs of flat ground with `jumps = 5`. This gives acceleration, stop, reversal, jump height, fall ratio and the repeatability metric `jump_height_cv_pct`.
3. `movement_audit` in `observe` mode with `duration = 20` for custom controllers or abilities (double jump, dash, wall jump, sprint): perform each, with a fixed input pattern, several times. Compare repeated attempts rather than relying on a single run.
4. `input_latency_audit` in Client playtest with `duration = 12`: press jump, dash and any action button with at least 0.6 s between presses; `ignoreKeys` removes the movement keys by default, so keep the jump key out of it. Note `input_to_motion_ms` for the jump.
5. `camera_audit` `duration = 15` while running, jumping across gaps, landing from height and moving through tight spaces. Look at `occluded_pct`, `subject_offscreen_pct` and `follow_lag_studs_p95`.
6. `physics_audit` on the Server `duration = 10` with moving platforms and conveyors active; check `fling_events`, `character_fling_events` and `jitter_parts`.
7. `animation_audit` in Client for locomotion tracks and `moving_without_locomotion_anim_pct`.
8. `mobile_audit` at a phone viewport (jump button placement is critical), then `performance_audit` over a busy section.
9. If the character has a custom controller that `drive` mode cannot steer, repeat the same jump ten times in `observe` mode and compare the recorded jump heights by hand.

## Reading the numbers

| Metric | Typical good range | Why / what it feels like when off |
|---|---|---|
| `movement_audit.jump_height_cv_pct` | at most 3 (profile target) | A jump that varies run to run cannot be learned. |
| `movement_audit.time_to_max_speed_s` | at most 0.3 (profile target) for precision; momentum games may exceed it | Slow ramp undermines small-platform control unless it is the design. |
| `movement_audit.stop_distance_studs` | at most 4 (profile target) | Players must be able to stop on a small platform. |
| `movement_audit.jump_fall_ratio` | at most 1.0 (profile target); fall time divided by rise time | Falling as fast or faster than rising makes landings easier to place; above 1 feels floaty. |
| `movement_audit.air_control_ratio` | at least 0.5 (profile target) | Mid-air correction is how players fix misjudged jumps. |
| `movement_audit.jump_time_to_apex_s` | 0.3 to 0.5 (convention) | Much longer reads as floaty, much shorter as twitchy. |
| `input_latency_audit.input_to_motion_ms_p95` | at most 70 ms (profile target) | Jump timing is the core skill. |
| `movement_audit.reversal_time_s` | at most 0.3 (convention) | Slow reversals feel like ice and break small-platform play. |
| `camera_audit.follow_lag_studs_p95` | low, around 4 or less (convention) | Camera drift hides landing spots. |
| `physics_audit.fling_events` | 0 (convention) | Random launches make levels unfair. |

## Design levers

- Coyote time: allow jumping for 0.06 to 0.12 s after leaving a ledge, using `InputBuffer.grace(0.1)` and `Mark()` while grounded. Keep it consistent for every jump.
- Jump buffering: hold a jump press for 0.08 to 0.15 s with `InputBuffer.new({ window = 0.12 })` and `Consume("Jump")` on landing.
- Variable jump height: cut upward velocity when the button is released early, so tapping gives a short hop and holding a full jump.
- Faster fall than rise: raise effective gravity while falling (commonly 1.3 to 2 times the rising gravity, convention) so the arc lands crisply. `jump_fall_ratio` is fall time divided by rise time, so this pushes it below 1.
- Edge forgiveness: add a small corner correction (a few studs) for head bumps and ledge grabs rather than denying a jump that almost made it.
- Keep the Humanoid's `JumpPower` or `JumpHeight` stable and expose it as one tunable, then verify `jump_height_cv_pct` after every change; avoid per-frame random modifiers.
- Landing feedback: a short squash pose, dust effect (pooled with `EffectPool`) and footstep with `AudioVariation`, but no camera shake on routine landings; scale camera response with fall height.
- Camera: lead the look direction slightly, keep the player in the lower third when falling, and avoid auto-rotation during jumps.
- Treat moving platforms as part of the character's frame of reference: carry the player's velocity at takeoff so jumps from them land where the player expects.
- Show a ground-contact cue (a blob shadow or ring under the character) so the landing spot is readable in mid-air; this is often worth more than extra air control.

## Do not apply here

- Momentum acceleration and slide on stop, unless the game is intentionally a momentum platformer; precision platformers want near-instant velocity.
- Hit-stop and heavy screen shake on ordinary actions. They break rhythm and obscure landing spots.
- Random variance in jump or movement values. Repeatability is the point.
- Long input locks for attack or landing animations; players should be able to jump again on landing.
- Cinematic camera moves during platforming sections.

## Mobile notes

- Jump is the most-pressed button: place it where the thumb rests, at least 64 px, and clear of the default jump zone conflicts (`mobile_audit.buttons_in_jump_conflict_zone` at 0).
- Add a slightly longer jump buffer on touch (0.12 to 0.18 s) and make variable-height jumps work on press-and-hold.
- Auto-jump (`mobile_audit.auto_jump_enabled`) can interfere with precision jumps; offer a way to disable it if the game relies on timing.
- Keep the camera from needing a second finger for adjustment during platforming; auto-follow is better.

## Fairness and ethics

- For races or leaderboards, completion times and checkpoint progress are validated on the server; speed, position and teleport checks stay server-side.
- Do not use hidden difficulty spikes or frustrating random hazards to prompt purchases such as skips or extra lives, especially for young players.
- Assist options (wider coyote time, slower hazards) should be available to all and presented without shame.
