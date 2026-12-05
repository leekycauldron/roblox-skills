# Shooters — game feel guide

The player is aiming, moving and firing in short loops: find a target, peek, track, fire, confirm the hit, reset. The genre sells precision and certainty. A good shooter feels like the crosshair is attached to the hand: the shot leaves on the press, the hit confirms the instant damage lands, and nothing in the presentation shoves the aim point somewhere the player did not put it. Weapons should feel different from each other mostly through sound, recoil pattern and timing, not through screen-filling effects.

## What carries the feel

- Combat feedback (weight 16) leads because the player's only proof that a shot worked is the hit marker, hit sound and damage number arriving with the damage.
- Input responsiveness (14) is next: the muzzle flash, sound and recoil must answer the fire press on the next frame or two, or the weapon feels laggy before anything else is judged.
- Network (10) matters because hit validation and the gap between "my shot looked good" and "the server agreed" decide whether the game feels fair.
- Camera (9) is where shooters most often go wrong: recoil and shake must stay small and predictable, because they directly move the aim.
- Movement (8) needs fast starts and stops so strafing, peeking and counter-strafing are the player's decisions rather than the character's inertia.
- Audio (8) carries most of the weapon identity and the hit confirmation, and is cheap to get right.

## Audit plan

1. `inspect_gameplay` on Edit. Confirm the genre guess and check authority mode and camera type.
2. `input_latency_audit` in Client playtest, `duration = 12`, `window = 0.6`. Fire single shots with at least 0.6 s between presses, then switch weapons, reload and aim down sights. Do not hold fire; held fire hides per-press latency.
3. `combat_audit` with `attackInputs = { "MouseButton1" }` (add `"MouseButton2"` if aim-down-sights has its own feedback) against a dummy or bot in range. Fire single shots spaced over `window = 1.5`, then a few bursts, then take damage once so `damage_taken_without_feedback_pct` is populated.
4. `movement_audit` in `observe` mode, `duration = 10`: strafe left-right, tap to stop, jump, sprint, crouch. `drive` mode is fine as a baseline for plain Humanoid movement.
5. `camera_audit` `duration = 10`: fire a full magazine, aim down sights, land from a height, take a hit. Keep the mouse still so all jitter is the game's own.
6. `network_audit` in `echo_measure` mode under simulated latency (Studio skill `rbx-network-simulator`); state the simulated conditions. Then `mode = "traffic"` while firing to see if fire remotes are spammed.
7. `audio_audit` `duration = 12` while firing and getting hit, for back-to-back repeats and stacking.
8. `performance_audit` during the heaviest exchange (full server, explosions) and once idle. Last, `mobile_audit` at a phone viewport.
9. Record 20 s of video with the Studio MCP and check by eye that muzzle flash, tracer and hit marker line up with the crosshair at the moment of firing.

## Reading the numbers

| Metric | Typical good range | Why / what it feels like when off |
|---|---|---|
| `input_latency_audit.input_to_any_feedback_ms_p95` | at most 70 ms (profile target) | Above it, firing feels delayed; players compare against other shooters. |
| `combat_audit.damage_to_feedback_ms_p50` | at most 50 ms (profile target) | Late hit markers read as missed shots or server lag. |
| `combat_audit.attacks_without_feedback_pct` | under 5 (convention) | Silent hits make players re-fire and distrust the weapon. |
| `camera_audit.shake_peak_deg` | at most 2.5 (profile target) | Shake past a few degrees moves the aim point and fights the player. |
| `camera_audit.roll_peak_deg` | under 1 (convention) | Roll while aiming reads as the world tilting under the crosshair. |
| `movement_audit.time_to_max_speed_s` | at most 0.3 (profile target) | Slow ramp makes strafe-peeking mushy. |
| `movement_audit.stop_time_s` | at most 0.25 (profile target) | Long stops make counter-strafing impossible to time. |
| `performance_audit.frame_ms_p95` | at most 25 ms (profile target) | Aim tracking degrades quickly below 40 FPS. |
| `network_audit.remote_rtt_ms_p95` | game-specific; report the simulated condition | The floor for how long a server-confirmed hit takes to appear. |

## Design levers

- Fire feedback is local and immediate: play the muzzle effect, shot sound and recoil on the press, without waiting for the server (cosmetic prediction only).
- Confirm hits from the server with `HitFeedback:Confirm`, and use `HitFeedback:Predict` for a faint marker if latency is high. Reconcile so a predicted marker never shows for a miss the server rejects.
- Recoil is aim-affecting and should be learnable: a fixed or seeded pattern via `CameraFeedback:Recoil(degUp, degSide)`, typically 0.3 to 1.5 degrees per shot, recovering over 0.1 to 0.3 s. Keep it deterministic so players can master it.
- Keep `CameraFeedback:AddTrauma` small for hit reactions (0.1 to 0.2) and reserve larger values for explosions near the player; clamp with `maxAngleDeg` at or below 2.
- Use `CameraFeedback:KickFov` of 1 to 3 degrees for firing and a smooth FOV change for aim-down-sights; lock sensitivity changes to the FOV so aim stays consistent.
- Vary hit and footstep audio with `AudioVariation` (pitch 0.05 to 0.08, `maxVoices` 3 to 4) and give headshots, kills and armor hits distinct cues. A single repeated sample fatigues fast at high fire rates.
- Pool tracers, impacts and shell casings with `EffectPool` and set `cullDistance` so distant fire does not cost frames; mark hit confirmation `critical = true`.
- Route all feedback strength through `FeedbackController:Scale`, with separate sliders for shake and flash, so players can turn camera effects down.
- Keep spread and bloom honest: show the crosshair's real spread so a miss has a visible cause; tie it to the same server-side spread value that decides the shot.
- Give reloads and weapon swaps a sound and animation cue at the point they become cancelable or complete, so the player knows when the weapon is ready without looking at the ammo counter.

## Do not apply here

- Heavy hit-stop. Freezing the shooter's animation or view on a hit breaks tracking; keep any hit-stop on the victim's animation only, at 0.02 s or less.
- Camera shake while aiming. Impact shake that rotates the view past about 2 degrees makes sustained fire inaccurate. Use FOV kick and viewmodel motion instead.
- Momentum acceleration and slide-in on stops. Shooters want near-instant velocity changes.
- Long ability or reload cinematics that lock input. Reload animations should be cancelable by weapon swap.
- Large fullscreen flashes on every hit. They hide the target the player is still tracking.

## Mobile notes

- Fire and aim sit under thumbs: give the fire button at least 64 px, keep it clear of the jump button and thumbstick zones (`mobile_audit.buttons_in_jump_conflict_zone`, `buttons_in_thumbstick_conflict_zone` should be 0).
- Touch aim needs more tolerance than a mouse; lower sensitivity defaults and let players drag-to-aim and fire with the other thumb.
- Offer an optional auto-fire when the crosshair is over a target, applied to every player on that device class so it is consistent.
- Budget frame time for low-end phones: test `performance_audit.frame_ms_p95` with the device simulator and cut particles before cutting hit feedback.

## Fairness and ethics

- Damage, ammo, cooldowns and hit validation stay on the server. The client sends intent (fire, aim direction); it never reports "I hit X for Y". Prediction is cosmetic.
- Any aim assist must respect line of sight, be the same strength for everyone on that input type, and be disclosed in settings.
- Rewind or lag compensation, if used, should be bounded and documented; do not let high-ping players see hit markers the server will reject.
