# Incremental Games — game feel guide

Tycoons, clickers and idle upgrade loops. The player buys things that produce currency, uses that currency to buy better things, and watches numbers climb, with the occasional prestige or reset to go again faster. The genre sells compounding growth and the small thrill of the next purchase. Good feels like every purchase lands with a clear, quick payoff, every number change is visible and readable, the next target is always close, and the game is satisfying to watch as well as to press.

Combat weight is 0 for this genre. Skip `combat_audit`; do not report combat findings.

## What carries the feel

- Pacing (weight 22) is the largest weight in the whole profile table because the loop's rhythm, from first reward to the next unlock, is the entire experience.
- Mobile (15) follows: upgrade buttons are pressed constantly and most players are on phones.
- Visual clarity (14) is how growth is perceived: big numbers need readable formatting, and production needs to be visible in the world or on screen.
- Audio (11) provides the micro-reward on every click and purchase, and is the cheapest feedback to get right.
- Performance (9) matters since idle games are often left running for long sessions on modest phones.

## Audit plan

1. `inspect_gameplay` on Edit: identify currencies and generators. Note which values are the main rewards.
2. `gameplay_telemetry` in Client playtest, with `rewardValues` set to the real currency names, `duration = 120`. Start immediately after spawn and play the opening: make the first purchase, the second, and an automation upgrade. Read `time_to_first_reward_s`, `longest_idle_gap_s`, `reward_gap_s_p50`, `rewards_per_min` and `rewards_without_feedback_pct`.
3. Run `gameplay_telemetry` a second time idle for 60 s with auto-production on, to see how the passive income looks and whether there is anything to see or hear.
4. `input_latency_audit` in Client playtest, `duration = 12`: tap the main click target and several upgrade buttons, at least 0.6 s apart. Check `unanswered_inputs_pct` too, since a click with no response is the main failure mode.
5. `mobile_audit` at a small phone, a large phone and a tablet: `small_buttons`, `tiny_buttons`, `overlapping_button_pairs` and `small_text_count` (large numbers and costs must be readable).
6. `audio_audit` `duration = 20` during rapid clicking and buying for `repeat_identical_pct` and `stacked_sounds`.
7. `performance_audit` after 10 minutes of play (many spawned items, droppers, floating numbers). Use `vfx_audit` in Client playtest to see `fx_instances_created_per_s`.
8. Skip `movement_audit`, `camera_audit` and `combat_audit` unless the game has a character-driven section (a walkable tycoon base is fine to check with `movement_audit` in `observe` mode).
9. Capture a 30 s video at the 10 minute mark and check that numbers, buttons and popups are still readable and the screen is not buried in effects.

## Reading the numbers

| Metric | Typical good range | Why / what it feels like when off |
|---|---|---|
| `gameplay_telemetry.time_to_first_reward_s` | at most 15 s (profile target) | The loop is the reward; it should start almost immediately. |
| `gameplay_telemetry.rewards_without_feedback_pct` | at most 5 (profile target) | Number changes with no presentation make the loop feel inert. |
| `gameplay_telemetry.longest_idle_gap_s` | at most 15 s (profile target) | Waiting with nothing to decide or watch is dead time. |
| `gameplay_telemetry.reward_gap_s_p50` | 1 to 5 s early, lengthening with progress (convention) | Early gaps set the hook; later gaps should still have something to watch. |
| `gameplay_telemetry.rewards_per_min` | rising across the opening minutes (convention) | A flat or falling rate in the first minutes reads as no progress. |
| `mobile_audit.small_buttons` | 0 (profile target) | Upgrade buttons are the main interaction and are pressed constantly. |
| `input_latency_audit.unanswered_inputs_pct` | at most 5 (universal target) | A click with no response reads as a dropped input. |
| `audio_audit.repeat_identical_pct` | at most 40 (universal target) | Constant clicking with the same sample is quickly grating. |
| `performance_audit.frame_ms_p95` | at most 33 ms (universal target) | Long idle sessions on phones need stable, cool performance. |

## Design levers

- Respond to every click on the frame it happens: a pitch-varied sound via `AudioVariation` and a small scale pulse on the target; the number may update a beat later, but the acknowledgement may not.
- Use short purchase feedback: the button flashes, the cost number ticks down, a chime plays. Keep it under 0.3 to 0.5 s so repeated buying stays fast.
- Tween number changes (a quick count-up of 0.2 to 0.5 s) instead of snapping, and format large values (K, M, B) consistently with a fixed width so the display does not jitter.
- Show production in the world: droppers, conveyors or floating "+N" popups at the source, pooled with `EffectPool`; cap `maxActive` so idle sessions do not grow unbounded.
- Always show the next purchase and a progress indicator toward its cost; a close goal keeps the reward gap short.
- Reserve bigger presentation for rare milestones (first automation, rebirth, new tier) and let it be skipped; make routine purchases light.
- Offer offline progress with a clear, honest summary when the player returns, computed on the server.
- Route all effect strength through `FeedbackController` so players can reduce flashes and motion, and keep purchase confirmations on the `critical` channel.
- Keep all production math deterministic and fast on the server; the displayed number may be smoothed on the client but must settle to the server's value.
- Rate-limit popup text (for example one batched "+N" per half second) so high production rates do not flood the screen with numbers.

## Do not apply here

- Combat tooling: hit-stop, camera impulse, damage numbers styled as hits.
- Long reward animations. A multi-second reveal for every purchase turns a quick loop into a wait.
- Camera shake and FOV effects for upgrades; there is usually no meaningful camera, and effects fatigue.
- Movement-feel targets (time to max speed, stop distance) unless the game has a walkable section where they matter.
- Frequent full-screen flashes or constantly rising pitches that cause audio or visual fatigue in a long session.

## Mobile notes

- Make the main click target large (at least 80 px or most of the screen) and allow multi-touch taps to register.
- Upgrade buttons should be at least 44 px with 8 px of spacing, and scroll lists must not be easily mis-tapped while scrolling.
- Keep costs and numbers at readable text sizes (`mobile_audit.small_text_count` at 0 for primary numbers).
- Minimize always-on particle and light effects to keep battery and heat reasonable on long idle sessions.

## Fairness and ethics

- Currency, production and purchases are server-authoritative; the client displays results and never sets values.
- Do not show deceptive reward presentation: a dramatic reveal must reflect the actual outcome, and any random roll shows its real odds.
- Do not use artificial frustration, timers or fake scarcity to push purchases, especially aimed at children; paid boosts should save time without hiding what free progress looks like.
- Pace for enjoyment, not compulsion: offer natural stopping points and avoid daily-streak mechanics that punish a missed day.
