# Player segmentation

Read this before running or interpreting any population simulation, editing archetypes, or writing a sentence about "players" or "payers". Tools: `scripts/player_simulator.py`, `scripts/economy_simulator.py`, `scripts/monetization_analyzer.py --compare-spending`. Files: `templates/default_player_profiles.json`, `schemas/player_profile.json`. Simulator: `scripts/econlib/engine.py` (`PlayerSim`), `scripts/econlib/runner.py`.

Labels: `[documented]`, `[published]`, `[heuristic]`, `[assumption]`, `[observed]` as defined in SKILL.md. Unlabeled sentences describe what the code does. Every archetype number in the default file is `[assumption]`: the file's own `basis` field says so.

## Contents

1. The ten default archetypes
2. Archetype fields and what each does
3. Refitting to Creator Hub numbers
4. Spending rules are assumptions
5. Payer concentration and why averages mislead
6. Reading distributions
7. How many players and days
8. Cohorts and incomplete cohorts

## 1. The ten default archetypes

All values `[assumption]` (generic, not fitted to any game). Session minutes are mean / sd.

| id | weight | session min | sessions/day | daily participation | efficiency | AFK | policy / knowledge | notes |
|---|---|---|---|---|---|---|---|---|
| `new_casual` | 0.34 | 12 / 8 | 1.0 | 0.25 | 0.6 | 0.15 | cheapest / 0.1 | largest group; mostly one short visit |
| `engaged_casual` | 0.20 | 30 / 15 | 1.6 | 0.60 | 0.85 | 0.10 | cheapest / 0.4 | |
| `free_to_play` | 0.12 | 25 / 12 | 1.3 | 0.50 | 0.9 | 0.10 | payback / 0.5 | twin of `occasional_purchaser` without spending |
| `collector` | 0.08 | 35 / 15 | 1.5 | 0.60 | 0.9 | 0.10 | payback / 0.5 | `collection_priority` 1.0 |
| `optimizer` | 0.06 | 60 / 30 | 2.0 | 0.80 | 1.2 | 0.05 | payback / 0.95 | finds dominant strategies first |
| `competitive` | 0.06 | 50 / 25 | 1.8 | 0.70 | 1.3 | 0.00 | payback / 0.8 | does not claim offline income |
| `returning` | 0.05 | 20 / 10 | 1.2 | 0.45 | 0.8 | 0.10 | cheapest / 0.3 | absent days 1-14, then returns |
| `occasional_purchaser` | 0.04 | 25 / 12 | 1.3 | 0.50 | 0.9 | 0.10 | payback / 0.5 | buys the cheapest multiplier pass once, from day index 1 |
| `offline_heavy` | 0.04 | 6 / 3 | 3.0 | 0.80 | 0.7 | 0.60 | payback / 0.6 | short check-ins; stresses offline income |
| `frequent_purchaser` | 0.01 | 40 / 20 | 1.8 | 0.70 | 1.0 | 0.05 | payback / 0.6 | multiplier at minute 10, starter bundle at minute 20, a currency pack when the next purchase is over 20 minutes away (daily, max 10) |

Separate from these, the reference player used by `progression_simulator.py`, `monetization_analyzer.py` and `collection_analyzer.py` has efficiency 1.0, no AFK, continuous play, payback policy with knowledge 1.0, no spending and no offline claims. It is a pace ceiling, not a typical player.

## 2. Archetype fields and what each does

| Field | Default | Effect in the simulator |
|---|---|---|
| `id`, `name` | - | Keys in the output (`archetypes.<id>`). |
| `weight` | 1.0 | Share of the population. Players are allocated deterministically in proportion (largest remainder), so 1,000 players at weight 0.01 is exactly 10. |
| `session_minutes` | 20 | Number, or `{mean, sd}`. Each session length is drawn lognormal with that mean and sd, clamped to 0.5-720 minutes. |
| `sessions_per_day` | 1.0 | On an active day the session count is Poisson with this mean, minimum 1. Sessions are spread evenly across the day; the gap between them feeds offline income. |
| `daily_participation` | 1.0 | Probability of playing on each day after the first. Day 0 is always played. It is constant: there is no churn curve (section 3). |
| `efficiency` | 1.0 | Number or `{mean, sd}`; drawn once per player (lognormal, floor 0.01). Multiplies `active` sources only. |
| `afk_fraction` | 0 | Active sources earn `efficiency x (1 - afk_fraction)`; passive sources are unaffected. |
| `policy` | `payback` | `payback`: minimize wait plus cost divided by income gained. `cheapest`: buy whatever is affordable first. `random`: uniform among options affordable within `patience_minutes`. |
| `knowledge` | 1.0 for payback, else 0 | Per decision: a `payback` player uses `cheapest` with probability `1 - knowledge`; a `cheapest` player uses `payback` with probability `knowledge`. |
| `collection_priority` | 0.2 | Adds `0.5 x priority x P(new item)` to the perceived gain of a gacha roll, so collectors keep rolling for completion after rolls stop paying back. |
| `risk_tolerance` | 0.5 | Scales the expected team gain of a gacha roll by `0.5 + risk_tolerance` (0.5x at 0, 1.5x at 1). |
| `patience_minutes` | 20 | `random` policy only: how far ahead the player will wait for a purchase. |
| `claims_offline` | true | Whether offline income is collected at the start of a session. |
| `returns_after_days` | 0 | The player is absent on days 1..N, then resumes normal participation. |
| `spending` | none | `assumption` string plus `rules` (section 4). |

