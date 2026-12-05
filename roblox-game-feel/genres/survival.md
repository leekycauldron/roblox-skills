# Survival — game feel guide

The player gathers resources, crafts and builds, manages hunger or health, and fights creatures or other players to stay alive. Moment to moment this is a mix of chopping, mining, carrying, placing, exploring and the occasional fight. The genre sells tangible interaction with a world: a tool swing that bites into a tree, a resource that drops where it should, a structure that stays where it was placed, and threats that are legible. Good feels like the world pushes back honestly and every action has visible, audible weight.

## What carries the feel

- Combat feedback (weight 11) covers both fights and gathering, because a swing at a tree and a swing at a creature both need a confirmed hit.
- Movement (10) and audio (10) set the mood: footsteps, ambience, and creature sounds are the main way players sense danger and surfaces.
- Input (9), camera (8), visual (8) and network (8) are spread evenly because the genre mixes building, travel and fights.
- Physics (7) is higher than in most genres: carried and placed objects, dropped items and structures must behave predictably.
- Pacing (6) matters in a quieter way: the first gather, the first craft and the first shelter set the learning curve.

## Audit plan

1. `inspect_gameplay` on Edit: note camera type, respawn delay, streaming settings and any resource or inventory values.
2. `gameplay_telemetry` in Client playtest, `duration = 120`, with `rewardValues` set to resource or inventory value names if they exist under the Player. Play from spawn: gather the first resource, craft the first tool, and read `time_to_first_reward_s` and `longest_idle_gap_s`.
3. `combat_audit` with `attackInputs` set to the tool and weapon keys (often `MouseButton1`); hit a tree, a rock, a creature, and let a creature hit you. This covers `damage_to_feedback_ms_p50` for both resources and enemies. If resource nodes do not use Humanoids the tool may not see them, so check hit feedback by eye and note it.
4. `input_latency_audit` in Client playtest, `duration = 14`: swing, place a structure, open the inventory, use an item; presses at least 0.6 s apart.
5. `movement_audit` in `observe` mode, `duration = 12`: walk, sprint, jump, crouch and move while carrying a heavy load. `drive` mode works as a baseline for Humanoid movement.
6. `physics_audit` on the Server, `duration = 15`, while dropping items, placing and destroying structures, and carrying objects; check `fling_events`, `jitter_parts` and `ownership_flapping_parts`.
7. `audio_audit` `duration = 20` while walking on different surfaces and gathering, and `camera_audit` `duration = 12` through combat, falls and tight building interiors.
8. `network_audit` `mode = "traffic"` while building and fighting, then `performance_audit` in the densest area (base with many parts, many players). Finish with `mobile_audit`.
9. Play for five minutes on a phone-sized viewport and note whether the player can always tell what the interact button will do before pressing it.

## Reading the numbers

| Metric | Typical good range | Why / what it feels like when off |
|---|---|---|
| `combat_audit.damage_to_feedback_ms_p50` | at most 70 ms (profile target) | Hits on creatures and resources both need confirmation. |
| `combat_audit.attacks_without_feedback_pct` | at most 5 (convention) | A gathering swing that gives no response feels broken. |
| `gameplay_telemetry.time_to_first_reward_s` | at most 60 s (profile target) | The first gathered resource should come within the first minute. |
| `physics_audit.fling_events` | 0 (profile target) | Building and carrying depend on predictable physics. |
| `physics_audit.jitter_parts` | 0 (convention) | Placed or dropped parts that never settle break trust in the world. |
| `physics_audit.ownership_flapping_parts` | 0 (convention) | Ownership changes cause objects to snap between clients. |
| `movement_audit.time_to_max_speed_s` | 0.2 to 0.5 (convention) | Some weight is welcome; sluggishness hurts fights and exploration. |
| `camera_audit.occluded_pct` | low, under 10 (convention) | Third-person cameras in trees and interiors often lose the character. |
| `audio_audit.repeat_identical_pct` | at most 40 (universal target) | Repeated footsteps and chops at the same pitch are very noticeable. |
| `performance_audit.frame_ms_p95` | at most 33 ms (universal target) | Large bases and open worlds are the usual cause of frame drops. |

## Design levers

- Make gather hits a miniature combat hit: a hit sound by material (wood, stone, flesh) using `AudioVariation` per material, a particle burst from `EffectPool` at the impact point, and a small recoil on the tool animation.
- Show progress on a resource: node shake, chips, and a shrinking or cracking state per hit so the player sees a bar-free sense of "almost there".
- Give drops a clear arrival: items pop out and are magnetized to the player after a short delay (0.3 to 0.6 s) with a pickup sound and an inventory icon pulse.
- Confirm creature hits with `HitFeedback:Confirm` (marker, flash, light hit-stop of 0.03 to 0.06 s on the attacker's animation) and keep hits on resources lighter.
- Use footstep audio per surface (`Humanoid.FloorMaterial` mapped to sound sets) with pitch variation; this is the cheapest way to make a world feel physical.
- Give building placement a ghost preview, snap sound and a small settle effect; keep placement validation on the server.
- Damage taken needs a strong, distinct cue (screen edge pulse, sound, short camera impulse via `CameraFeedback:Impulse`) because players are often busy elsewhere; use the `critical` channel in `FeedbackController` for low health and hunger warnings.
- Make physics objects trustworthy: set network ownership deliberately, anchor placed structures, and cap dropped item counts so parts do not pile up.
- Telegraph creature attacks with a short windup (0.3 to 0.6 s) and a distinct sound so a hit taken feels avoidable; surprise damage with no cue feels cheap.
- Make day, night and weather changes gradual and audible (lighting tween over 10 to 30 s plus an ambience crossfade) so mood shifts without pop-in.

## Do not apply here

- Fighting-game frame data and heavy hit-stop. Fights are slower and mixed with other activities; light feedback is enough.
- Shooter-style tight camera shake limits for every case, when the camera is third-person and exploring; but keep shake low during aimed ranged combat.
- Precision platformer targets such as `jump_height_cv_pct` and coyote tuning.
- Instant stop and zero inertia movement; carried weight and terrain slowdown are part of the feel.
- Idle-game style long reward presentation for ordinary pickups.

## Mobile notes

- Gather, attack, place and interact must not be separate tiny buttons; use a single context-sensitive action button of at least 56 px near the right thumb.
- Placement needs a touch-friendly preview: drag to position with a confirm button, not precise tapping.
- Inventory UI grids need at least 44 px cells with room for a finger to select without opening neighbors.
- Large worlds strain phones: test `performance_audit.frame_ms_p95` at the phone viewport and use streaming (`network_audit.streaming_enabled`) and distance culling.

## Fairness and ethics

- Damage, health, hunger, inventory, crafting and resource yields stay on the server. The client plays a swing immediately; the server decides what it hit and what dropped.
- PvP loot and base raiding needs fair protections such as respawn invulnerability and spawn-camping limits; make them clear to players.
- Do not use hunger or decay timers designed mainly to push purchases, particularly toward children; make the pressure part of the survival design, not the store.
