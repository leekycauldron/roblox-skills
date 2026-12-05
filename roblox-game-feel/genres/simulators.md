# Simulators — game feel guide

The player runs a collect, sell, upgrade and rebirth loop: click or walk to gather a resource, fill a backpack, sell it, buy a better tool or pet, unlock a new area, and repeat with bigger numbers. The genre sells steady, visible progress and the pleasure of numbers going up. Good feels like every collect pings, every sale pays out with a satisfying count-up, upgrades visibly change what the player can do, and the next goal is always in sight and a short time away. Most players are on phones, so the loop has to work with one thumb and a modest frame rate.

## What carries the feel

- Pacing (weight 17) dominates because the loop's rhythm, reward gaps and time to the next upgrade are the game.
- Mobile (14) is second because most players are on touch; small or crowded buttons stop the loop before it starts.
- Visual clarity (12) and audio (10) are how rewards register: a number changing silently does not feel like a reward.
- Performance (8) matters more than usual because low-end phones are the main device and pet crowds, particles and big worlds are the usual cause of frame drops.
- Input (8) is about clicks and taps responding on the same frame, since the collect action repeats hundreds of times a session.

## Audit plan

1. `inspect_gameplay` on Edit: confirm leaderstats and the currency names. Note which values represent rewards (coins, gems, XP).
2. `gameplay_telemetry` in Client playtest with `rewardValues = { "Coins", "Gems" }` (use the game's real value names), `duration = 120`. Start recording right after spawn and play the loop naturally: collect, fill the pack, sell, buy one upgrade, hatch one egg if present. This gives `time_to_first_reward_s`, `longest_idle_gap_s`, `reward_gap_s_p50` and `rewards_without_feedback_pct`.
3. `input_latency_audit` in Client playtest, `duration = 12`: click or tap the collect target, the sell button and one upgrade button, with at least 0.6 s between presses. Set `ignoreKeys` as default.
4. `audio_audit` `duration = 20` during repeated collects and sells to check `repeat_identical_pct` and `stacked_sounds`.
5. `mobile_audit` at three viewports (small phone, large phone, tablet), once on Edit for StarterGui and once in a live playtest. Look at `small_buttons`, `tiny_buttons`, `buttons_in_thumbstick_conflict_zone` and `buttons_under_topbar`.
6. `vfx_audit` on Edit for static emitter budgets, then in Client playtest during a big sale or egg hatch. Check `emitters_enabled_peak` and `fx_instances_created_per_s`.
7. `performance_audit` with many pets or other players present. If a device simulator is available, use it (Studio skill `rbx-device-simulator-lua`).
8. Skip `combat_audit`. Combat weight here is 3 and the loop usually has none. Optionally run `animation_audit` if pets or tools animate on collect.
9. Replay the opening on a phone-sized viewport and time by stopwatch how long it takes to reach the first sell; the tools report rewards, not how long a new player spends confused.

## Reading the numbers

| Metric | Typical good range | Why / what it feels like when off |
|---|---|---|
| `gameplay_telemetry.time_to_first_reward_s` | at most 30 s (profile target) | The first collect or sale should land inside the first half minute. |
| `gameplay_telemetry.longest_idle_gap_s` | at most 20 s (profile target) | Long stretches with no feedback read as the game stalling. |
| `gameplay_telemetry.rewards_without_feedback_pct` | at most 10 (universal target); aim for under 5 | A reward the player does not see or hear did not happen. |
| `gameplay_telemetry.reward_gap_s_p50` | 1 to 4 s in the core loop (convention) | Too sparse feels slow, too dense numbs the reward. |
| `mobile_audit.small_buttons` | 0 (profile target) | Most simulator players are on phones. |
| `mobile_audit.min_button_px` | at least 44 (the tool's default `minTouchPx`) | Under it, taps miss. |
| `performance_audit.frame_ms_p95` | at most 40 ms (profile target) | Low-end phones are the main device; 25 FPS p95 is the floor. |
| `audio_audit.repeat_identical_pct` | at most 40 (universal target) | The same collect ping at the same pitch fatigues in minutes. |
| `vfx_audit.fx_instances_created_per_s` | near zero once pooled (convention) | Per-collect instance creation causes hitches in busy zones. |

## Design levers

- Make the collect action immediate: play the sound and a small pop on the press itself, then update the number. `Feedback:Fire("Collect", ...)` in `FeedbackController` keeps gameplay and presentation separate.
- Raise the pitch slightly through a collect chain (`AudioVariation` with `pitch` varied and a manual step per consecutive collect) so streaks feel like progress; reset after 1 to 2 s idle.
- Make sales a short count-up (0.4 to 1.0 s) with the currency icon pulsing, and let it be skipped or sped up on repeated sales.
- Fly collected items into the backpack or counter with a quick tween (0.2 to 0.4 s) so the player sees where the reward went; pool the visuals with `EffectPool` and cap `maxActive`.
- Show the next goal and the distance to it: a progress bar toward the next upgrade or area keeps the loop short and the reward gap predictable.
- Make pet and tool upgrades visible: size, aura or sound should change on level-up, not just the stats.
- Make full-backpack state loud and clear (icon shake, sound, the sell pad highlighting) so players do not lose time unsure why collecting stopped.
- Cull pet effects by distance and group other players' effects at lower detail so crowds stay within the 40 ms p95 frame budget.
- Time the first upgrade to arrive within the first minute so the opening teaches the loop by doing; check this with `time_to_first_reward_s` and the first purchase moment together.
- Show the cost of the next upgrade and the missing amount directly on the button, so players know exactly how many more collects are needed.

## Do not apply here

- Combat feel tools (hit-stop, camera impulses, hit markers). They have no place in the loop and add noise.
- Precision movement targets such as instant stops or tiny coyote windows. Walking and clicking only need to be smooth.
- Long cinematic reward sequences that block play on every sale. Short, skippable presentations only, except for rare milestones.
- Heavy camera shake. It adds nothing and strains mobile players.
- Perfectly even reward timing. Some variation in drops, within honest odds, feels better than a flat metronome.

## Mobile notes

- Every action button at least 44 px, preferably 56 to 64 px for the main collect, sell and upgrade buttons; spacing of at least 8 px.
- Keep the shop, rebirth and teleport menus out of the dynamic thumbstick zone and below the top bar.
- Make auto-collect or auto-sell available as a convenience that does not require the screen to stay in a menu.
- Test `performance_audit.frame_ms_p95` on the phone viewport; cut pet counts shown, particle rates and shadows before cutting reward feedback.

## Fairness and ethics

- Show real odds for eggs, crates and any random drop, and ensure the presentation (rolling animations, near-miss displays) matches the actual odds; no fake near misses.
- Do not create artificial frustration (nerfing free progress, hiding timers) or countdown pressure to push purchases, especially toward children.
- Rewards and currency stay server-side; the client only shows them. Pace the loop for enjoyment: offer natural stopping points and avoid streaks designed to prevent logging off.
- Make paid boosts clear about what they do and ensure that free progress remains meaningful.
