# Incremental economies (idle, tycoon, simulator)

Open this when the game's core loop is "buy things that raise income, then buy more": incremental, idle, tycoon and simulator genres, or any game with a rebirth loop or offline earnings.

Evidence labels: `[documented]` official platform docs, `[published]` a named source, `[heuristic]` rule of thumb, `[assumption]` this skill's own modeling choice (including everything read from `scripts/econlib/`). Numbers quoted from "the example" come from running `progression_simulator.py` on `examples/healthy_incremental/economy_profile.json`.

## Contents

1. Core formulas
2. Additive generators vs multiplicative upgrades
3. Why cost growth must exceed effect growth
4. Payback period: the core design quantity
5. Prestige / rebirth loops
6. Offline income
7. Very large numbers
8. Worked example: the healthy profile
9. Checklist for a new incremental economy

## 1. Core formulas

```
cost of next unit      = base * rate^owned
cost of n units from k = base * rate^k * (rate^n - 1) / (rate - 1)
production             = base_production * owned * multipliers
```

- All three are from Anthony Pecorella, "The Math of Idle Games, Part I". [published: https://www.gamedeveloper.com/design/the-math-of-idle-games-part-i]
- Part I cites a growth rate of 1.07 for AdVenture Capitalist's first generator. [published: same page] The often-quoted "1.07 to 1.15" range is a `[heuristic: common practice]`; it is not stated on that page, so do not attribute it to Pecorella.
- In the profile: `cost: {"type": "exponential", "base": b, "growth": r}` where n is the current level, so `at(0)` is the price of the first unit. [assumption]
- Check a curve before using it:

```
python scripts/progression_simulator.py --curve '{"type":"exponential","base":100,"growth":1.15}' --levels 12
```

  Real output: level 0 costs 100, level 11 costs 465, cumulative 2.9K, ratio 1.15 at every level. The bulk formula gives the same total: 100 * (1.15^12 - 1) / 0.15 = 2,900.
- Windows PowerShell 5.1 strips the inner double quotes from that argument and the command fails with a JSON error. In PowerShell put the JSON in a file and pass `--curve @curve.json`; inline JSON works from bash. [assumption: observed on this skill's scripts]

## 2. Additive generators vs multiplicative upgrades

| | Additive generator | Multiplicative upgrade |
|---|---|---|
| Profile | effect `stat: "income_add"`, `value` linear in level, `target` = one source id | effect `stat: "income_mult"`, `value` exponential or linear in level |
| Income after n levels | grows linearly | grows geometrically (exponential value) or linearly (linear value) |
| Typical cost growth | low, 1.07 to 1.15 per level `[heuristic: common practice]` | much higher than its effect growth; the example uses x6 cost for x2 effect `[assumption]` |
| Role | steady stream of small purchases | rare, large jumps that re-price everything below them |
| Example profile | `drone_bay`: cost x1.15, +60/min per level | `drone_ai`: cost x6, drones x2 per level |

Stacking rules in `engine.py` `src_raw()` `[assumption]`:

- A source's rate = (base rate + sum of `income_add`) x product of multipliers.
- `income_mult` effects with the same `group` add their bonuses: two x1.5 effects in one group give x2.0. Effects with different groups, or no group, multiply: x2.25.
- The equipped collectible team and the `power` stat multiply on top; `multiplier_rules.max_total_income_mult` clamps the product.
- Decision rule: put effects that are meant to stack without limit (many small boosts, gamepass + event + pet bonuses) in one `group`; keep a separate group only for a multiplier you intend to compound. `[heuristic: common practice]`

## 3. Why cost growth must exceed effect growth

Take an upgrade whose cost grows by c per level and whose multiplier grows by m per level. The payback of level k on its target source is proportional to (c / m)^k.

- c > m: each level takes longer to pay back than the last. Purchases slow down and other upgrades get a turn.
- c = m: every level pays back in the same time, forever.
- c < m: each level pays back faster than the last, so purchases accelerate without limit.

(Arithmetic from the formulas in section 1; `[assumption]` as a design rule.)

Detectors:

| Code | Where | Fires when `[assumption]` |
|---|---|---|
| `UNBOUNDED_COMPOUNDING` | `flows.py`, static, reported by `inflation_analyzer.py` | An upgrade with no `max_level` has an exponential cost and an exponential `income_mult` effect whose `growth` >= the cost `growth`, with no `max` or `soft_cap` on the effect |
| `RUNAWAY_PROGRESSION` | `progression.py`, dynamic | Income (its running peak, so a prestige reset is not counted) doubled at least 12 times and the median of the last third of doubling intervals is below `runaway_doubling_shrink` (0.35) x the median of the first third, and under 1 minute |
| `SIMULATION_TRUNCATED` | `progression.py` | More than 25,000 purchase steps before the horizon |
| `INCOME_OVERFLOW` | `progression.py` | Income exceeded the float range; re-run with `meta.number_mode: "decimal"` |

`runaway_doubling_shrink` is a `[heuristic]` default in `templates/targets.json`; the user can override it.

`UNBOUNDED_COMPOUNDING` is narrow. It does not see `expr`, `table`, `polynomial` or `piecewise` curves, and it does not see two individually safe upgrades that compound through each other. A clean static check is not proof of stability: confirm with `RUNAWAY_PROGRESSION` on a horizon long enough for at least 12 income doublings. `[assumption]`

Fixes, in order of preference `[heuristic: common practice]`: raise cost growth above effect growth; add `max_level`; add `"soft_cap": {"at": X, "exponent": 0.5}` to the effect; move the effect into a shared `group` so it adds instead of multiplying.

## 4. Payback period: the core design quantity

```
cost_minutes    = cost / current income per minute (in the cost's currency)
gain            = relative income increase from buying one more level
payback_minutes = cost_minutes / gain
```

This is exactly what the simulator computes for every purchase (`decisions[]` in the JSON output) and what the reference player minimizes. `[assumption]`

- For an additive generator priced b * r^k that adds p per level, payback of level k = b * r^k / p. It grows by r each level. At r = 1.15 payback doubles about every 5 levels; at r = 1.07 about every 10. (ln 2 / ln r.)
- For a multiplicative upgrade, payback grows by c / m per level (section 3).
- Design by choosing payback, then derive price: price = target payback x income gained. `[heuristic: common practice]`
- A healthy economy keeps the payback of the best available purchase in a band: short at the start, rising slowly. Compare each primary-currency upgrade's `payback_median` with `measurements.typical_upgrade_payback`; more than `pointless_payback_ratio` (12) times above or below raises `UPGRADE_OVERPRICED` / `UPGRADE_UNDERPRICED`. That ratio is a `[heuristic]` default, overridable.
- `UPGRADE_OVERPOWERED` fires when a first level raises income by 300% or more for 5 minutes of income or less (fixed in code, not a target). `[assumption]`

## 5. Prestige / rebirth loops

A prestige wipes run-scoped progress in exchange for a permanent bonus, so the next run is faster.

Published formula families [published: Anthony Pecorella, "The Math of Idle Games, Part III", https://www.gamedeveloper.com/design/the-math-of-idle-games-part-iii], with c = the earnings the formula counts and p = prestige currency:

| Game | Formula | Shape |
|---|---|---|
| Realm Grinder | p = (sqrt(1 + 8c / 1e12) - 1) / 2 | square root (triangular numbers) |
| AdVenture Capitalist | p = 150 * sqrt(c / 1e15) | square root |
| Cookie Clicker | p = cbrt(c / 1e12) | cube root |
| Egg, Inc. | change in p = (c / 1e6)^0.14 | power 0.14 |

- Consequence: doubling prestige currency needs about 4x the earnings with a square root and 8x with a cube root. [published: same page] By the same arithmetic an exponent of 0.14 needs about 141x (2^(1/0.14)).
- Pick the root from how long you want runs to stretch: a lower exponent makes each extra point of prestige currency cost far more earnings, which pushes players to prestige at a steady multiple rather than play one run forever. `[heuristic: common practice]`

How the tool models it (`engine.py` `buy()`, kind `prestige`) `[assumption]`:

- `prestige[].cost` is a threshold price (n = prestiges so far). Paying it resets every currency in `resets.currencies` to its `start`, removes the listed upgrade and unlock levels, then pays `grants` (amount curve evaluated at the count before this prestige) and applies `effects` (value evaluated at the new count).
- The tool cannot express "prestige currency = f(lifetime earnings)" directly. Approximate it: make `cost` the earnings threshold for each successive prestige and `grants.amount` the currency paid at that threshold. Write the approximation into `meta.assumptions`.
- The reference player values a prestige by its income multiplier alone and does not subtract the progress it loses. It therefore prestiges as soon as the multiplier's payback beats the alternatives. Report prestige timings as "the model's timing", not as the optimal moment.
- Milestones are recorded for prestige counts 1, 2, 3, 5, 10, 25, 50 and 100 as `prestige:<id>:<count>`.

Design rules `[heuristic: common practice]`: the second run should reach the prestige point clearly faster than the first; each prestige should unlock something new to buy (the example's `token_forge` requires `rebirth`); prestige cost growth should exceed the growth of the permanent bonus, for the same reason as section 3.

## 6. Offline income

Model (`engine.py` `offline()`) `[assumption]`:

- When a session starts, elapsed time = real start time minus the end of the previous session, clamped to `offline.cap_minutes` plus any `offline_cap_add` effects.
- Each eligible source pays raw rate x `offline.efficiency` x `offline_mult` effects x clamped minutes. The raw rate ignores player efficiency and AFK share.
- Eligible sources: `offline.sources` = `"passive"` (default), `"all"`, or a list of source ids; a source's own `offline: true/false` overrides it.
- Only archetypes with `claims_offline: true` receive it. The reference player in `progression_simulator.py` plays one continuous session and never earns offline income, so offline findings come only from `inflation_analyzer.py` (population simulation).

Findings (`flows.py`; targets are `[heuristic]` defaults in `templates/targets.json`, overridable):

| Code | Fires when | Usual fix |
|---|---|---|
| `OFFLINE_UNCAPPED` | `cap_minutes` is null | Add a cap; compute elapsed time on the server |
| `OFFLINE_CAP_HIGH` | cap > `offline_cap_max_hours` (24) | Lower the cap or make extra cap an upgrade |
| `OFFLINE_EXCESSIVE` | offline income / online income > `offline_to_active_ratio_max` (1.0) for the primary currency | Lower `efficiency` or the cap |
| `OFFLINE_CLIENT_TIME` | `time_source` is `"client"` | Take elapsed time from the server clock (`os.time()` against a saved timestamp) |

- Set `time_source` from what the code does, not from what is intended; use `"unknown"` and list it in `meta.unknowns` if you cannot trace it.
- Quick bound: the largest single offline payout equals efficiency x cap minutes of passive income. The example has efficiency 0.1 and cap 120, so at most 12 minutes of passive income per absence; four `offline_battery` levels (+120 each) raise the cap to 600 and the bound to 60 minutes.
- "2 to 12 hours is common" for caps appears in the `OFFLINE_UNCAPPED` recommendation text. Treat it as `[heuristic: common practice]`, not a benchmark.

## 7. Very large numbers

Limits:

- A Luau `number` is a double-precision (64-bit) float; the docs give its range as about +/-1.7 x 10^308 with around 15 digits of precision, and define `int64` as -2^63 to 2^63 - 1. [documented: https://create.roblox.com/docs/luau/numbers]
- A double represents every integer exactly only up to 2^53 (about 9.007e15). Above that, adding a small amount to a large balance can change nothing. [published: IEEE 754 binary64 arithmetic; not stated on the Roblox page]
- `IntValue` holds a signed 64-bit integer (about 9.2e18). `[assumption: recalled, and assumed by the skill's NUMERIC_RANGE exploit check; the IntValue reference page does not state the width]`

What to do in the game `[heuristic: common practice]`:

- If any balance or price can pass 9e15, do not keep it in an `IntValue` and do not rely on integer-exact arithmetic.
- If anything can pass 1e308, store numbers as a mantissa and an exponent (value = mantissa x 10^exponent, mantissa kept in [1, 10)) and save both fields.
- Open-source Luau libraries, by name and license only: InfiniteMath (MIT, github.com/KdudeDev/InfiniteMath), Gigantix (MIT, github.com/DavldMA/Gigantix), AlyaNum (MIT). EternityNum has no clearly licensed canonical repository: do not vendor it.

What the tool does `[assumption]`:

- `meta.number_mode` is `auto`, `float` or `decimal`. In `auto`, `detect_number_mode` switches to decimal when any single curve exceeds 1e250 at level 0, the middle or the top of its range (uncapped upgrades are sampled to level 500, prestige to count 100).
- Decimal mode uses 30 significant digits and an effectively unbounded exponent; it is slower.
- Auto-detection samples curves one at a time. A product of several multipliers can still overflow in float mode; that surfaces as `INCOME_OVERFLOW`. Set `"number_mode": "decimal"` and re-run.
- Profile numbers may be strings: `"1e400"`, `"2.5M"`, `"3Qa"`.

## 8. Worked example: the healthy profile

`python scripts/progression_simulator.py --profile examples/healthy_incremental/economy_profile.json` (600 minutes, reference player). All numbers below are real tool output.

| Upgrade | Cost curve | Effect | Payback, first level | Payback growth per level |
|---|---|---|---|---|
| `pickaxe` | 20 x 1.6^n | mining x1.35^n | 0.63 min | x1.185 (1.6 / 1.35) |
| `drone_bay` | 60 x 1.15^n | +60/min per level | 1.0 min | x1.15 |
| `drone_ai` | 2.5K x 6^n | drones x2^n | 3.8 min | x3 (6 / 2) |
| `refinery_line` | 9K x 1.15^n | +4K/min per level | 2.25 min | x1.15 |
| `reactor_rod` | 6M x 1.15^n | +1.5M/min per level | 3.3 min | x1.15 |
| `reactor_coolant` | 300M x 6^n | reactor x2^n | 11.9 min | x3 |

- Every multiplier has cost growth above effect growth, so nothing compounds unbounded. The first three `pickaxe` paybacks are 0.63, 0.75, 0.89 minutes: ratio 1.185 as predicted.
- Each area introduces a new generator plus multiplier pair whose first-level payback is a little longer than the last area's (1.0, 2.25, 3.3 minutes; `gem_drill` level 1 already multiplies coins x1.2 when the reactor opens). That is the pacing lever: later content pays back more slowly.
- Area prices 30K, 20M, 60B (x667, then x3000) are reached at 14.5 minutes, 1.6 hours and 5.3 hours. A large price ratio does not mean a large time ratio once new generators arrive.
- 470 purchases in 10 hours (the first rebirth lands at 7.7 hours), 36 in the first 15 minutes, median 8 seconds between purchases, typical upgrade payback 8.3 minutes, 30 income doublings, final income 111B/min.
- Run to 2,400 minutes (`--minutes 2400`): rebirths land at 7.7, 10.2, 12.7, 14.6, 17.8, 22.8 and 32.8 hours. The first run takes 7.7 hours; later loops take 2.0 to 10.0 hours each, and the last two are the longest (rebirth cost grows 4x per count, the bonus only +1x).
- The single finding at 600 minutes is `CONTENT_EXHAUSTED_FAST` (Low): all areas in 5.3 hours against the incremental genre's `endgame_min_hours` of 15, a `[heuristic]` default; severity is Low because a prestige loop exists (an uncapped upgrade or a repeatable optional sink also counts; otherwise it is Medium).

## 9. Checklist for a new incremental economy

1. Fix the session targets first: first purchase time, purchases in the first 15 minutes, hours to the last area. Put them in `profile.targets` (see `progression-design.md`).
2. Define one primary `soft` currency and one always-available `active` source with no `requires`.
3. For each area or tier add one additive generator (cost growth 1.07 to 1.15 `[heuristic]`) and one multiplier on it with cost growth well above its effect growth (the example uses 3x the effect growth; `[assumption]`, a starting point to tune).
4. Check every multiplier: cost growth > effect growth, or a `max_level`, or a `soft_cap`.
5. Price the first purchase from payback: first price <= starting income x first-purchase target.
6. Price each area unlock as a multiple of income at the point you want it reached, then let the simulator tell you when it actually lands.
7. Add the prestige last: cost growth above bonus growth, at least one purchase that requires it, `resets` listed explicitly.
8. If there is offline income: set `efficiency`, `cap_minutes`, and `time_source` from the code.
9. If any curve can pass 9e15, plan number storage (section 7) and note it in `meta.assumptions`.
10. Validate, then simulate, and read the findings before tuning anything:

```
python scripts/validate_profile.py --profile economy_profile.json
python scripts/progression_simulator.py --profile economy_profile.json --minutes 600 --out progression.json
python scripts/inflation_analyzer.py --profile economy_profile.json --players 1000 --days 30 --seed 1
```

Choose `--minutes` so the run covers at least the first prestige; findings can change with the horizon (see `economy-balancing.md`).
