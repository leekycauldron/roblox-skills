# Collection economies

Read this when the game has pets, characters, weapons, skins, mutations or any other item obtained by rolling, hatching, opening or crafting. Tool: `scripts/collection_analyzer.py` (logic in `scripts/econlib/collect.py`); the population simulator rolls the same pools through `scripts/econlib/engine.py`.

Labels: `[documented]` official Roblox docs, `[published]` named source, `[heuristic]` rule of thumb, `[assumption]` this skill's modeling choice, `[observed]` a public listing. Unlabeled sentences describe what the code does or are arithmetic.

## Contents

1. Mapping a game onto `profile.collectibles`
2. Odds arithmetic for one item
3. Completing a collection
4. Pity, duplicates and deterministic alternatives
5. Inventory capacity and equip slots
6. Dominance and invalidation by new content
7. Supply and sinks when items trade
8. Finding codes
9. Paid random items
10. Worked example

## 1. Mapping a game onto `profile.collectibles`

| Game concept | Profile field | Notes |
|---|---|---|
| Rarity tiers | `rarities` | Ordered most common to rarest. The order drives pity, luck and the inversion checks. If omitted, tiers are sorted alphabetically, which is almost never the intended order. |
| Pet / character / weapon | `items[]` with `rarity`, `value` | `value` is the item's contribution to the team stat (section 5). |
| Skin / cosmetic collectible | `items[]` with `value: 0` | Counts toward completion, never changes income or power. |
| Mutation / shiny / golden tier | `duplicates.mode: "merge"` | `merge_count` copies (default 3) become one copy of the next tier; value is multiplied by `merge_value_mult` (default 2.0) per tier, up to `max_tier` (default 1). Alternatively list each mutation as its own item in the pool. |
| Egg / crate / banner | `gachas[]` with `pool`, `currency`, `cost` | Optional `requires`, `pity`, `luck_min_rarity`. |
| Paid egg / key crate | same gacha plus `robux_priced: true`, or a catalog product with `"gacha": "<id>"` | Either marks the pool as paid for the compliance checks. A `robux_priced` gacha is never bought with soft currency in the simulator; it is rolled only through a product. |
| Luck boosts | effect `luck_mult` with `target` = gacha id or `*` | Multiplies the weight of items at or above `luck_min_rarity` (default: the second tier), then renormalizes. `collection_analyzer.py` reports base odds only; luck appears in the population simulation. |

Use either `weight` or `probability` for a whole pool, never both on one entry: the analyzer reads `probability` first and the simulator reads `weight` first. Weights are normalized silently. Probabilities are also normalized, but a total other than 1 raises `RARITY_ODDS_DO_NOT_SUM` because the stated odds are then not the real ones.

For a competitive roster (characters or weapons that fight each other), model the options as `unlocks` with `competitive_power`, not as collectibles; see `references/competitive-economies.md`.

## 2. Odds arithmetic for one item

For drop chance `p` per roll, with independent rolls:

- Expected rolls: `1/p`. This is a mean, not a promise: about 63% of players have the item by roll `1/p`, and 37% do not.
- Rolls for confidence `c`: `ln(1-c) / ln(1-p)`. For small `p`: 50% needs about `0.69/p`, 90% about `2.30/p`, 99% about `4.61/p`.

| p | 1 in | 50% of players by | 90% of players by | 99% by |
|---|---|---|---|---|
| 10% | 10 | 7 | 22 | 44 |
| 1% | 100 | 69 | 230 | 459 |
| 0.5% | 200 | 139 | 460 | 919 |
| 0.1% | 1,000 | 693 | 2,302 | 4,603 |
| 0.01% | 10,000 | 6,932 | 23,025 | 46,050 |

The tool emits `expected_rolls`, `rolls_for_50pct`, `rolls_for_90pct`, `expected_cost` (cost / p) and, when income is known, `expected_minutes` per item. Always quote the 90% figure next to the mean when describing a rare drop; the unluckiest tenth of players is the group that complains or quits `[heuristic: common practice]`.

