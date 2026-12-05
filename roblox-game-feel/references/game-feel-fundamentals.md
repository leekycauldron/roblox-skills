# Game feel fundamentals

Read this when the complaint is vague ("it feels off", "laggy", "floaty", "cheap") and you need to turn it into something measurable. Sources and what was taken from each are listed in `research-notes.md`.

## The loop you are tuning

The player presses something, the game changes state, the screen and speakers show it, the player perceives it and corrects. Feel lives in that loop. Three properties decide most of it:

1. **Response time.** How long until the first perceivable change. Under roughly 100 ms a response reads as caused by the press; a full correction cycle (see, decide, press) takes about a quarter of a second, so anything that delays the first response eats directly into the player's ability to steer. Variable delay is worse than constant delay: players adapt to a fixed lag, not to jitter.
2. **Response shape.** What happens over the following fraction of a second: how velocity ramps, how an animation moves through anticipation, action and recovery, how a sound's attack and tail are shaped. Shape is where "weighty", "snappy" and "floaty" come from.
3. **Response clarity.** Whether the player can tell what happened and why: hit or miss, mine or theirs, dangerous or cosmetic.

## Translating complaints

| They say | Usually means | Measure with |
|---|---|---|
| laggy, unresponsive, delayed | first feedback is late, or waits for the server, or frame time spikes | `input_latency_audit`, `performance_audit`, `source_scan` (INPUT_HANDLER_YIELDS) |
| floaty | long time to top speed or to stop, long hang at jump apex, slow fall | `movement_audit` (time_to_max_speed_s, stop_distance_studs, jump_fall_ratio) |
| stiff, robotic | zero acceleration with no animation or camera response to soften it; no anticipation or follow-through | `movement_audit`, `animation_audit`, video |
| slippery | long stop distance, low friction, direction changes that preserve too much momentum | `movement_audit` (stop_distance_studs, reversal_time_s) |
| weak, no impact | hits lack confirmation: no hit-stop, quiet or late sound, no reaction on the target | `combat_audit` (damage_to_feedback_ms, attacks_without_feedback_pct) |
| chaotic, can't see | too many particles, shake too strong, no visual hierarchy | `vfx_audit`, `camera_audit`, screenshots |
| cheap, unpolished | missing feedback layers, repeated identical sounds, popping animations | `audio_audit`, `animation_audit`, `gameplay_telemetry` |
| unfair | hits that do not match what was seen: latency, hitbox or timing mismatch | `combat_audit`, `network_audit`, `references/network-responsiveness.md` |
| boring, slow | long gaps with nothing to do or see | `gameplay_telemetry` (longest_idle_gap_s, control_locked_pct) |

## Layers of feedback

A single game event can be expressed on several channels at once. Strong feel comes from a few channels agreeing in timing and weight, not from maximising each.

- **Animation:** anticipation before, action, follow-through after.
- **Motion of the thing itself:** knockback, recoil, squash, a brief pause (hit-stop).
- **Camera:** impulse, shake, FOV change. Powerful and easy to overdo.
- **Effects:** particles, flashes, trails, decals.
- **Sound:** the cheapest and most often neglected channel; a good transient does more than any particle.
- **UI:** hit markers, numbers, bars, icons.
- **Haptics:** where the device supports it.

Scale the number and strength of layers to the importance of the event. If a footstep and a boss kill both shake the camera, neither means anything. Decide the hierarchy first: which three events in this game should feel biggest?

## Principles that survive across genres

- **Acknowledge every input**, including refused ones (on cooldown, out of ammo). Silence reads as a dropped input.
- **Front-load the response.** Start something on the same frame as the press; let the gameplay effect follow the animation if it must.
- **Forgive near misses in the player's favour:** input buffering, coyote time, generous pickup radius, ledge tolerance. Players experience these as the game "getting" them, not as assistance.
- **Consistency beats magnitude.** The same input must produce the same result. A jump that varies by 10 percent cannot be learned.
- **Exaggerate, then bound.** Feedback usually needs to be stronger than realism suggests, and needs a hard ceiling so stacked events do not blow up.
- **Frame-rate independence.** Anything that moves or smooths per frame must use delta time, or it will feel different on every device.
- **Do not solve a response problem with decoration.** If input is late, particles will not fix it.

## What cannot be measured here

Fun, flow, and whether the feel matches the fantasy. The tools find defects and quantify response; a person playing decides whether it is right. Always pair a measured improvement with a human playtest, and say so in reports.
