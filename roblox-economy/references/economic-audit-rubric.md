# Economic audit rubric

How findings are classified and how the 0-100 score is built. The score is a structured heuristic: a transparent sum of penalties for the problems the tools found. It ranks design risk between versions of the same game. It has not been validated against retention or revenue and must not be presented as a predictor of commercial success.

## Findings

Every analyzer emits findings with the same fields (`scripts/econlib/findings.py`):

| Field | Meaning |
|---|---|
| `code` | Stable identifier, e.g. `PROGRESSION_CLIFF`. Grep the scripts for it to see the exact rule. |
| `severity` | Critical, High, Medium, Low |
| `category` | One of the 14 rubric categories below |
| `status` | `confirmed` (follows from the profile, arithmetic or a definite code fact), `potential` (static code pattern, needs the lines read), `hypothetical` (depends on simulated behaviour or forecast inputs) |
| `confidence` | high, medium, low |
| `location` | `path:line` for code, `profile:<section>.<id>` or `catalog:products.<id>` otherwise |
| `evidence` | The numbers behind it |
| `recommendation` | A concrete change when the tool can name one |
| `source` | Policy or documentation URL when a platform rule is involved |

Severity guide:

- **Critical**: players or the studio lose money or data, a platform rule is broken, or progression is impossible. Examples: `DESTRUCTIVE_MIGRATION`, `PAID_RANDOM_ODDS_UNDISCLOSED`, `CONVERSION_ARBITRAGE`, `UNREACHABLE_NO_INCOME` on main content, `PAY_TO_WIN_DIRECT` in a competitive game.
- **High**: most players hit it, or it distorts the whole economy. Examples: `ONBOARD_SLOW_FIRST_PURCHASE` at 3x the target, `OFFLINE_UNCAPPED`, `RUNAWAY_PROGRESSION`, `CLIENT_CONTROLLED_AMOUNT`, `DECEPTIVE_DISCOUNT`.
- **Medium**: noticeable and fixable by tuning. Examples: `UPGRADE_NEVER_OPTIMAL`, `PACK_VALUE_INVERTED`, `EXCESSIVE_WAIT`.
- **Low**: polish or an observation worth recording. Examples: `CURRENCY_REDUNDANT`, `NO_PREMIUM_TIER`.

Before reporting a Critical or High finding, open the location it cites. If the code or config disproves it, drop it and say why; if it confirms a `potential` finding, say that it was confirmed by reading the code.

## Categories

| Category | What it asks | Fed by | Typical codes |
|---|---|---|---|
| Onboarding reward speed | Does a new player earn and buy something within the first minutes? | progression | `ONBOARD_*` |
| Progression clarity | Are stages reached in order, without cliffs or skips? | progression | `PROGRESSION_CLIFF`, `PROGRESSION_SKIP`, `PROGRESSION_OUT_OF_ORDER` |
| Reward satisfaction | Is there a steady cadence of meaningful purchases? | progression | `EXCESSIVE_WAIT`, `ONBOARD_FEW_EARLY_PURCHASES` |
| Upgrade meaningfulness | Is each upgrade a real choice? | progression | `UPGRADE_*`, `DOMINANT_STRATEGY`, `PATH_DOMINANT` |
| Long-term progression | Is there enough content, and is all of it reachable? | progression, simulation | `UNREACHABLE_*`, `DEAD_END`, `CONTENT_EXHAUSTED_FAST`, `LATE_GAME_SATURATION` |
| Economic stability | Do sources and sinks stay in proportion? | simulation + inflation | `INSUFFICIENT_SINKS`, `OFFLINE_*`, `RUNAWAY_PROGRESSION`, `UNBOUNDED_COMPOUNDING`, `TRADABLE_CURRENCY_INFLATION` |
| Currency usefulness | Does every currency have a job? | inflation | `DEAD_CURRENCY`, `CURRENCY_NO_SOURCE`, `CURRENCY_UNUSED`, `CURRENCY_REDUNDANT` |
| Monetization value | Do products offer honest, clear value? | pricing, monetization, collection | `DECEPTIVE_DISCOUNT`, `FAKE_SCARCITY`, `PAY_TO_PROGRESS_STRONG`, `PACK_*`, `BUNDLE_*`, `PAID_RANDOM_*` |
| Competitive fairness | Can free players compete on skill? | monetization | `PAY_TO_WIN_*`, `PAID_EXCLUSIVE_STRONGEST`, `ROSTER_PAYWALL` |
| Collection depth | Are odds valid and is collecting worthwhile? | collection | `RARITY_*`, `COLLECTION_*`, `ITEM_DOMINATES` |
| Update sustainability | Does the next update respect existing players? | update analysis | `DESTRUCTIVE_MIGRATION`, `UPDATE_*`, `EVENT_PERMANENT_BOOST` |
| Exploit resistance | Are economic transactions server-authoritative and idempotent? | exploit scan (code) + profile checks | `CLIENT_*`, `RECEIPT_*`, `PURCHASE_GRANTED_TWICE`, `DATASTORE_*`, `REMOTE_NO_RATE_LIMIT` (one finding per file, listing the remotes), `CONVERSION_ARBITRAGE` |
| Advertising viability | Does paid acquisition pay back? | ads / forecast inputs | `AD_*`, `FORECAST_UNPROFITABLE` |
| Maintenance requirements | Can the team keep balancing this? | profile hygiene | `COMPLEXITY_*`, `CONFIG_SCATTERED`, `PROFILE_UNKNOWNS`, `PRICE_UNVERIFIED` |