Time conversion needs income per minute in the roll currency. Pass `--income N`. Without it the script runs the reference player for `--minutes` (default 300) and uses its final income in every currency, so a gacha gets no time columns and no `COLLECTION_TOO_LONG` check only when the reference player earns none of its currency by then; pass `--income` in that case.

## 3. Completing a collection

With unequal odds there is no closed form. The tool computes the expectation as `E = integral from 0 to infinity of (1 - product_i(1 - exp(-p_i * t))) dt`, integrated numerically on a geometric grid (6,000 steps). That is exact for the Poissonized process and within a fraction of a roll of the discrete one `[assumption]`. Percentiles (p10..p90) come from `--trials` sampled completions (default 2,000). When the pool has `pity`, both come from direct simulation instead (at most 300 trials), so pity percentiles are noisier.

Reading the output:

- `completion_rolls.expected` vs `p90`: the gap is the luck spread. Report both.
- `duplicate_share_at_completion = 1 - items / expected_rolls`. In any pool with one item far rarer than the rest, completion is roughly `1/p_min` rolls and nearly every one of them is a duplicate. This is why late collection feels bad: the player has everything but one item and each roll is almost certain to be worthless.
- `distinct_after` gives the expected number of distinct items after 10, 50, 100, 500 and 1,000 rolls. Use it to state what a casual player will actually own.
- `completion_hours_at_reference_income` is compared with target `collection_completion_max_hours` (200 `[assumption]`, override in `profile.targets`).

The completion figures ignore the duplicate mode: merge and convert make duplicates useful but do not reduce the rolls needed. Only pity or a deterministic path shortens completion.

## 4. Pity, duplicates and deterministic alternatives

Decision rules `[heuristic: common practice in gacha design]`:

| Situation | Use | Model as |
|---|---|---|
| Rarest item below 0.1% per roll, or any paid pool | Pity counter | `pity: {threshold, rarity}` |
| Duplicate share above 50% | Give duplicates a use | `duplicates.mode` `merge` or `convert` |
| Several items in the top tier | Pity alone is not enough (it guarantees a tier, not an item) | Token shop: `convert` duplicates to a token currency and sell each top item as an `unlock` priced in tokens |
| Item needed for progression | Do not put it only behind a roll | `unlock` with a currency cost |

Pity as implemented: a per-gacha counter rises on every roll below the pity rarity; when it reaches `threshold - 1` the next roll draws only from items at or above that rarity, in proportion to their weights; any roll at or above the rarity resets it. So the worst case for the tier is exactly `threshold` rolls.

Convert mode: a duplicate is not added to the inventory and pays `convert_amount[rarity]` in `convert_currency`. If that currency is the roll currency and the expected refund per roll is at least the roll cost, the tool raises `DUPLICATE_CONVERT_LOOP` (Critical): rolling with a full collection prints money. Keep the expected refund well under the cost, or convert into a different currency.

## 5. Inventory capacity and equip slots

`inventory.stat` is `income_mult` (default) or `power_mult`; `inventory.target` limits it to one currency or source. The simulator always equips the `equip_slots` (default 3) highest values and combines them:

| `combine` | Team multiplier | Item `value` means | Consequence |
|---|---|---|---|
| `sum` (default) | `1 + sum(values)` | additive bonus (0.3 = +30%) | Each extra slot adds linearly; easiest to keep bounded. |
| `product` | `product(values)` | a full multiplier (1.3 = x1.3) | Slots compound. Values under 1 reduce income. Check stacking against `multiplier_rules.max_total_income_mult`. |
| `max` | `max(1, best value)` | a full multiplier | Only the best item matters; every other item is pure collection. |

Other mechanics to know: `capacity` discards the lowest-value copy when exceeded (`capacity_add` and `equip_slots_add` effects raise the limits); duplicate copies can fill several slots (up to 12 copies of one item are considered), so in `keep` mode the simulated best team is often several copies of the best item. If the real game forbids equipping duplicates, say so as a modeling limitation in the report.

## 6. Dominance and invalidation by new content

- `ITEM_DOMINATES`: the highest distinct `value` in a pool is at least `item_dominance_ratio` (20 `[assumption]`) times the second highest. Everything else in that pool is filler once it drops.
- `COLLECTION_INVALIDATED`: gachas are ordered by cost. If every item with a 20% or higher chance in a dearer pool is at least as strong as the best item of any cheaper pool, the first roll of the new pool retires the whole earlier collection.

