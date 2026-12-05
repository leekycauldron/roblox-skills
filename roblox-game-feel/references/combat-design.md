# Combat design

For melee, projectile, hitscan and ability combat. Measure with `scripts/combat_audit.luau` and `input_latency_audit.luau`; check code with `source_scan`.

## The attack lifecycle

Audit every attack as nine steps. A weak attack is nearly always missing or mistiming one of them.

| # | Step | What the player needs | How to check |
|---|---|---|---|
| 1 | Input | acknowledged this frame | `input_latency_audit` |
| 2 | Anticipation | wind-up that telegraphs to the target | video; animation startup frames |
| 3 | Initiation | attack sound and effect start | `combat_audit` timeline |
| 4 | Active frames | hitbox live, matching what is drawn | read hit detection code; video frame-step |
| 5 | Hit detection | server-validated | read the server handler |
| 6 | Damage confirmation | reaches the attacker's client | `combat_audit.attack_startup_ms` |
| 7 | Impact feedback | within a frame or two of confirmation | `combat_audit.damage_to_feedback_ms_p50` |
| 8 | Recovery | readable commitment, proportional to power | `attack_recovery_ms`, video |
| 9 | Ready | clear moment the next action is possible; buffered input fires | `attack_cadence_per_s`, input buffer |

**Startup, active, recovery** is the frame-data vocabulary from fighting games and it applies to every attack. Light attacks: short startup (roughly 100 to 250 ms), short recovery. Heavy attacks: long, readable startup and long recovery; that is their cost. If everything has the same timing, nothing has weight.

## Mechanics versus cosmetics

Keep a hard line between the two. It decides what may run on the client.

- **Mechanics (server):** damage values, cooldowns, hitbox timing and shape, range, knockback force, stun duration, cancel windows, time to kill.
- **Cosmetics (client):** hit markers, numbers, flashes, particles, sounds, camera, hit-stop on animation, recoil visuals.

A cosmetic can be predicted, exaggerated and scaled per player. A mechanic cannot. `source_scan` flags the two classic breaches: CLIENT_APPLIES_DAMAGE and SERVER_TRUSTS_CLIENT_DAMAGE.

## Hit detection that matches the animation

- Open the hit window from an animation marker (`AnimationTrack:GetMarkerReachedSignal("HitStart")` / `"HitEnd"`), query each frame during it with `GetPartsInPart`, `Blockcast` or `Spherecast`, and record each target hit so it takes damage once per swing.
- Markers fire on the client that plays the track. Use them for timing local effects and for telling the server "my swing reached its hit frame". The server must still check cooldown, range and plausibility from its own state; a marker is not proof.
- `Touched` is unreliable for attacks: it depends on physics timing and fires per part pair (TOUCHED_DAMAGE_NO_DEBOUNCE).
- Favour the attacker slightly on hitbox size, and the defender on telegraph length. Both feel fair.

## Feedback kit

All of this is in `modules/HitFeedback.luau`, each part switchable and scaled through `FeedbackController`.

- **Hit marker:** small, centre screen, 100 to 150 ms, with a distinct colour and sound for critical and for elimination. The single highest-value addition in a shooter.
- **Impact sound:** layered transient plus body, with pitch variation. Critical and kill get their own cue.
- **Hit-stop:** freeze the attacker's and target's animation for 30 to 120 ms on impact (scale with attack weight). Animation only, never the simulation or other players. Melee and brawlers benefit hugely; in shooters keep it to zero or near zero because it interferes with tracking.
- **Target reaction:** flash (one or two frames of white), flinch animation, knockback. The target reacting is what makes a hit read as landing.
- **Camera:** a short impulse away from the impact, plus a little trauma. Under about 2 degrees of rotation for anything aimed.
- **Damage numbers:** useful where builds and crits matter; clutter in fast shooters. Pool them and cap the count.
- **Directional damage indicator:** when the local player is hit, show where from. Required in any game with ranged threats.
- **Elimination confirmation:** distinct sound, marker change and kill feed entry. This is the reward beat; let it be the biggest.

## Prediction without giving up authority

On the attacker's client, immediately: play the animation, swing sound, muzzle flash, and (if the local hit test passes) a light predicted marker via `HitFeedback:Predict`. Send intent to the server. On the server's confirmation: full impact feedback via `HitFeedback:Confirm`. If the server refuses, simply nothing more happens; because the prediction was light, the mismatch is barely visible. Never predict health changes or kills.

## Readability and counterplay

- Every dangerous ability needs a telegraph proportional to its damage: wind-up animation, ground indicator, sound cue. Aim for at least 300 to 500 ms on anything that can remove a third of a health bar.
- Enemy and friendly effects must differ at a glance (colour and shape, not colour alone). See `vfx-design.md`.
- Time to kill sets the whole pace. Record the intended value in the game profile and measure `combat_audit.time_to_kill_s` against it.
- Animation cancelling and combos: define explicit cancel windows as data and pair them with `InputBuffer` so a follow-up pressed slightly early still comes out.

## Common findings and fixes

| Finding | Fix |
|---|---|
| HIT_NO_FEEDBACK | fire `HitFeedback:Confirm` from the server's hit event |
| HIT_FEEDBACK_LATE | preload sounds and effects; no yields between hit event and feedback |
| ATTACK_NO_ANIMATION | play the track locally on input, not after a server reply |
| ATTACK_ANIM_LOW_PRIORITY | set `Enum.AnimationPriority.Action` |
| FEEDBACK_WAITS_FOR_SERVER | predict cosmetics locally |
| SERVER_TRUSTS_CLIENT_DAMAGE | send intent; compute damage server-side |