A category is **assessed** only when the analysis that feeds it ran. With no Luau source scanned, exploit resistance is either not assessed or marked partial (profile-level checks only). With no forecast or ads inputs, advertising viability is not assessed. Unassessed categories are left out and the remaining weights are renormalized, so a high score from a narrow run says little: always state how many of the 14 categories were assessed.

## Scoring

```
penalty(finding)  = severity_penalty x status_factor x confidence_factor x repeat_decay^k
category score    = max(0, 100 - sum of penalties in the category)
overall           = weighted mean of assessed category scores
```

Defaults (`templates/rubric_weights.json`, all editable, pass `--weights` to override):

- Severity penalties: Critical 40, High 22, Medium 10, Low 3.
- Status factors: confirmed 1.0, hypothetical 0.75, potential 0.6. An unconfirmed static match counts for less than a proven problem.
- Confidence factors: high and medium 1.0, low 0.7.
- Repeat decay 0.5: the k-th repeat of the same code in a category counts half as much as the one before, so ten unthrottled remotes do not erase the category by repetition alone.
- Weights by genre: incremental games weight onboarding, reward cadence and long-term progression; competitive games weight competitive fairness at 16 against 2-3 elsewhere; collection games weight collection depth and exploit resistance.

Bands: 85+ healthy, 70+ workable with known weaknesses, 50+ needs rebalancing, below 50 structurally unsound. Any Critical finding sets the band to "blocked by critical findings" whatever the number.

Worked example for economic stability: `OFFLINE_UNCAPPED` (High, confirmed) 22, `OFFLINE_EXCESSIVE` (High, hypothetical) 22 x 0.75 = 16.5, `INSUFFICIENT_SINKS` (Medium, hypothetical) 10 x 0.75 = 7.5, so the category scores 100 - 46 = 54.

## Using the score

- Compare a game with its own earlier version, same seed and settings. Do not compare different games or different coverage.
- Quote the category scores and the findings behind them, not the single number alone.
- A clean score means the checks that ran found nothing. It does not mean the economy is fun, and it says nothing about areas the profile left in `meta.unknowns`.
- Targets behind many findings are heuristics in `templates/targets.json`. When the designer intends something the default flags (a deliberately slow competitive unlock, say), set the target in `profile.targets` instead of ignoring the finding.

## Report severity table

Every audit report lists findings as Critical, High, Medium or Low with status and confidence, and each recommendation names the config, script or system to change. `scripts/generate_report.py` produces that structure; the agent's job is to verify the top items against the code and to replace generic wording with the specific change.
