# Battlegrounds — game feel guide

The player is in a melee brawl: M1 combo strings, blocks and parries, ability keys, dashes, and the other player's own timing. Each exchange is a small read-and-react game, ending in knockback and often a ragdoll. The genre sells weight and commitment: an attack has a visible start, a hit lands with a distinct thud, and a good read is rewarded by a clear opening. Good feels like fighting-game timing in a Roblox character: you can see the startup, you feel the connect, and you know whether you are safe or punishable after.

## What carries the feel

- Combat feedback (weight 17) leads because every M1 has to answer with a visible, audible connect, or the combo has no rhythm.
- Input responsiveness (13) and animation (10) are tightly linked: the attack animation is how the player and the opponent read the move, so it has to start on the press.
- Network (9) decides whether a swing that looked like it hit actually hit; players blame the game before they blame their timing.
- Visual clarity (9) matters because telegraphs, block states and i-frames are all information that opponents act on.
- Audio (7) and camera (7) give the impact weight, but both are secondary to the animation read.

## Audit plan

1. `inspect_gameplay` on Edit; confirm rig type, custom animations and authority mode.
2. `animation_audit` on Edit for missing or duplicate animation ids; then in Client playtest `duration = 12` while pressing M1 through a full combo, block, dash and use each ability. Look at `tracks_zero_fade` and `tracks_not_loaded`.
3. `input_latency_audit` in Client playtest with `duration = 14`. Press M1 once at a time, then each ability key, then block. Spacing of at least 0.6 s between test presses is required for attribution; this is a separate pass from the combo test.
4. `combat_audit` with `attackInputs = { "MouseButton1", "Q", "E", "R" }` (match the game's keys) against a dummy that takes damage. Do one pass with single M1 presses spaced by `window = 1.5`, then a second with a full combo string to see `attack_recovery_ms`, `attack_startup_ms` and `attack_cadence_per_s`. Take a hit yourself to fill `damage_taken_without_feedback_pct`.
5. `camera_audit` `duration = 12`: land hits, block, take a hit, get ragdolled, then recover.
6. `physics_audit` on the Server during a knockback and ragdoll sequence with `duration = 10`; check `character_fling_events`, `fling_events`, and `client_owned_pct`.
7. `network_audit` in `echo_measure` mode under simulated latency, then `traffic` while spamming M1 to see per-remote rates.
8. `audio_audit`, `vfx_audit` (runtime, during ability spam) and `performance_audit` in a busy fight. Finish with `mobile_audit`.
9. Capture video of a 1v1 exchange with the Studio MCP and step through it frame by frame to check that the hit effect lands on the contact frame (see `references/animation-design.md`).

## Reading the numbers

| Metric | Typical good range | Why / what it feels like when off |
|---|---|---|
| `input_latency_audit.input_to_anim_ms_p95` | at most 70 ms (profile target) | Melee is read through the animation; a late start feels like a dropped input. |
| `combat_audit.attack_startup_ms` | light attacks at most 350 ms (profile target); heavies may exceed it on purpose | Long startup on light attacks feels sluggish and is easily punished. |
| `combat_audit.attack_recovery_ms` | 150 to 400 ms for light attacks (convention) | Long recovery without a read feels like the player lost control; zero recovery removes risk. |
| `combat_audit.damage_to_feedback_ms_p50` | at most 50 ms (profile target) | Impact effects must land on the hit frame, not after. |
| `combat_audit.attacks_without_feedback_pct` | at most 5 (profile target) | A hit with no confirmation breaks the combo rhythm. |
| `combat_audit.attack_cadence_per_s` | roughly 2 to 4 M1s per second (convention) | Too fast removes commitment; too slow feels sticky. |
| `camera_audit.shake_peak_deg` | at most 5 (profile target) | Melee tolerates stronger shake than aiming games, within reason. |
| `physics_audit.character_fling_events` | 0 (convention) | Ragdoll physics that launches players off the map reads as a bug. |
| `animation_audit.tracks_zero_fade` | low (convention) | Zero-fade starts snap poses; fine for hit frames, bad for locomotion. |

## Design levers

- Think in frame data: startup, active, recovery. At 60 FPS, 3 frames is 50 ms; light-attack startup of 4 to 8 frames (about 70 to 130 ms) reads as snappy, heavy attacks 15 to 30 frames are readable as telegraphs.
- Buffer the next M1 with `InputBuffer.new({ window = 0.15 })` and `Consume` it when the previous swing's recovery ends; combo follow-ups can use 0.2 to 0.3 s. The server still validates.
- Hit-stop is the main weight tool here: 0.04 to 0.1 s via `HitFeedback:Confirm` with `attacker` set, pausing animation speed on both attacker and target; scale it with the `hitstop` setting in `FeedbackController`.
- Add a short target flash (a `Highlight` for 0.08 to 0.12 s) and a camera impulse with `CameraFeedback:Impulse` along the hit direction rather than random shake.
- Knockback is server-authoritative: apply velocity from the server (for example `AssemblyLinearVelocity` on the target's root, or a LinearVelocity with a short lifetime) and let the client only play the ragdoll visuals. Give the knocked player control back by a fixed time so they are never stuck.
- Telegraph unblockable or heavy moves with a distinct color and sound for the last 0.15 to 0.3 s, so opponents can react.
- Vary hit sounds per weapon and per intensity with `AudioVariation` (pitch 0.06, `minInterval` 0.04) and keep block, parry and perfect-block sounds clearly separate.
- Pool slash trails and impact sparks with `EffectPool` so combo spam never allocates during play.
- Make block and parry states unmistakable on both sides: a distinct pose, a shield or flash effect, and a different impact sound than a normal hit.
- Stagger enemy reactions by hit strength (flinch, stagger, knockdown) so a light M1 does not look identical to a finisher.

## Do not apply here

- Shooter-style tiny shake limits. Melee needs punchy impulses (up to the 5 degree profile target) as part of the hit.
- Instant stops without recovery. Attack commitment and punishability are the game; do not shave recovery to zero.
- Hold-to-repeat auto attack. M1 timing and cadence are skill; auto-chaining removes the read.
- Slow, floaty movement. Dashes and sidesteps should be quick and short, with clear start and end.
- Long cutscene-style ability animations that lock out opponents without counterplay.

## Mobile notes

- M1 needs a large, forgiving button on the right thumb; abilities arranged in an arc so none sit under the thumb's motion path.
- A tap-to-attack that also works as hold-to-chain is good; reserve block for a separate, easily reached button.
- Increase input buffer slightly on touch (0.15 to 0.2 s) since touch presses are less precise.
- Reduce ragdoll and trail effects on low-end devices before reducing hit-stop or flashes.

## Fairness and ethics

- Damage, hit detection, i-frames, cooldowns and knockback are server-authoritative. The client plays the swing immediately but the server decides what it hit, using its own positions or bounded rewind.
- Do not let client-reported hit lists or positions grant damage; validate range and facing on the server.
- Make unblockable and stun states visible and consistent so that deaths feel earned.
- Ragdoll or stun chains that remove all control for more than a couple of seconds feel unfair; cap total lockout and grant brief invulnerability on recovery.
