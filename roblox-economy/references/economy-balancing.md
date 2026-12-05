# Economy balancing

Open this when you are about to change numbers: fixing a finding, hitting a time target, comparing two versions of a profile, or explaining why the simulator bought what it bought.

Evidence labels: `[documented]` official platform docs, `[published]` a named source, `[heuristic]` rule of thumb, `[assumption]` this skill's own modeling choice. Everything in sections 2 to 5 describes `scripts/econlib/` as read from the code and is `[assumption]`: it is the skill's model of a player, not a measurement of real players. Thresholds from `templates/targets.json` are `[heuristic]` defaults the user can override.

## Contents

1. Workflow
2. The reference player and its decision heuristics
3. Limits you must state when reporting
4. Upgrade efficiency: concepts and output fields
5. Using `economy_optimizer.py`
6. Reading a before/after comparison
7. Common balancing mistakes
8. Authorization rule

## 1. Workflow

Measure, pick one target, change one parameter, re-simulate, compare. `[heuristic: common practice; one change at a time is the standard way to keep cause and effect attributable]`

1. **Measure.** `python scripts/progression_simulator.py --profile current.json --minutes 600 --out before.json`. Keep `before.json`.
2. **Pick one target.** One finding code or one number: "area_core at 75 minutes", "no `PROGRESSION_CLIFF` before 2 hours". Express it as a metric the optimizer accepts (section 5) or a field in `measurements`.
3. **Change one parameter** in a copy of the profile (never the original): by hand, or with the optimizer.
4. **Re-simulate** with the same `--minutes` and the same targets.
5. **Compare** (section 6). If the target is met and `new_codes` is empty, keep the change and return to step 2. If not, revert and try a different parameter.
6. **Check behavior spread** once the reference run is clean: `python scripts/player_simulator.py --profile proposed.json --players 1000 --days 30 --seed 42 --out sim.json`, then `python scripts/inflation_analyzer.py --profile proposed.json --sim sim.json`.
7. **Compare versions for existing players** before anything ships: `python scripts/update_impact_analyzer.py --before current.json --after proposed.json`.

Which parameter to reach for `[heuristic: common practice]`:

| Goal | First choice | Avoid |
|---|---|---|
| Move one milestone | that item's `cost` | a global multiplier |
| Shorten one cliff | price of the item after the gap, or add an intermediate purchase | raising base income |
| Slow everything after a point | cost `growth` of the upgrades bought there | lowering early income |
| Remove a dominant upgrade | its cost `growth` or a `soft_cap` on its effect | nerfing its base effect to nothing |
| Speed up onboarding | first `cost.base`, or a `once` grant | a starting-rate change that moves every later time |

## 2. The reference player and its decision heuristics

`progression_simulator.py` and the optimizer use one deterministic player (`engine.py` `REFERENCE_ARCHETYPE`):

- efficiency 1.0, no AFK time, one continuous session of `--minutes`;
- `payback` policy with full knowledge;
- no Robux spending, no offline income, events ignored;
- the day-0 daily reward and any `once` grants are paid at the start.

The simulator is event-driven: income is constant between purchases, so it jumps straight to the moment the chosen purchase becomes affordable. Results are exact for the model, not sampled.

At every step it scores each available item, keeps the lowest score in each currency (ties: lower cost), and buys whichever of those is affordable soonest:

| Policy | Score | Used by |
|---|---|---|
| `payback` | wait + cost_minutes / gain | reference player; `optimizer`, `collector`, `competitive`, `free_to_play` archetypes |
| `cheapest` | wait | casual archetypes |
| `random` | uniform among items affordable within `patience_minutes` (default 20) | archetypes that set it |

- `wait` = minutes until affordable at the current net income; `cost_minutes` = cost / net income per minute in the cost's currency; `gain` = relative income increase from one more level, summed over currencies.
- `knowledge` mixes policies per decision: a `payback` player with knowledge 0.5 uses `cheapest` half the time.
- **Zero-income purchases** (`gain` = 0): if the item gates something with a gain, it is scored as the pair "this plus the best thing it gates". Otherwise the gain is assumed: `GOAL_GAIN` = 1.0 (valued like an income doubling) for main-path unlocks and prestiges, `MINOR_GAIN` = 0.25 for everything else. These two constants are conventions; any timing that depends on them is a modeling choice.
- **Optional sinks and optional unlocks** are bought the moment cost <= `desire` x balance, ahead of everything else.
- **Gachas** are scored on the expected improvement to the equipped team (scaled by 0.5 + `risk_tolerance`) plus a bonus for new items weighted by `collection_priority`; skipped when that is under 0.5%.
- Items priced above their currency's `cap`, or in a currency with zero net income, are never chosen.

