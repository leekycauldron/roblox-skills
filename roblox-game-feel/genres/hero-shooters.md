# Hero Shooters — game feel guide

The player picks a character with a kit (a weapon, two or three abilities, an ultimate) and fights in team skirmishes. Moment to moment they aim, use cooldowns on read, and track what teammates and enemies are doing. The genre sells readable chaos: when five abilities land at once the player still knows what hit them, who is on which team, and whether their own ability worked. Good feels like a shooter's precision plus a clear, honest ability language, where every wind-up, effect and cooldown can be read at a glance.

## What carries the feel

- Combat feedback (weight 15) leads because the player needs both hit confirmation and ability confirmation, and each hero's identity lives in how those land.
- Input responsiveness (12): an ability press must be acknowledged immediately even when the effect has a wind-up, or players assume it did not register and press again.
- Visual clarity (11) is unusually high here: team colors, telegraphs and ability areas must stay legible in a stack of overlapping effects.
- Network (10) governs whether abilities and hit confirmation agree between clients, which decides how fair a fight feels.
- Camera (8) must stay stable under ability shake so aiming heroes can still aim.
- Audio (8) is the main way to tell abilities apart off screen and to confirm cooldown readiness.

## Audit plan

1. `inspect_gameplay` on Edit to confirm the genre, camera type and authority mode.
2. `input_latency_audit` in Client playtest, `duration = 14`, `window = 0.6`. Press each ability key (for example `Q`, `E`, `F`, `R`) one at a time, then the primary fire, spaced over 0.6 s. Hold-to-channel abilities should be tapped, not held, for this tool.
3. `combat_audit` with `attackInputs` set to the weapon and ability keys, for example `{ "MouseButton1", "E", "Q" }`, against a dummy or bot. Use `window = 1.5`; for abilities with long delays raise `window` to cover the effect time. Also take damage once.
4. `camera_audit` `duration = 12`: fire an ability that has shake or FOV change, use the ultimate, take an explosion, and land from a height.
5. `vfx_audit` on Edit for static emitter budgets, then in Client playtest `duration = 10` during a full team fight or as many abilities at once as you can trigger. Check `particles_steady_estimate` against the 6000 profile target.
6. `performance_audit` in the same fight and once idle. Fights are the worst case.
7. `movement_audit` in `observe` mode while using movement abilities (dash, grapple, double jump). Do not use `drive` for custom controllers.
8. `audio_audit` `duration = 15` during the fight for stacking and concurrency, then `network_audit` `mode = "traffic"` for ability remote spam, then `mobile_audit` at a phone viewport.
9. Capture video of a full-team fight with the Studio MCP and judge whether ally, enemy and telegraph effects can still be told apart by eye.

## Reading the numbers

| Metric | Typical good range | Why / what it feels like when off |
|---|---|---|
| `input_latency_audit.input_to_any_feedback_ms_p95` | at most 80 ms (profile target) | Abilities with wind-up still need an immediate acknowledgement. |
| `combat_audit.damage_to_feedback_ms_p50` | at most 50 ms (profile target) | Late confirmation makes abilities feel like they missed. |
| `combat_audit.attacks_without_feedback_pct` | under 5 (convention) | An ability that does something and shows nothing reads as broken. |
| `camera_audit.shake_peak_deg` | at most 3 (profile target) | Ability shake past that moves the aim point. |
| `camera_audit.fov_rate_max_deg_s` | under about 60 (convention) | Faster FOV swings during ultimates read as lurches and cause discomfort. |
| `vfx_audit.particles_steady_estimate` | at most 6000 (profile target) | Team fights stack effects; a high base budget starves the fight. |
| `vfx_audit.fx_instances_created_per_s` | low and steady, near zero once pooled (convention) | Per-cast instance creation shows up as hitches in fights. |
| `movement_audit.time_to_max_speed_s` | at most 0.35 (profile target) | Heroes may carry more weight than a pure shooter, but not sluggishness. |
| `performance_audit.frame_ms_p95` | measure in a full fight; convention at most 33 ms | Dips in team fights are when players are most likely to die. |

## Design levers

- Give every ability a three-part language: a short telegraph (windup), an unmistakable active moment, a clear end. Use fighting-game thinking: startup, active and recovery frames, and keep startup readable to enemies (a bright cue for 0.15 to 0.4 s).
- Acknowledge presses instantly with a local sound and a UI flash on the ability icon (`FeedbackController` event hub: `Feedback:Fire("Ability", ...)`), then let the server confirm the effect.
- Code team colors outside the effect color itself: outlines via `Highlight` for allies and enemies, and shape differences, so effects remain readable for color-blind players.
- Show cooldown readiness with sound plus icon change; the player should know a cooldown returned without looking at the HUD.
- Pool all ability effects with `EffectPool` and set `maxActive` per ability so overlapping casts recycle the oldest effect rather than spawning new ones.
- Use `CameraFeedback:AddTrauma` for explosions and `KickFov` for dashes, with `maxAngleDeg` at or below 3 and an off switch through `FeedbackController:Scale("shake")`.
- Reserve the `critical` channel in `FeedbackController` for telegraphs and enemy-ability warnings so Reduced Motion and low quality tiers never remove them.
- Keep ultimates loud in audio and quiet in screen coverage; fullscreen overlays obscure the fight for everyone.
- Give each hero a distinct audio signature for its abilities (pitch range and timbre), so enemies can identify a threat by ear before they see it.
- Show enemy ability state through short, consistent silhouettes and sounds; keep the same cue for the same ability in every skin and every map.

## Do not apply here

- Heavy global hit-stop on ability impact. In a team fight it freezes the attacker's view while others are still moving; use per-target flashes instead.
- One loud shake for every ability. It stops carrying information and moves aim all the time.
- Dense particle clouds for ability "juice". Readability of telegraphs beats volume; cut particles before cutting outlines.
- Purely cosmetic cooldowns. A cooldown that exists only in the client UI invites exploits; keep it server-authoritative.
- Slow, drifty movement as a style choice unless the hero kit depends on it.

## Mobile notes

- Ability buttons need generous spacing and 56 to 72 px targets; a ring of four plus fire is the practical limit near the right thumb.
- Offer ability-cast on release or aim-and-release for abilities that need aiming, with a generous cancel zone.
- Reduce particle caps on touch devices; team fights hit mobile frame time hardest, so test `performance_audit` at the phone viewport.
- Keep the ultimate button visible and hard to press by accident next to the fire button.

## Fairness and ethics

- Cooldowns, resource costs, damage and hit validation stay on the server. The client requests an ability; prediction of its look and sound is cosmetic and must be canceled if the server refuses.
- Any aim assist must respect line of sight, apply the same way to all players on that input type, and be disclosed.
- Do not hide enemy telegraphs behind cosmetic effects or skins that make them harder to see; skins must not reduce readability.