The schema forbids extra keys, so an archetype file with any other field fails to load.

## 3. Refitting to Creator Hub numbers

Creator Hub Analytics, as of 2026-11-30, re-verify (https://create.roblox.com/docs/production/analytics/analytics-dashboard `[documented]`; detail in `references/roblox-commerce.md`): metrics are named "Day 1 Retention" (also D7, D30), "Average Session Time", ARPPU, ARPDAU and "Conversion Rate (CVR)". Benchmarks are shown as the 50th-90th percentile of similar experiences and need 100+ DAU. Roblox publishes no fixed "good" retention number, so never state one; compare the game with its own benchmark band and its own history.

Procedure (copy the default file, edit, set `basis` to the export and date, pass with `--archetypes-file`):

1. Session length: scale every archetype's `session_minutes.mean` by the same factor so the weighted mean, `sum(weight x mean)`, equals Average Session Time. Keep the sd-to-mean ratios; the dashboard gives no spread `[assumption]`.
2. Sessions per day: if the user can supply sessions (visits) divided by DAU for the same period, scale `sessions_per_day` the same way. Otherwise leave the defaults and list it under unknowns.
3. Retention as participation: day-N retention is the share of a join-day cohort active on day N, which is what `sum(weight x daily_participation)` is on any later simulated day. Because participation is constant, the simulated curve is flat: it can match one retention point, not the whole decay. Choose the point that matches the question: D1 for first-week questions, D7 for 7-14 day questions, D30 for month-long questions. Scale participations to hit it, keeping their order (casuals low, optimizers high), and state which point was used.
4. Rerun and confirm with `overall.play_minutes` and `overall.sessions` in the output.

What cannot be fitted from the dashboard, and stays `[assumption]`: archetype weights (the dashboard has no behavioral segments), `efficiency`, `afk_fraction`, `policy`, `knowledge`, `collection_priority`, session-length spread, and every spending rule. CVR and ARPPU describe all payers together over the dashboard's own window and denominator; they do not say which product was bought or when. Do not back-solve spending rules from them and present the result as fitted.

Consequence of the flat curve: with D1 fitted, the simulation overstates how many players are still active on day 30, so late-game checkpoints include players who in reality left. With D30 fitted, early checkpoints understate activity. Say which way the bias runs.

## 4. Spending rules are assumptions

A rule says "this archetype buys this product under this condition". It encodes a scenario, never a measured propensity. `load_players` rejects any archetype that has rules but no `assumption` string; write it in plain language and start it with "ASSUMPTION:".

| Rule key | Meaning |
|---|---|
| `product` | A product id, or `category:<category>` for the cheapest product of that category. If the catalog has no match, the rule is silently dropped: confirm purchases happened by checking `robux` in the output. |
| `probability` | Drawn once per player when the simulation starts; the rule is on or off for that player for the whole run. |
| `at_minute` | Earliest play minute. |
| `at_day` | Earliest day index (0 = first day). |
| `when_wait_exceeds_minutes` | Fires only when the wait for the player's next chosen purchase exceeds this (or nothing is buyable). |
| `repeat_every_days` | Minimum days between repeat purchases. |
| `max_purchases` | Cap on purchases by this rule. Default 1, or unlimited when `repeat_every_days` is set: always set a cap on repeatables. |

Conditions on one rule are combined with AND. A one-time product already owned disables its rule. Robux spent is the default `price_robux`, with no regional discount.

How to phrase results so they are not read as predictions:

- Write: "Under the stated assumption that a `frequent_purchaser` buys X at minute 10 and a pack whenever the wait exceeds 20 minutes, that player reaches area 5 in a median 3.1 h instead of 7.4 h."
- Do not write: "Payers will spend 800 R$", "4% of players convert", "expected revenue is ...". `payer_share`, `robux.mean` and `robux_total` in the output are restatements of the archetype weights and rules, not findings.
- Always print the `assumption` string next to any number that depends on it (the tool includes it as `spending_assumption` and in the `--compare-spending` summary).
- For free-versus-paid comparisons use `monetization_analyzer.py --compare-spending`: it runs the paying archetypes twice with identical seeds, spending on and off, so the difference is the purchases alone.
- Revenue belongs in `revenue_projector.py forecast`, with conversion and spend inputs the user provides and conservative/base/optimistic scenarios.

## 5. Payer concentration and why averages mislead

- Swrve (Feb 2014) reported that 0.15% of mobile players produced 50% of monthly in-app revenue (denominator: all players) `[published]`. Its 2016 report said 48% of revenue came from the top 10% of payers (denominator: payers) `[published]`. The two figures have different denominators and must not be combined.
- This is mobile vendor data, not Roblox. Assuming Roblox experiences are similarly concentrated is `[heuristic]`; the audience, payment method (Robux balances, gift cards) and price points differ. Use the user's own Creator Hub data when it exists.
- Practical consequences `[heuristic]`: a mean such as ARPPU or ARPDAU can be set by a handful of accounts and move sharply when one of them leaves; "average spend per player" describes almost nobody; a small sample (or a small simulated population) may contain none of the heavy spenders at all. State the denominator (players, DAU or payers) every time a spend or conversion figure appears.
- For economy balance the lesson is the same without money: design for the median player and check the tails, because the top decile of an incremental economy can hold most of the currency (`gini`, `top10_share` in each checkpoint).

## 6. Reading distributions

Every per-player metric is reported as n, p10, p25, p50, p75, p90, mean, min and max. Use them this way:

- Quote the median with the p10-p90 range. In exponential economies the mean is dominated by the fastest players and can sit above p90.
- For a time-to-milestone, lower is faster: p10 is the fast tail (optimizers), p90 the slow tail. Tune the early game against the slow tail of `new_casual`, the endgame and exploit exposure against the fast tail of `optimizer`.
- Read `archetypes.<id>` before `overall`. `overall` mixes groups that differ by orders of magnitude, so its percentiles mostly reflect the mix of weights.
- Checkpoints: `first_session`, `day_1`, `day_7`, `day_14`, `day_30`, `day_60`, `day_90`, `end`, plus play-time checkpoints from 5 to 3,840 minutes. Each has balances, income rate, `next_wait`, `idle_minutes`, `nothing_to_buy_share` and `sink_source_ratio`.
- Currency values use nearest-rank percentiles so they stay exact for very large numbers.

## 7. How many players and days

Cost reference `[assumption: one timing from the skill's development machine, not a guarantee]`: about 2,000 players x 30 days takes about 30 s on 7 workers for a deep incremental profile. Cost grows roughly in proportion to players x days and with the number of purchases per player; shallow profiles are much faster. `--workers 0` picks CPU count minus one (maximum 8). Runs under 200 players are single-process. The same `--seed` gives identical results for any worker count (player i always uses the same random stream), so results are reproducible across machines.

| Question | Players | Days | Notes |
|---|---|---|---|
| Onboarding, first 15 minutes | 500-1,000 | 1 | add `--max-play-minutes 15`; seconds |
| First-week pacing | 1,000 | 7 | |
| Standard audit | 1,000-2,000 | 30 | the `economy_simulator.py` default is 1,000 x 30 |
| Long-term inflation, endgame | 1,000 | 60-90 | reaches the `day_60` / `day_90` checkpoints |
| One archetype in detail | 300-500 | as needed | `--archetypes optimizer,collector` |
| Free vs paying | 400 | 30 | `--compare-spending`; two runs of the paying archetypes only, split by their weights (defaults: 320 occasional, 80 frequent) |
| Update or event impact | 300 | 14 + 14 | four population runs; see `references/live-operations.md` |

Sizing rule `[heuristic]`: a percentile needs players on both sides of it. p10 and p90 need at least about 100 players in the group, so an archetype with weight 0.01 has stable tails only from 10,000 players upward. Rather than inflating the whole run, simulate that archetype alone with `--archetypes`. To check stability, rerun with a different `--seed`; if a conclusion changes, the run was too small. Watch `truncated_share`: above zero means some players hit the step limit and their late results are cut short.

## 8. Cohorts and incomplete cohorts

- The simulation is one cohort: every player starts on day 0 of a fresh account. It is not a live population, which mixes players of every age. Do not compare a simulated day-30 balance with a live "average wallet balance" without saying so. The update analyzer builds a veteran cohort explicitly (`--veteran-days`).
- Milestone times are computed over the players who reached the milestone. Always read `reached_share` first: "median 6 h to area 5" with `reached_share` 0.12 describes the fastest 12%, not the population. When `reached_share` is under about 0.5, report the share reached by the horizon instead of a median time.
- Lengthening `--days` changes milestone medians because slower players join the group that reached it. Compare runs only at the same horizon.
- The same trap exists in live data `[heuristic: standard cohort analysis]`: D30 retention for a cohort that joined 10 days ago does not exist yet, and cumulative spend per player for young cohorts is incomplete. When the user supplies analytics, ask for the cohort window and exclude cohorts younger than the metric's horizon.
- Checkpoint percentiles include every simulated player, active or not, because nobody churns. A `returning` player at `day_7` shows day-0 progress; that is intended, and it is why archetypes are read separately.