Rule for new pools `[heuristic]`: overlap the value ranges (new commons near old rares, not above old legendaries), or give old items a route forward (merge tiers, a conversion), or make the new stat apply somewhere the old one does not. Before shipping a new egg, run `update_impact_analyzer.py` (see `references/live-operations.md`); `UPDATE_INVALIDATES_INVESTMENT` (or the Low `UPDATE_INCOME_STEP` when existing milestones keep their pacing) measures the same problem on simulated veterans.

## 7. Supply and sinks when items trade

`supply_per_1000_rolls` is the mint rate per rarity. Multiply by rolls per player per day from the population simulation (`overall.flows.<currency>.sinks["gacha:<id>"].total` divided by the roll cost and the player count; the checkpoints give `collected`) for a daily supply estimate. The tool does not simulate a market: it reports supply, never prices or demand. For a trading game, list every way an item leaves the economy and check that at least one scales with supply `[heuristic]`:

- merge (each tier consumes `merge_count` copies), conversion to currency or tokens, capacity discards, crafting inputs, a trade tax (`trading.tax_rate` is recorded in the profile but not simulated).
- Limited-time pools stop minting when the event ends (`requires: ["<event id>"]`), which fixes supply; permanent pools inflate supply forever, so their items trend toward worthless.
- Duplication exploits destroy a trading economy faster than any tuning error. Run `exploit_analyzer.py --code` and treat `NO_SESSION_LOCK` and `TRADE_NOT_ATOMIC` as blockers when trading is enabled.

## 8. Finding codes

| Code | Severity | Meaning | Usual fix |
|---|---|---|---|
| `RARITY_NEGATIVE_WEIGHT` | Critical | A pool entry has a negative weight; the pool is skipped | Correct the table |
| `RARITY_EMPTY_POOL` | Critical | All weights are zero | Correct the table |
| `RARITY_ODDS_DO_NOT_SUM` | High | `probability` values do not total 1; real odds differ from stated odds | Make stated and actual odds agree |
| `RARITY_DUPLICATE_ENTRY` | Medium | An item is listed twice in one pool (its chances are summed) | Merge the rows |
| `RARITY_UNOBTAINABLE` | Medium | An item has weight 0 | Give it a weight or remove it |
| `RARITY_ORDER_INVERTED` | Medium | Mean per-item chance of a rarer tier exceeds that of a more common tier | Fix the label or the odds |
| `RARITY_VALUE_INVERTED` | Medium | The best item of a rarer tier is weaker than the best of a more common tier | Raise its value or change the tier |
| `ITEM_DOMINATES` | Medium | See section 6 | Narrow the gap or add comparable items |
| `COLLECTION_INVALIDATED` | Medium | See section 6 | Overlap value ranges |
| `COLLECTION_TOO_LONG` | Medium | Completion exceeds `collection_completion_max_hours` of income | Pity, duplicate protection or a deterministic path |
| `RARE_WITHOUT_PITY` | Medium if paid, else Low | Rarest chance is under `gacha_min_probability_without_pity` (0.1% `[assumption]`) with no pity | Pity, token exchange or direct purchase |
| `DUPLICATES_USELESS` | Low | Mode `keep`, no trading, over 50% duplicates at completion | Merge or convert |
| `INVENTORY_BELOW_COLLECTION` | Low | `capacity` is smaller than the number of distinct items | Raise capacity or add an index that survives deletion |
| `DUPLICATE_CONVERT_LOOP` | Critical | See section 4 | Lower the refund or change its currency |
| `PAID_RANDOM_ODDS_UNDISCLOSED` | Critical | Paid pool with `odds_disclosed` not true | Section 9 |
| `PAID_RANDOM_NOT_REGION_GATED` | High | Paid pool with `region_gated` not true | Section 9 |
| `PAID_ITEM_TRADING_NOT_GATED` | Medium | Trading enabled, paid pool, `trading.paid_item_trading_gated` not true | Section 9 |

