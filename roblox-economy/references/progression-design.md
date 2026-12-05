# Progression design

Open this when you are choosing curve shapes, pacing unlocks, setting time targets, or explaining a finding from `progression_simulator.py`.

Evidence labels: `[documented]` official platform docs, `[published]` a named source, `[heuristic]` rule of thumb, `[assumption]` this skill's own modeling choice (including everything read from `scripts/econlib/`). Every threshold named in backticks below lives in `templates/targets.json`; those values are `[heuristic]` starting defaults, not validated benchmarks, and the user can override each one (section 8).

## Contents

1. Goals at three time scales
2. Reward cadence in the first minutes
3. Curve families and modifiers
4. Unlock milestones and stage pacing
5. What the tool measures
6. Progression finding codes
7. Session-based progression (roguelike, match-based)
8. Setting per-game targets

## 1. Goals at three time scales

- A loop is a cycle the player repeats: act, get feedback, update their mental model, act again. An arc is "a broken loop you exit immediately": content consumed once. [published: Daniel Cook, "Loops and Arcs", Lost Garden, 30 Apr 2012, https://lostgarden.com/2012/04/30/loops-and-arcs/]
- Working consequence: upgrades with many levels are loops; area unlocks and one-off rewards are arcs. A profile with only arcs runs out (`CONTENT_EXHAUSTED_FAST`, `LATE_GAME_SATURATION`); a profile with only loops gives the player nothing new to aim at. `[assumption: this skill's reading of Cook]`

| Scale | Player question | Profile objects | Target keys |
|---|---|---|---|
| Short (seconds to minutes) | "What can I buy next?" | low-growth `upgrades[]` | `first_purchase_max_minutes`, `purchases_first_15_min`, `max_wait_base_minutes` |
| Medium (a session) | "What am I saving for?" | main-path `unlocks[]`, multiplier upgrades | `first_unlock_max_minutes`, `max_wait_fraction_of_playtime`, `stage_min_minutes` |
| Long (days) | "Why come back?" | `prestige[]`, collections, `levels` | `endgame_min_hours`, `endgame_max_hours` |

Decision rule `[assumption]`: at any point in the run the reference player should have at least one purchase inside the allowed wait and at least one visible goal beyond it. Check `decisions[].alternatives` for the first and `stages[]` for the second.

## 2. Reward cadence in the first minutes

Defaults (all `[heuristic]`, overridable): first reward within 0.5 minutes, first purchase within 2 minutes (1 for `incremental`, 1.5 for `tycoon` and `collection`, 20 for `competitive` and `shooter`), at least 8 purchases in the first 15 minutes (12 for `incremental`, 0 for `competitive`), first area unlock within 15 minutes.

Levers, cheapest first `[assumption]`:

1. A `once` source with no `requires` (tutorial reward) sized to buy the first upgrade immediately. The example grants 25 coins against a first price of 20, so the first purchase lands at 0 seconds.
2. A lower `cost.base` on the first upgrade.
3. A higher starting `rate` on the first `active` source. This shifts every later time too, so prefer levers 1 and 2.

The example reaches 36 purchases in the first 15 minutes with a median of 11 seconds between them in that window.

## 3. Curve families and modifiers

A curve maps an index n to a value (`curves.py`). What n means depends on where the curve sits `[assumption]`:

| Location | n |
|---|---|
| `upgrades[].cost`, `sinks[].cost` | current level (price of the next one) |
| `effects[].value` | owned level, n >= 1; the value is the total contribution, not the increment |
| `prestige[].cost` / `grants.amount` | prestiges so far |
| `sources[].rate` | player level (`levels`) |
| `sources[].amount` | streak day (daily) or session index (per_session), 0-based |
| `levels.requirement` | current player level |

| Type | Formula | Use it for `[heuristic: common practice]` |
|---|---|---|
| constant (or a bare number) | v | one-off unlock prices, flat rewards |
| `linear` | base + step*n | additive effects; XP rewards; costs only when the item has a low `max_level` |
| `exponential` | base * growth^n | repeatable upgrade costs; compounding multipliers (with a cap) |
| `polynomial` | base + coef*n^power | XP requirements and costs that should grow without running away from linear income |
| `logarithmic` | base + coef*ln(1+n) | effects that should flatten: luck, crit chance, speed |
| `table` | values[n]; `extrapolate` = `last`, `growth` or `linear` | hand-tuned lists copied from the game's config |
| `piecewise` | a different curve from each `from` index; `relative: true` restarts n at the segment | a steeper cost after a tier boundary |
| `expr` | Luau-style formula in `n`, e.g. `"100 * 1.15^n + 5*n"` | reproducing the game's own formula exactly |

- When the game's code contains a formula, use `expr` with that formula rather than fitting another family: the profile then matches the code. Allowed names are `n`, `level`, `lvl`, `x`, `pi`, `huge`; allowed functions are `min max floor ceil round sqrt abs pow exp log ln log10 clamp`; `math.` prefixes are stripped. `[assumption]`
- A cost that grows exponentially against income that grows polynomially eventually stalls; a cost that grows polynomially against income that compounds eventually becomes free. Match the family of each cost to the family of the income that pays for it. `[heuristic: common practice]`

Modifiers, valid on any object-form curve and applied in this order `[assumption]`:

| Modifier | Effect |
|---|---|
| `"multiplier": k` | scales the whole curve; the optimizer can tune it |
| `"soft_cap": {"at": X, "exponent": e}` | above X the value becomes X * (v/X)^e; default e is 0.5. Diminishing returns without a wall |
| `"min"`, `"max"` | hard floor and hard cap |
| `"round"` | `floor`, `ceil` or `round` |

Real output for `{"type":"exponential","base":1,"growth":2,"soft_cap":{"at":64,"exponent":0.5}}`: levels 5 to 9 give 32, 64, 90.5, 128, 181. Growth per level drops from 2.0 to 1.414 at the cap.

Choosing between them `[heuristic: common practice]`: use `max_level` when the upgrade should end; a hard `max` when the stat has a true ceiling (a probability, a cooldown); a `soft_cap` when you want players to keep buying at reduced value.

Inspect any curve before committing to it (from bash; in PowerShell put the JSON in a file and pass `--curve @curve.json`):

```
python scripts/progression_simulator.py --curve '{"type":"exponential","base":100,"growth":1.15}' --levels 12
```

The first line reports the detected shape: `flat`, `linear`, `logarithmic`, `polynomial`, `exponential`, `super-exponential`, or `short` (under 4 levels). Add `--decimal` for values past 1e308.

## 4. Unlock milestones and stage pacing

- Main-path stages are `unlocks[]` entries that have a `cost` and are not `optional`. Give each an `order` (1, 2, 3...) and chain them with `requires`. `[assumption]`
- Example pacing: stage prices 30K, 20M, 60B are reached at 14.5 minutes, 1.6 hours and 5.3 hours. Each stage takes roughly 3 to 6 times as long as the one before.
- Lengthening stages is normal; the allowed wait grows with playtime for that reason (`max_wait_fraction_of_playtime`). What to avoid is a stage with nothing to buy inside it. `[assumption]`
- Every stage should open something: a new source or upgrade that `requires` it, or an effect on the unlock itself. A stage that gates nothing is valued by the simulator as an income doubling by convention (`GOAL_GAIN`), which is a modeling fallback, not a measurement. `[assumption]`
- A free unlock (no `cost`, not `paid_only`) is granted automatically as soon as its `requires` are met; use it for level-gated features. `[assumption]`

## 5. What the tool measures

`python scripts/progression_simulator.py --profile P.json [--minutes 600] [--out progression.json]`. All rows `[assumption]`.

| Quantity | Field | Definition |
|---|---|---|
| Time to first reward | `measurements.time_to_first_reward` | 0 if a `once` source pays at the start; otherwise 1 / (highest starting rate), the time to earn one unit |
| Time to first purchase | `measurements.time_to_first_purchase` | first non-sink purchase |
| Early cadence | `measurements.purchases_first_15_min` | purchases with t <= 15 |
| Time between upgrades | `measurements.median_gap`, `max_chosen_wait`; `gaps[].chosen_wait`; `phase_gaps[]` (0-15 min, 15-60 min, 1-4 h, 4-16 h, 16 h+) | actual time between purchases, including deliberate saving |
| Longest forced wait | `measurements.max_gap`, `max_gap_at`; `gaps[].gap` | longest period with nothing at all affordable; includes a wait still running at the horizon (`pending_wait`) |
| Time to each unlock | `stages[].reached_minute`; `milestones[]` key `unlock:<id>` | first acquisition |
| Endgame time | `measurements.time_to_all_main_unlocks` | every main-path unlock owned |
| Other milestones | `milestones[]` | `upgrade:<id>`, `upgrade_max:<id>`, `prestige:<id>:<count>`, `level:<n>`, `first_purchase` |

- `time_to_first_reward` assumes income is continuous. If the game pays in chunks (one drop every 40 seconds), the true first reward is later; state that. `[assumption]`
- In `phase_gaps[]`, `median_gap` and `p90_gap` use chosen waits while `max_gap` uses forced waits, so `max_gap` can be smaller than `median_gap`. Do not compare them.
- All times are minutes of continuous play at efficiency 1.0. Real players are slower; get the spread from `player_simulator.py`.

## 6. Progression finding codes

Every code `progression.py` can emit. "Allowed wait" = max(`max_wait_base_minutes`, `max_wait_fraction_of_playtime` x play time when the wait starts): 6 minutes or 20% of playtime by default. Causes and fixes are `[heuristic: common practice]`; trigger conditions are `[assumption]`.

| Code | Meaning | Usual cause | Usual fix |
|---|---|---|---|
| `ONBOARD_NO_REWARD` | No income at t = 0 | Every source has `requires` | Leave one source ungated |
| `ONBOARD_SLOW_FIRST_REWARD` | First unit later than `first_reward_max_minutes` | Starting rate under 2 per minute | Raise starting rate or add a `once` grant |
| `ONBOARD_NO_PURCHASE` | Nothing bought in the whole horizon | First price far above income, or priced in an unearned currency | Fix the price or the source |
| `ONBOARD_SLOW_FIRST_PURCHASE` | First purchase later than `first_purchase_max_minutes` (High at 3x) | First price too high | Lower `cost.base` or add a starting grant |
| `ONBOARD_FEW_EARLY_PURCHASES` | Fewer than `purchases_first_15_min` | Early cost growth too steep, or one upgrade only | Lower early growth; add a second cheap upgrade |
| `ONBOARD_SLOW_FIRST_UNLOCK` | First main unlock later than `first_unlock_max_minutes` | First stage priced for mid-game income | Lower the first stage price |
| `PROGRESSION_CLIFF` | Forced wait above the allowed wait, at least `cliff_min_minutes`, and at least `cliff_ratio` (5) x the median of the previous 8 gaps | A price jump with no intermediate purchase | Lower that price, add a purchase before it, or raise income in the stage before |
| `EXCESSIVE_WAIT` | Same, but not abrupt relative to recent gaps | Costs outgrow income steadily | Lower cost growth or add a multiplier tier |
| `DEAD_END` | Content remains but nothing is reachable | Unmet `requires`, or the needed currency has no income | Fix the requirement chain or add the source |
| `UNREACHABLE_ABOVE_CAP` | Price above the currency's `cap` | Cap copied from an old config | Raise the cap or lower the price |
| `UNREACHABLE_NO_INCOME` | Available, unaffordable, zero income in its currency | Source gated behind the thing it pays for | Add or ungate a source |
| `UNREACHABLE_IN_PRACTICE` | ETA at end-of-run income exceeds both `endgame_max_hours` and `unreachable_horizon_multiple` x horizon | Price several orders of magnitude ahead of income | Cut the price or add income tiers between |
| `PROGRESSION_OUT_OF_ORDER` | A later-`order` stage is reached first | Missing `requires`, or the later stage is cheaper | Add `requires` or fix `order` |
| `PROGRESSION_SKIP` | Two consecutive stages less than `stage_min_minutes` apart | A multiplier makes the next stage instantly affordable | Raise the later price; check the multiplier before it |
| `CONTENT_EXHAUSTED_FAST` | All main unlocks before `endgame_min_hours` (Low if a prestige loop, an uncapped upgrade or a repeatable optional sink exists, else Medium) | Too few stages for the genre target | Add stages or a prestige loop, or lower the target if a short game is intended |
| `UPGRADE_NO_EFFECT` | Upgrade has no `effects` | Discovery missed the effect, or it is cosmetic | Add the effect, or model it as an optional unlock |
| `UPGRADE_NEVER_OPTIMAL` | Primary-currency upgrade never bought; payback above `pointless_payback_ratio` (12) x typical | Overpriced for its benefit | Cut price or raise benefit |
| `UPGRADE_POINTLESS` | Available but raises no income | Targets a source the player does not have; wrong `target` id | Fix `target` |
| `UPGRADE_OVERPOWERED` | First level gives +300% income or more for 5 minutes of income or less (fixed in code) | Multiplier priced like a generator | Raise cost or cut the effect |
| `UPGRADE_OVERPRICED` / `UPGRADE_UNDERPRICED` | Primary-currency upgrade with median payback 12x above / below typical | Cost base off by an order of magnitude | Rescale `cost.base` |
| `DOMINANT_STRATEGY` | Chosen in at least `dominant_choice_share` (0.8) of at least `dominant_min_decisions` (25) real choices, or the same share of all upgrade purchases (`purchase_share`) | Its effect grows nearly as fast as its cost | Steepen its cost or flatten its effect |
| `UPGRADE_REDUNDANT` | Two upgrades with identical cost and effect | Copy-paste | Differentiate or merge |
| `PATH_DOMINANT` | One `exclusive_group` option ends with `path_dominance_ratio` (1.5) x the income of the next | Paths balanced by feel | Rebalance; compare `paths[].options` |
| `RUNAWAY_PROGRESSION` | Income doublings accelerate (see `incremental-economies.md`) | Effect growth at or above cost growth | Cap or steepen the offending upgrade |
| `SIMULATION_TRUNCATED` | Over 25,000 steps before the horizon | Runaway growth or a free repeatable | Find the zero or shrinking price |
| `INCOME_OVERFLOW` | Income exceeded float range | Uncapped compounding | Set `meta.number_mode: "decimal"`; then fix the compounding |

Reading notes `[assumption]`:

- At most 6 wait findings are reported, worst first. Each is attributed to `blocked_on`, the main-currency item the player was saving for, and its evidence lists `main_unlocks_not_yet_reached`.
- `UNREACHABLE_*` checks only items never bought whose requirements are already met at the end of the run (`UNREACHABLE_ABOVE_CAP` ignores requirements). Content behind an unmet requirement is silent unless the run stalls (`DEAD_END`).
- "Typical payback" is the median over every primary-currency upgrade purchase in the run, so it depends on the horizon. In the example it is 8.3 minutes at 600 minutes and 1.2 minutes at 2,400 minutes (post-rebirth re-buys dominate). Quote the horizon with every finding.
- A `not reached` verdict in `upgrades[]` is not a finding; it means the reference player never bought it within the horizon.

## 7. Session-based progression (roguelike, match-based)

Model `[assumption]`:

- Per-run currency: `currencies[]` with `"scope": "session"`. It resets to `start` when a session ends.
- Per-run upgrades: `upgrades[]` with `"scope": "session"`. Their levels are removed when a session ends. (`unlocks[]` have no `scope` field in the schema; they are always permanent.)
- Meta progression: an `account`-scope currency plus permanent upgrades priced in it.
- Run-start grants: `sources[]` with `kind: "per_session"`; the `amount` curve takes n = session index.
- The engine equates one run with one play session. If players do several runs per sitting, set the archetype's `session_minutes` to the run length and raise `sessions_per_day`.

Analysis procedure:

1. In-run pacing: `progression_simulator.py --minutes <run length>`. The reference run is one continuous session, so session-scope state never resets inside it; a horizon longer than a run produces meaningless late findings.
2. Meta pacing across runs: `player_simulator.py --days N` with archetypes whose `session_minutes` equal the run length. Read unlock times in days and sessions from its checkpoints.
3. For a session-scope upgrade the break-even test is strict: `payback_minutes` must be shorter than the run time remaining when it is bought, or it never returns its cost. `[assumption]`

Genre defaults for `roguelike` (`[heuristic]`, overridable): first purchase within 3 minutes, 4 purchases in the first 15, base allowed wait 12 minutes. `competitive` and `shooter` allow 45-minute waits and expect no purchases in the first 15 minutes.

## 8. Setting per-game targets

Merge order, later wins (`profile.py` `targets_for`) `[assumption]`: `templates/targets.json` `default` < the block for `meta.genre` < `profile.targets` < the `--targets` file.

Put agreed targets in the profile so every script uses them:

```json
"targets": {
  "first_purchase_max_minutes": 3,
  "purchases_first_15_min": 5,
  "max_wait_base_minutes": 10,
  "endgame_min_hours": 6
}
```

- A `--targets` file is the same flat object (keys only, no `default` / `genres` wrapper). Use it for what-if runs without editing the profile.
- Unknown keys are ignored silently; copy key names from `templates/targets.json`, do not type them from memory.
- The effective targets used for a run are echoed in the output under `targets`. Check there when a finding looks wrong.
- Rules for changing a target `[assumption]`: change it because the designer states a different intent for this game ("sessions are 40-minute matches"), never to make a finding disappear. Record the reason in `meta.assumptions`. When reporting, say which targets are defaults and which were set by the user.
- Do not edit `templates/targets.json` for one game.
