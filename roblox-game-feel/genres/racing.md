# Racing — game feel guide

The player steers a vehicle through a course, balancing speed against control, and feels the car through the camera, the sound and the way it grips or slides. The genre sells speed and trust: the car responds the same way every time, the camera makes velocity visible, and mistakes feel like the player's own. Good feels like the vehicle is a predictable extension of the hands, with a clear sense of grip, weight and acceleration, and a world that streams past quickly enough to feel fast without hiding the road.

Combat weight is 0 for this genre. Skip `combat_audit` entirely; do not report combat findings.

## What carries the feel

- Movement (weight 20) dominates because throttle response, steering response and top speed are the whole interaction; the car's acceleration curve is the game.
- Camera (13) sells speed more than any other system: FOV, follow distance and lag are what turn a number into a sensation of velocity.
- Input responsiveness (12) matters for steering: late or filtered steering makes corrections overshoot.
- Physics (12) decides whether the handling is trustworthy; unexplained flips, flings or sticky collisions destroy confidence.
- Audio (9) is the second speed cue: engine pitch, wind and tire noise make acceleration audible.
- Network (7) shows up in collisions with other cars, which must not teleport or rubber-band visibly.

## Audit plan

1. `inspect_gameplay` on Edit; confirm vehicle type (VehicleSeat, custom constraints, or a custom controller) and camera type.
2. `movement_audit` in `observe` mode, `duration = 15`, since `drive` mode steers a Humanoid and will not drive a vehicle. In the vehicle: full throttle from standstill to top speed, brake to a stop, a full-lock turn at low speed, a high-speed lane change, and a reverse. Use the Studio MCP keyboard tool or play it yourself. Do not use the Humanoid-oriented `jump` and `air_control_ratio` rows.
3. `camera_audit` `duration = 15` over the same run plus a boost or nitro if present and a collision. Read `fov_range_deg`, `follow_lag_studs_p95`, `shake_peak_deg` and `roll_peak_deg`.
4. `physics_audit` on the Server, `duration = 15`, with `flingSpeed` raised above the vehicle's real top speed (in studs per second) so normal driving is not flagged. Hit curbs, ramps, walls and other cars; check `fling_events` and `jitter_parts`.
5. `input_latency_audit` in Client playtest, `duration = 12`: tap boost, handbrake, horn, and respawn rather than steering keys, since steering is continuous and covered by motion. Set `includeMovementKeys = true` only if you want to time raw steering presses.
6. `audio_audit` `duration = 15` across a full acceleration and gear-shift run for stacking and repeats.
7. `performance_audit` at top speed (streaming in new track) and in a crowded start grid; then `network_audit` `mode = "traffic"` with several cars if multiplayer. Finish with `mobile_audit`.
8. Compare two laps at the same speed with camera effects on and off to see how much of the sense of speed comes from FOV and sound.

## Reading the numbers

| Metric | Typical good range | Why / what it feels like when off |
|---|---|---|
| `camera_audit.fov_range_deg` | at least 5 (profile target); 8 to 20 is a common spread | A static FOV undersells speed. |
| `camera_audit.follow_lag_studs_p95` | at most 12 (profile target) | More than that and the car drifts out of frame at top speed. |
| `camera_audit.fov_rate_max_deg_s` | under about 40 (convention) | A fast FOV snap on boost reads as a jolt rather than acceleration. |
| `camera_audit.shake_rms_deg` | under 0.5 (convention) | Continuous shake at speed is tiring; use it sparingly for boost and impacts. |
| `camera_audit.roll_peak_deg` | 2 to 8 in corners (convention) | Some banking helps cornering feel; large roll causes motion discomfort. |
| `physics_audit.fling_events` | 0 (profile target) | Unintended launches destroy trust in the handling model. |
| `physics_audit.jitter_parts` | 0 (convention) | Vibrating parts read as broken suspension. |
| `movement_audit.speed_cv_pct` | low at a held throttle (convention) | A noisy speed at constant throttle feels unstable. |
| `performance_audit.frame_ms_p95` | at most 25 ms (profile target) | Steering correction needs a stable frame rate. |
| `input_latency_audit.input_to_motion_ms_p95` | at most 100 ms (universal convention) | Steering that arrives late causes overcorrection. |

## Design levers

- Smooth steering input with a small speed-dependent steering angle limit (full lock at low speed, a few degrees at top speed); never just clamp the raw input.
- Build the acceleration curve explicitly: strong torque off the line, tapering to top speed, and a distinct engine pitch curve driven by speed.
- Widen FOV with speed via `CameraFeedback:SetSpeedFov(speed / topSpeed)`; 5 to 20 degrees across the speed range is a typical spread, smoothed so there are no steps.
- Let the camera trail slightly behind and above the vehicle, with lag growing with speed, and keep the car in the frame center; `follow_lag_studs_p95` under 12 is the profile target.
- Use a boost kick sparingly: `CameraFeedback:KickFov(6)` plus a short impulse, with speed lines or a wind sound as the supporting cue.
- Assign vehicle network ownership to the driver so steering is responsive locally (`SetNetworkOwner`), and let the server validate speed and position bounds instead of trusting position.
- Drive engine and tire audio from continuous parameters (speed, throttle, slip) using `PlaybackSpeed` and volume smoothing; use `AudioVariation` for one-shots such as impacts and gear shifts.
- Give collisions a short impulse and sound, not a lasting camera effect, so the driver recovers control immediately.
- Keep the horizon stable: avoid tilting the whole camera during hard turns, and instead bank the vehicle model and nudge the camera offset.
- Add a short skid or tire-squeal cue before grip is lost so players feel the limit coming; a limit that gives no warning cannot be learned.

## Do not apply here

- Combat tooling and hit-stop. There is no combat; hit-stop on a collision freezes the whole race.
- Instant-stop movement targets. Cars should have inertia; do not apply the shooters' `stop_time_s` target.
- Strong rotational shake as a constant effect. Speed comes from FOV and sound, and constant shake blurs the road.
- Jump height and coyote time targets. They apply to Humanoid jumping, not vehicles.
- Snapping the camera behind the car after every turn; a slow recenter reads as natural and a snap reads as nausea.

## Mobile notes

- Tilt steering needs a sensitivity slider and a visible calibration; also offer on-screen left-right buttons or a wheel.
- Make throttle automatic by default on touch with a brake button; separate throttle and brake buttons must be well apart.
- Mobile players are more sensitive to frame drops during steering, so measure `performance_audit.frame_ms_p95` at the phone viewport.
- Keep drift, boost and respawn buttons clear of the steering area (`mobile_audit.overlapping_button_pairs` at 0).

## Fairness and ethics

- Vehicle position and lap progress are validated on the server (bounds and checkpoints); client-owned physics is fine for feel, but result times must be server-confirmed.
- Rubber-banding for AI should be disclosed in difficulty settings or kept mild; do not hide it in competitive modes.
- Collisions between players should be symmetric; do not let ownership or lag decide who wins a bump.
