# Reward feedback and pacing

Measure with `scripts/gameplay_telemetry.luau`; static pacing facts come from `inspect_gameplay.luau`.

## Presenting a reward

A reward the player does not notice might as well not have happened. Each reward needs to be seen, heard and understood, at a size that matches what it is worth.

| Tier | Examples | Presentation | Duration |
|---|---|---|---|
| Tick | coin pickup, XP sliver | short sound with rising pitch on streaks, counter pulse, small fly-to-counter | under 0.3 s, never blocks |
| Step | item drop, upgrade bought, quest step | distinct sound, icon pop, a line of text saying what changed | 0.5 to 1 s, does not block control |
| Milestone | level up, new area, rare item, personal record, win | unique sting, screen-level effect, clear statement of what is now possible | 1.5 to 3 s; skippable if it takes control |

Rules of thumb:

- **Hierarchy:** if ticks are as loud as milestones, milestones mean nothing. Spend the budget on the top tier.
- **Say what changed.** "Level 12" is weaker than "Level 12: Double Jump unlocked".
- **Counters should move:** count up over 0.3 to 0.6 s with a pulse, not snap. Fly collected items to the counter so the eye learns where the number lives.
- **Frequent rewards must be fast.** Anything seen more than once a minute cannot take control or exceed about a second. An animation that was delightful the first time is a toll the hundredth time: add skip, or shorten automatically after the first few.
- **Sound carries it.** A satisfying collect sound with slight pitch variation does more than any particle.
- **Purchases and upgrades:** confirm instantly on press (locally), show the before and after, and make the next play moment visibly different.
- **Pair a world impact with a personal reward beat.** When a shared event pays one player (a crusher slam, a boss kill, a chest opening), everyone nearby gets the world effect (burst, dust, crash, distance-scaled shake) and the player who is paid also gets their own beat on the same frame: a pop in their reward colour, the number, the collect sound, items flying to their counter. The world effect alone says "something happened"; the personal beat says "that was yours, and this is what it was worth". Drive it from the same event (it names the player) so the two cannot drift apart; timing in `network-responsiveness.md`.

`gameplay_telemetry` reports `rewards_without_feedback_pct`: rewards with no sound, effect or new UI near the value change. It cannot see tweens of existing UI, so check visually before reporting.

## Pacing measurements

| Metric | Question | Notes |
|---|---|---|
| `time_to_first_input_s` | how long before the player can do anything | loading and intro screens count against it |
| `time_to_first_reward_s` | how long until the game gives something back | start the recorder at spawn |
| `rewards_per_min`, `reward_gap_s_max` | rhythm of feedback | long gaps early are where new players leave |
| `longest_idle_gap_s` | longest stretch with no input and no reward | waiting with nothing to decide |
| `control_locked_pct`, `interruptions` | how much play is taken away | cutscenes, stuns, forced animations, popups |
| `respawn_delay_s` | downtime after defeat | compare with `Players.RespawnTime` |
| `inputs_per_min` | activity level | context for the rest, not a goal |

One session is an anecdote. Record several (a new player's first five minutes matters most) and compare.

Things to look for beyond the numbers: time between meaningful decisions, repeated unskippable animations, popups that interrupt action, and the first-session path (is the first minute playing or reading?).

## Genre notes

- **Incremental and simulator games:** the loop is the reward. Check that upgrades change what the player sees and does (new tools, bigger effects, new areas, automation appearing in the world), not only the size of a number. A session where only numbers grow goes flat quickly. Keep the tick reward under a few hundred milliseconds; these games live on rhythm.
- **Competitive games:** progression should reward mastery and expression (cosmetics, ranks, stats, replays of good plays) without selling or granting power that decides fights. Keep reward presentation out of live combat; show it between rounds.
- **Survival and adventure:** rewards are spaced further apart; make gathering itself feel good (impact, sound, a visible change in the resource) so the gaps are not empty.

## Ethics: what this skill will not help tune

Many Roblox players are children. The line is between making something enjoyable and exploiting the player.

Do:
- make real progress visible and satisfying;
- be transparent about odds, prices and what a purchase gives;
- let players stop without penalty, and resume without loss;
- pace for a good session, including a natural place to finish.

Do not:
- present a loss as a win, or a near miss as almost winning, to encourage another paid attempt;
- manufacture frustration, waits or scarcity in order to sell relief from them;
- use countdown pressure, fake limited stock or repeated purchase popups, especially mid-play or straight after a loss;
- hide real-money cost behind layers of currencies, or disguise advertising as gameplay;
- tune reward schedules for compulsion (streak punishment, appointment mechanics with harsh penalties for missing a day).

If asked to make monetisation "feel better" in ways on the second list, say why not and offer the first list. Follow Roblox's policies on paid random items and advertising to minors; they are the floor, not the target.