## 3. Limits you must state when reporting

Say "the reference player" or "simulated players", never "players". Include the relevant limits below with any result that depends on them.

1. **One purchase target per currency.** Each currency is its own budget: the player picks the best item in each currency and buys whichever is affordable soonest, so an affordable upgrade in a second currency is bought even while the player saves in the first. In the example, `gem_drill` (20 gems, payback 250 minutes) is bought at 52 minutes. Payback comparisons and findings use primary-currency upgrades only.
2. **Prestige is valued without its reset.** `gain` for a prestige counts the multiplier and ignores the upgrades and currency it wipes. Prestige timings are the model's, not an optimum.
3. **Relative gains are summed across currencies.** The first income in a new currency counts as +1.0 (a doubling). In the example `area_cavern` scores a gain of 1.0 because it starts a 0.4 gems/min source.
4. **Greedy, one step ahead.** No multi-step planning and no bulk buying; a strategy that requires saving past several cheaper options is not found unless the gating rule above covers it.
5. **Continuous income.** No drop variance, no combat failure, no travel time. If the profile's rates are averages, the early-minute numbers are optimistic.
6. **Horizon dependence.** Typical payback, `max_gap` (the longest forced wait) and several upgrade findings change with `--minutes`. `max_gap` includes a wait still in progress at the horizon (`pending_wait`).
7. **Population results are hypothetical.** Archetypes in `templates/default_player_profiles.json` are assumed, not fitted; findings from them carry `status: "hypothetical"`.

## 4. Upgrade efficiency: concepts and output fields

All fields are in `progression_simulator.py --out` JSON.

| Concept | Definition | Field |
|---|---|---|
| Payback | Minutes for the added income to repay the price | `decisions[].payback_minutes`; per upgrade `upgrades[].payback_first`, `payback_median`, `payback_min`, `payback_max` |
| ROI | Paybacks per hour at first purchase (60 / `payback_first`) | `upgrades[].roi_per_hour_at_first` |
| Marginal ROI | The same quantities for each successive level; watch them fall | `decisions[]` filtered by `id`: `gain`, `cost_minutes`, `payback_minutes` per `level` |
| Opportunity cost | Next-level payback minus the best next-level payback at the end of the run | `upgrades[].opportunity_cost_minutes`, `next_payback` |
| Break-even | Purchase time + payback; worth buying only if earlier than the end of the period that matters (the run, the session, the event) | `decisions[].t` + `decisions[].payback_minutes` |
| Compounding | Income growth that feeds further growth | `measurements.income_doublings`; `timeline[].rate_log10`; `curves[].cost_growth_per_level` vs `curves[].effects[].growth_per_level` |
| Complementary upgrades | Two upgrades that multiply each other on a shared source: buying one raises the value of the other | `relationships[].relationship` = `complementary (multiply each other)` |
| Additive upgrades | Same `group`, or both `income_add`: each dilutes the other's relative gain | `relationships[].relationship` = `additive (diminishing together)` |
| Mutually exclusive paths | `exclusive_group` members; each is simulated with the others banned | `paths[].options[]`: `final_rate_log10`, `all_main_unlocks`, `power` |
| Share of spending / of choices | Where primary currency went; how often it was the best pick among 2+ options; its share of all upgrade purchases | `upgrades[].spend_share`, `choice_share`, `purchase_share` |
| Verdict | `ok`, `overpowered`, `overpriced`, `underpriced`, `dominant`, `never optimal (overpriced)`, `no measurable benefit`, `no effect`, `non-income`, `not reached` | `upgrades[].verdict` |