`odds_disclosed`, `region_gated` and `paid_item_trading_gated` are claims about the implementation. Set them to true only after reading the code that does it; otherwise leave them unset and list the gap under `meta.unknowns`.

## 9. Paid random items

Platform rules as of 2026-11-30, re-verify; policy detail lives in `references/roblox-commerce.md`. Source for all of the following: https://create.roblox.com/docs/production/monetization/paid-random-items `[documented]`.

- Scope: anything random bought with Robux directly or indirectly (a paid currency, keys, spin tickets), including enhancement, combination and luck-modifier items. A soft-currency egg becomes in scope the moment that currency or a key for it is sold for Robux; mark the gacha `robux_priced: true`.
- Before the player spends, show every outcome with a numerical percentage, totaling 100%. A bare "(i)" icon is not a sufficient trigger for the odds display.
- Update the displayed odds whenever a modifier (luck boost, event bonus) is active.
- Call `PolicyService:GetPolicyInfoForPlayerAsync(player)` on the server. If `ArePaidRandomItemsRestricted` is true, block the purchase or replace it with a non-random offer. Check `IsPaidItemTradingAllowed` before letting a player trade paid items or their outcomes. Roblox does not publish the country list: always use the flags, never a hardcoded list.
- Every outcome must provide some benefit (https://about.roblox.com/community-standards `[documented]`); the same page prohibits simulated and actual gambling. A paid roll that can return nothing is not shippable.

Observed pricing, for orientation only `[observed]`: third-party guides list Pet Simulator 99 exclusive eggs at around 400 R$ with bundle tiers, and Rivals skin cases at around 249 R$ alongside a season pass. These are asking prices taken from guides, not from the live store, and say nothing about sales volume or revenue.

## 10. Worked example

Pool described inline (one egg, 500 coins per roll, probabilities): cat 40% and dog 35% (common, value 0.1), fox 12% and owl 8% (rare, 0.3), dragon 4.5% (epic, 1.0), phoenix 0.5% (legendary, 3.0); `combine: sum`, 3 equip slots, `duplicates.mode: keep`, no trading.

```
$ python scripts/collection_analyzer.py --profile pets.json --income 100
Pet Pool Demo - collectibles
  basic_egg: 6 items, complete in 203 rolls expected (p10 32.3, median 133, p90 448), 97% duplicates
    cat                  common           40%  1 in 2.5      ~12.5m
    dog                  common           35%  1 in 2.86     ~14.3m
    fox                  rare             12%  1 in 8.33     ~41.7m
    owl                  rare              8%  1 in 12.5     ~62.5m
    dragon               epic            4.5%  1 in 22.2     ~1.9h
    phoenix              legendary       0.5%  1 in 200      ~16.7h
Findings: 1 (0 Critical, 0 High, 0 Medium, 1 Low)
  [Low     ] Up to 97% of rolls are duplicates with no use
             at profile:collectibles.duplicates
```

How to read it:

- Completion (203 rolls) is the phoenix (1 in 200) plus three rolls of noise. JSON: phoenix `rolls_for_50pct` 138, `rolls_for_90pct` 459; `distinct_after` is 3.7 items after 10 rolls, 5.4 after 100, 5.9 after 500.
- At 100 coins/minute a roll is 5 minutes of income; completion is 16.9 hours expected and 37 hours at p90 (448 rolls). Under the 200-hour target, so no `COLLECTION_TOO_LONG`.
- 0.5% is above the 0.1% threshold, so `RARE_WITHOUT_PITY` does not fire; lower the phoenix to 0.05% and it does.
- Adding `"pity": {"threshold": 60, "rarity": "legendary"}` and rerunning gives `complete in 55.6 rolls expected (p10 32.9, median 60, p90 60), 89% duplicates`: the p90 falls from 448 to 60 rolls and the luck spread nearly disappears. The duplicate share is still 89%, so pair pity with merge or convert.
- If this egg were sold for Robux (`robux_priced: true`) with nothing else changed, the run would add `PAID_RANDOM_ODDS_UNDISCLOSED` (Critical) and `PAID_RANDOM_NOT_REGION_GATED` (High).
