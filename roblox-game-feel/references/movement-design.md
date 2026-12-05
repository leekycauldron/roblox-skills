# Movement design

For designing, auditing or tuning how a character or vehicle moves. Measure with `scripts/movement_audit.luau`.

## Decide the model first

There are two honest choices, and mixing them by accident is the usual source of bad movement:

- **Immediate:** near-instant top speed and stop. Reads as precise and responsive. Right for shooters, most platformers, mobile games with imprecise thumbsticks. Needs animation, camera and sound to supply the weight the motion lacks.
- **Momentum:** speed builds and bleeds. Reads as weighty, fast, skilful. Right for racing, skating, flight, some movement shooters. Needs generous level geometry and strong readouts of current speed.

Do not add acceleration or smoothing by default. Ask what the intended feel is; then make the curve deliberate.

## The numbers and what they feel like

| Measurement (`movement_audit`) | Immediate model | Momentum model | Off-target feels like |
|---|---|---|---|
| `time_to_max_speed_s` | 0 to 0.2 | 0.4 to 2+ | too long: sluggish; zero with no animation support: robotic |
| `stop_time_s`, `stop_distance_studs` | under 0.2 s, under about 3 studs | by design | long: slippery, players overshoot platforms |
| `reversal_time_s` | under 0.25 | by design | long: cannot dodge or strafe |
| `jump_time_to_apex_s` | 0.25 to 0.4 | similar | long: floaty |
| `jump_fall_ratio` (fall time / rise time) | 0.7 to 1.0 | similar | above 1: hangs then drifts down; well below 0.6: slams |
| `air_control_ratio` | 0.5 to 1.0 | 0.2 to 0.6 | low in a platformer: a misjudged jump cannot be saved |
| `jump_height_cv_pct` | under 3 | under 3 | high: unlearnable. Always a defect |
| `speed_cv_pct` | under 5 | under 5 while holding | high: stutter. Always a defect |
| `input_to_motion_ms` | one or two frames | one or two frames | high: a delay before motion. Always a defect |

Ranges are conventions from well-regarded games, not laws. The last three rows are defects in any genre.

Roblox defaults for reference: WalkSpeed 16 studs/s, JumpHeight 7.2 studs, gravity 196.2. The default Humanoid reaches top speed in roughly a tenth of a second and has full air control.

## Techniques

- **Coyote time:** allow a jump for 0.06 to 0.12 s after leaving a ledge. `modules/InputBuffer.luau` `InputBuffer.grace`.
- **Jump buffering:** remember a jump press for 0.08 to 0.15 s and fire it on landing. `InputBuffer:Press` / `:Consume`.
- **Variable jump height:** cut upward velocity (multiply by about 0.4 to 0.5) when jump is released early. On a Humanoid, set `AssemblyLinearVelocity` Y once on release; do not change `JumpHeight` mid-air.
- **Faster fall:** raise effective gravity while descending (1.5 to 2 times) for a tighter arc. Apply as a `VectorForce` or by adjusting velocity with dt; never per frame without dt.
- **Apex hang:** slightly reduce gravity near the apex (when |vertical speed| is small) for more air control time. Subtle: 0.5 to 0.7 times for under 0.1 s.
- **Acceleration curves:** drive WalkSpeed (or a `ControllerManager`'s `BaseMoveSpeed` and `GroundController.AccelerationTime`) from a curve of time-since-input, not a constant ramp. Fast start, soft top.
- **Sprint:** change speed over 0.1 to 0.2 s and sell it with FOV (`CameraFeedback:SetSpeedFov`), animation speed and footstep cadence. Speed alone is hard to perceive.
- **Dash:** fixed distance, fixed duration (0.12 to 0.25 s), short end lag, clear cooldown readout. Measure distance in `observe` mode and export it for level design.
- **Landing:** a small camera impulse, a dust effect and a sound scaled by fall speed. No control lock unless fall damage is a mechanic.
- **Ledge forgiveness:** let a character who clips a ledge by a small amount step up instead of bonking. Check `Humanoid.HipHeight` and collision shapes before writing custom code.

## Animation synchronisation

Movement reads through the legs. Match run animation playback speed to actual ground speed (default Animate script scales with WalkSpeed/16), or the feet slide. A character moving with no locomotion track is flagged by `animation_audit` (MOVING_WITHOUT_LOCOMOTION_ANIM).

## Custom controllers and Server Authority

- Custom controllers (velocity-driven, `ControllerManager`, vehicles) do not respond to `Humanoid:Move`, so use `movement_audit` in `observe` mode with real key input.
- Under `Workspace.AuthorityMode = Server`, movement code runs in `RunService:BindToSimulation` at a fixed 60 Hz and may be re-simulated. Use `time()` inside it, read input through InputActions, and expect the tools' client-side timings to include prediction.
- With default client-owned characters, movement is already locally immediate. Lag in movement there is almost always a script waiting on something, not the network.

## Frame-rate dependence

Any per-frame position change or smoothing without dt is a bug on some device. `source_scan` flags the code pattern (FRAME_DEP_MOTION, CONSTANT_LERP_SMOOTHING). To confirm by measurement, run `movement_audit` twice with different frame caps and compare with `generate_report.py --baseline`; speeds and jump heights should match within a few percent.

## Hand-off

`generate_report.py` writes `traversal_capabilities.json` (speed, jump height, air time, jump distance, stop distance, character size). Level design uses it for gap widths, platform sizes and cover spacing. Re-export whenever movement values change.