Worked numbers from `examples/healthy_incremental` (600 minutes): `pickaxe` level 1 costs 20 at 90 coins/min, so `cost_minutes` = 0.22, `gain` = 0.35, payback 0.63 minutes, `roi_per_hour_at_first` = 94.5. By its last level `pickaxe` payback reaches 73.0 minutes. `reactor_coolant` takes 78% of all coins spent but only 2% of choices: few, very large purchases.

Complementary pairs deserve a joint check `[assumption]`: an additive generator and its multiplier (for example `drone_bay` and `drone_ai`) are each fair alone and can still compound together. Look at `income_doublings` and `RUNAWAY_PROGRESSION`, not at either upgrade's table row.

## 5. Using `economy_optimizer.py`

It proposes parameter values that make the reference player hit time targets. It writes a new profile; it never edits the input profile or the game.

**Auto mode** derives objectives from the detectors:

```
python scripts/economy_optimizer.py --profile current.json --auto --fix onboarding,cliffs --out-profile proposed.json --out optimization.json
```

- `onboarding`: for `ONBOARD_SLOW_FIRST_PURCHASE`, scale the first item's price until first purchase lands at 0.8 x `first_purchase_max_minutes`.
- `cliffs`: for each High or Medium `PROGRESSION_CLIFF` / `EXCESSIVE_WAIT`, scale the price of the item after the gap until the gap is 0.9 x the allowed wait.
- Auto mode only ever scales prices, and skips optional sinks. It will not add content, change growth rates or touch effects.
- On the healthy example it proposes 0 changes.

**Objectives file** for explicit targets:

```json
[{"metric": "milestone:unlock:area_core", "target_minutes": 75,
  "parameter": "unlocks.area_core.cost", "tolerance": 0.1}]
```

```
python scripts/economy_optimizer.py --profile examples/healthy_incremental/economy_profile.json --objectives objectives.json --out-profile proposed.json
```

Real output for that command: `unlocks.area_core.cost 20M -> 8.43M (x0.421)`, target 75.0m, result 68.6m.

| Element | Syntax |
|---|---|
| Metric | `milestone:<key>` (any key from `milestones[]`, e.g. `unlock:area_core`, `prestige:rebirth:1`, `all_main_unlocks`), `gap_before:<item id>` (longest forced wait, with nothing affordable, while the player was saving for that item), `first_purchase`, `max_forced_wait_ratio` (worst forced wait divided by the allowed wait at that point; give the target in `target_minutes` as a plain ratio such as 0.85) |
| Parameter path | `<section>.<id>.<field>[.<subfield>]`, list items by index; sections: `upgrades`, `unlocks`, `prestige`, `sources`, `sinks`, `currencies`, `events`, `gachas` |
| Examples | `upgrades.pickaxe.cost.base`, `upgrades.pickaxe.cost.growth`, `upgrades.pickaxe.effects.0.value.growth`, `unlocks.area_core.cost`, `sources.mining.rate`, `prestige.rebirth.cost.base` |
| Optional keys | `tolerance` (default 0.1 = within 10%), `min_scale` (0.001), `max_scale` (1000) |
| Flags | `--minutes` (default 600), `--passes` (default 2), `--targets`, `--out` |

Rules and limits:

- The path must end on a number. A path ending on a curve object is rejected; add `.base`, `.growth`, `.step`, `.value` or `.multiplier`.
- Effects live in a list; address one by index (`effects.0.value.growth`).
- `target_minutes` must be below `--minutes` (not applicable to `max_forced_wait_ratio`).
- Auto mode treats a `PROGRESSION_CLIFF` as "the next stage is priced out of reach": it scales the price of the first unreached main unlock until `max_forced_wait_ratio` is about 0.85, instead of the stopgap upgrade the player happened to be saving for. Other long waits are tuned on the blocking item with `gap_before`.
- Each objective scales one parameter by bisection between `min_scale` and `max_scale`; integer values are rounded to 3 significant digits. Objectives are solved in order of target time, and the list is run `--passes` times so earlier fixes are re-checked.
- Statuses in `log[]`: `solved`, `already within tolerance`, `best effort (metric is not smooth in this parameter)`, `target not reachable by scaling this parameter...`, `error: ...`. `log[]` has one record per objective per pass; `changes[].status` keeps `solved` when a later pass finds it already within tolerance.
- "Not reachable" means this parameter cannot produce that time. Choose a different parameter; do not widen the scale range blindly.
- The proposed profile's `meta.profile_version` gets a `+proposed` suffix.

## 6. Reading a before/after comparison

The optimizer output has `before` and `after` (each with `measurements`, `findings_by_severity`, `finding_codes`, `milestones`), plus `resolved_codes` and `new_codes`. For manual changes, diff two `progression_simulator.py --out` files on the same fields.

Read in this order:

1. **`new_codes` first.** Any new code is a side effect to resolve or justify before the change is acceptable. In the example above, cutting `area_core` to 8.43M resolved nothing and raised no new code.
2. **The target metric.** Is it inside tolerance?
3. **Downstream milestones.** Everything after the changed item moves. In the example `area_void` moved from 319.5 to 303.9 minutes and the second rebirth entered the 600-minute window at 593 minutes.
4. **`max_gap` with `pending_wait`.** In the example the longest forced wait "improved" from 8.2 minutes to 1.0 minute only because the pending wait for the second rebirth no longer straddled the horizon. That is not a pacing improvement.
5. **`typical_upgrade_payback`.** If it shifts, relative findings (`UPGRADE_OVERPRICED`, `UPGRADE_UNDERPRICED`) can appear or vanish without any change to those upgrades.
6. **Sensitivity.** A 58% price cut moved the milestone by 27%. Report that ratio; a parameter with low leverage is the wrong lever.

A change is acceptable when the target is met, no new High or Critical finding appears, any other new code has been explained to the user, and the population run (step 6 of the workflow) does not contradict it.

## 7. Common balancing mistakes

| Mistake | Why it fails | Do instead |
|---|---|---|
| Tuning to the reference player only | It plays at efficiency 1.0 without breaks; the default casual archetypes run at 0.6 to 0.85 and buy the cheapest thing. A wait that just passes for the reference player fails for them `[assumption]` | Leave margin on targets; confirm with `player_simulator.py` percentiles (p10 to p90), not the median alone |
| Fixing a cliff by adding a multiplier | The multiplier applies to everything after it, shortening every later stage and risking `PROGRESSION_SKIP` or `RUNAWAY_PROGRESSION` | Change the one price, or add an intermediate purchase |
| Changing several things at once | The comparison cannot attribute the result; interactions hide regressions | One parameter per iteration; let the optimizer handle ordered multi-objective passes |
| Raising a target until the finding disappears | The economy did not change | Change a target only on stated design intent (see `progression-design.md`) |
| Comparing runs with different `--minutes` or targets | Horizon-dependent metrics differ for that reason alone | Fix both for the whole balancing session |
| Treating a `not reached` verdict or a prestige timing as a design flaw | `not reached` only means not bought within the horizon; prestige timing is the model's (section 3, limit 2) | Check the limit before reporting |
| Fixing late-game surplus by cutting early income | Onboarding targets break first | Add or scale sinks where the surplus is; see `economy-fundamentals.md` |
| Trusting a clean reference run for a trading game | No market is simulated | Run `inflation_analyzer.py` and report supply versus removal only |

Estimate the size of a change before simulating: a new reward's impact is roughly probability x amount x frequency against current income. Roblox describes this expected-value approach. [documented: https://create.roblox.com/docs/production/game-design/balance-virtual-economies]

## 8. Authorization rule

Nothing is applied to the game without explicit authorization from the user.

- The scripts are read-only with respect to the game and the input profile. `economy_optimizer.py` output is marked `PROPOSAL ONLY` and refuses an `--out-profile` equal to `--profile`.
- You may freely create and edit proposed profile copies, run any simulator, and write reports.
- You may not edit the game's Luau config, DataStore contents, Studio instances, product prices or live configuration on the strength of a simulation result alone. Present the proposed values, the before/after comparison, the limits from section 3 and any `new_codes`, then wait for the user to say which changes to apply.
- Authorization covers the specific changes listed. A new optimizer run or a new parameter needs a new confirmation.
- Changes that take value from existing players (removed content, clamped levels, capped balances) are listed by `update_impact_analyzer.py` under "requires approval"; surface them separately and never bundle them into a general "apply the rebalance" confirmation.
- After an authorized change is applied, re-inspect the game, update the profile and its `meta.profile_version`, and re-simulate to confirm the game now matches the proposal.
