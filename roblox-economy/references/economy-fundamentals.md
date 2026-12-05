# Economy fundamentals

Open this when you are building or reviewing an `economy_profile.json`, deciding whether a currency should exist, or interpreting `inflation_analyzer.py` output.

Evidence labels: `[documented]` official platform docs, `[published]` a named source, `[heuristic]` rule of thumb, `[assumption]` this skill's own modeling choice. Statements about what a script does were read from `scripts/econlib/` and are `[assumption]` in the sense that they are the skill's model, not facts about your game.

## Contents

1. Vocabulary: sources, sinks, converters, stocks
2. Currency kinds and the "new currency" test
3. Marginal utility and opportunity cost
4. Purchasing power, and why a growing balance is not inflation
5. Fixed-price vs player-driven economies
6. Wealth concentration (Gini)
7. Resource allocation and player choice
8. How to model X in the profile

## 1. Vocabulary: sources, sinks, converters, stocks

| Term | Meaning | Profile section |
|---|---|---|
| Source (faucet) | Creates currency from nothing | `sources[]`, plus `prestige[].grants`, `levels.rewards`, `events[].grants`, duplicate conversion |
| Sink (drain) | Destroys currency | anything with a `cost`: `upgrades[]`, `unlocks[]`, `prestige[]`, `sinks[]`, `collectibles.gachas[]` |
| Converter | Destroys one resource to create another | `conversions[]`; a prestige is a converter (soft currency in, prestige currency out) |
| Trader | Moves resources between owners without creating or destroying any | `trading` |
| Stock (pool) | An amount held at a point in time | a currency balance, an inventory |

- Sources, drains, converters and traders are the node types of the Machinations notation. [published, from memory - not re-verified: Adams & Dormans, "Game Mechanics: Advanced Game Design", 2012]
- "Faucets and sinks" is the same idea in MMO economics. [published, from memory - not re-verified: Castronova, "Virtual Worlds: A First-Hand Account of Market and Society on the Cyberian Frontier", CESifo WP 618, 2001; CCP publishes faucet and sink totals in its EVE Online Monthly Economic Reports (existence of the reports verified)]
- Roblox's own guidance treats sinks as the tool for removing surplus currency. [documented: https://create.roblox.com/docs/production/game-design/balance-virtual-economies]
- Flows have units of currency per minute; stocks have units of currency. Never compare a stock with a flow directly: divide them (stock / flow = minutes) first. [assumption]
- The profile's time unit is minutes and every rate is per minute of play (`schemas/economy_profile.json`). Convert per-second or per-click values before writing them. [assumption]
- `conversions[]` is used only for static source/sink maps and the exploit check for profitable conversion loops; `engine.py` never executes a conversion, so simulated players do not exchange currencies. [assumption]

## 2. Currency kinds and the "new currency" test

`currencies[].kind` accepts `soft`, `premium`, `prestige`, `event`, `xp`, `token`.

| Kind | Job | How the tools treat it |
|---|---|---|
| `soft` | Main earn-and-spend loop | The first `soft` currency is the primary currency: purchasing power, timelines and `spend_share` are measured in it |
| `premium` | Scarce, often also sold for Robux | Exempt from `CURRENCY_REDUNDANT` |
| `prestige` | Survives a reset; pays for permanent upgrades | No special handling; survives because it is not listed in `prestige[].resets.currencies` |
| `event` | Earned and spent inside a limited window | No special handling; gate its sources with `requires: ["<event id>"]` |
| `xp` | Drives `levels`; usually never spent | Skipped by every currency-usefulness and inflation check |
| `token` | Anything else (tickets, keys) | No special handling |

Rows above are `[assumption]` (read from `engine.py` and `flows.py`).

**The test.** Before adding a currency, answer: *what job does it do that no existing currency can?* Accept it only if at least one of these is true. `[heuristic: common practice, formalized by this skill]`

1. **Different reset scope.** It must survive (or be wiped by) a reset that the existing currency does not: prestige currency, per-run currency (`scope: "session"`).
2. **Different earning behavior you need to pace separately.** Its income must not scale with the main multiplier stack; if it did, late-game income would trivialize its prices.
3. **Isolation.** A time-limited source must not leak into the permanent economy. Roblox recommends separate event currencies for this reason. [documented: https://create.roblox.com/docs/production/game-design/balance-virtual-economies]
4. **Different acquisition channel.** It is sold for Robux or granted by a system with its own rules (daily streak, trading).

Reject it when:

- It has one source and one sink. That is a reward with an extra step. Detector: `CURRENCY_REDUNDANT` (at most one static source, exactly one static sink, more than one currency in the profile). [assumption]
- It is earned but nothing is priced in it: `DEAD_CURRENCY`. Sinks exist but under 2% of what is earned is spent: `CURRENCY_BARELY_USED` (`dead_currency_spend_ratio`, a `[heuristic]` default in `templates/targets.json`, overridable).
- It is priced but nothing grants it: `CURRENCY_NO_SOURCE`.

## 3. Marginal utility and opportunity cost

- **Marginal utility** in a progression game is the relative income (or power) gain from the next unit bought. It normally falls as you own more of the same thing. [assumption: this is how `engine.py` `gain()` defines the value of a purchase]
- Worked numbers from `examples/healthy_incremental` (reference run, 600 minutes): the first `drone_bay` level raises total income by 27.1%, the sixth by 7.1%, although each adds the same +60 coins/min. Same absolute effect, falling marginal utility.
- **Opportunity cost** is what the same currency would have earned in its best alternative use. The tool reports it as `upgrades[].opportunity_cost_minutes` = this upgrade's `next_payback` minus the best `next_payback` available at the end of the run. In the example, the next `refinery_tuning` level shows 63 minutes: its payback is 190 minutes against 127 minutes for the best option (`reactor_coolant`). [assumption]
- Opportunity cost exists only inside one currency. Two upgrades priced in different currencies do not compete for the same budget, so do not present one as "worse" than the other on payback alone. (The simulator gives each currency its own budget and compares payback only among primary-currency upgrades; `opportunity_cost_minutes` still ranks all currencies together.) [assumption]

## 4. Purchasing power, and why a growing balance is not inflation

Measure purchasing power as time:

```
purchasing power (minutes) = balance / income per minute
time price of an item      = cost / income per minute
```

- In a fixed-price economy the shop never raises prices, so a balance of 1e12 where income is 1e10 per minute is the same economic situation as a balance of 100 where income is 1 per minute: 100 minutes of income held. Reporting "balances grew 1e10 times" as inflation is wrong. [assumption: stated in `flows.py`, lines 3-7]
- What matters is whether the time price of the next purchase stays inside the allowed wait, and whether unspent balance piles up. [assumption]
- Example (same run): final balance 910B coins, final income 111B/min, so `final_purchasing_power_minutes` = 8.2. The player is saving for the second rebirth (2T), which is a normal state, not surplus.

Where the tools report it:

| Field | Script | Meaning |
|---|---|---|
| `measurements.final_purchasing_power_minutes` | `progression_simulator.py` | balance / income for the reference player at the horizon |
| `purchasing_power[].balance_in_minutes_of_income_p50` / `_p90` | `inflation_analyzer.py` | same, across simulated players, per checkpoint |
| `purchasing_power[].next_purchase_wait_p50` | `inflation_analyzer.py` | time price of the nearest purchase |
| `currencies.<id>.sink_source_ratio` | `inflation_analyzer.py` | total spent / total earned |

Findings in a fixed-price economy (`flows.py`; thresholds from `templates/targets.json` are `[heuristic]` defaults the user can override):

| Code | Fires when |
|---|---|
| `INSUFFICIENT_SINKS` | At the last checkpoint `sink_source_ratio` < `sink_source_ratio_min` (0.5) **and** the median player holds more than `idle_balance_saturation_minutes` (120) of income. Never from balance size alone |
| `LATE_GAME_SATURATION` | 25% or more of simulated players have nothing left to buy (fixed in code, not a target) |
| `CURRENCY_SHORTAGE` | Median next-purchase wait > 3x the allowed wait while almost everything earned is already spent |
| `POPULATION_STALLED` | 25% or more of players need a currency they have no income in |
| `CAP_WASTE` | More than 20% of earned currency is discarded at `currencies[].cap` (fixed in code) |

## 5. Fixed-price vs player-driven economies

The switch is `trading.enabled`. `inflation_analyzer.py` reports `economy_type` accordingly. [assumption]

| Question | Fixed-price (no trading) | Player-driven (trading on) |
|---|---|---|
| Who sets prices | The game's config | Other players |
| Can prices rise from surplus currency | No | Yes: more currency chasing the same items raises what sellers ask. This is real inflation [published, from memory - not re-verified: Castronova 2001] |
| Main analysis | Time price of the next purchase; saturation | Net creation: total in vs total out per tradable currency; item supply |
| Does one player's surplus affect others | No | Yes |
| Key findings | `INSUFFICIENT_SINKS`, `LATE_GAME_SATURATION` | `TRADABLE_CURRENCY_INFLATION`, `ITEM_SUPPLY_UNBOUNDED`, `TRADING_NO_FRICTION`, `WEALTH_CONCENTRATION` |

- `TRADABLE_CURRENCY_INFLATION` fires when a tradable currency's `sink_source_ratio` is below `sink_source_ratio_max` - 0.2 (0.795 with the default; `[heuristic]`, overridable). A currency counts as tradable when `trading.currencies_tradable` is true or its own `tradable` flag is set. [assumption]
- `ITEM_SUPPLY_UNBOUNDED` fires when tradable collectibles exist and `collectibles.duplicates.mode` is `keep`: nothing ever removes an item, so supply only grows. [assumption]
- `TRADING_NO_FRICTION` fires when `trading.tax_rate` is missing or zero. A trade fee is a sink that scales with trade volume. [heuristic: common practice]
- The simulator does not model a market: no order book, no price discovery, no player-to-player transfers. For a trading game the tools tell you whether supply is growing faster than removal, not what prices will be. Say this when reporting. [assumption]
- When estimating the effect of a new reward or drop on such an economy, use expected value (probability x amount x frequency) as Roblox describes. [documented: https://create.roblox.com/docs/production/game-design/balance-virtual-economies]

## 6. Wealth concentration (Gini)

- Gini is 0 when every player holds the same amount and approaches 1 when one player holds everything. `stats.gini` computes it over simulated players' balances; see `currencies.<id>.final_gini` and `by_checkpoint[].gini` / `top10_share`. [assumption]
- **When it matters:** only when wealth can be used against other players, that is tradable currencies or items, or competitive power bought with currency. `WEALTH_CONCENTRATION` fires only for tradable currencies with Gini above 0.8 (fixed in code). [assumption]
- **When to ignore it:** in a single-player fixed-price economy a high Gini mostly restates that some archetypes play 10x longer than others. Do not report it as a problem there. [assumption]
- The value depends on the archetype mix in `templates/default_player_profiles.json`, which is itself labeled as assumed, so mark any Gini statement "hypothetical" unless the archetypes were fitted to real analytics. [assumption]

## 7. Resource allocation and player choice

A purchase is a decision only if the alternatives are close in value. Check these fields from `progression_simulator.py` (thresholds are `[heuristic]` defaults in `templates/targets.json`, overridable):

| Symptom | Field | Finding |
|---|---|---|
| One upgrade is always the answer | `upgrades[].choice_share` or `purchase_share` >= `dominant_choice_share` (0.8) over at least `dominant_min_decisions` (25) decisions or purchases | `DOMINANT_STRATEGY` |
| An upgrade is never the answer | payback > `pointless_payback_ratio` (12) x the typical payback (primary-currency upgrades only) | `UPGRADE_NEVER_OPTIMAL`, `UPGRADE_OVERPRICED` |
| One exclusive path beats the other | final income ratio >= `path_dominance_ratio` (1.5) | `PATH_DOMINANT` |
| No real choice exists | every decision has `alternatives` = 1 | no finding; read `decisions[].alternatives` |

In the example no upgrade exceeds a 26% `choice_share`, so the reference player rotates among several options.

## 8. How to model X in the profile

All rows are `[assumption]`: they describe how this skill's schema and engine represent the mechanic.

| Roblox mechanic | Profile fields | Notes |
|---|---|---|
| `leaderstats` currency | `currencies[]`: `id`, `kind`, `start`, `cap` | Record the instance or module in `source_ref`. Set `cap` only if code enforces one |
| Clicking / mining / fighting income | `sources[]` with `kind: "active"`, `rate` per minute | Scaled by player efficiency and AFK share in population runs |
| Droppers, generators, pets that earn while idle | `sources[]` with `kind: "passive"`, often `rate: 0`, plus an upgrade with `income_add` targeting the source id | Not scaled by efficiency |
| Multiplier upgrades | `upgrades[].effects[]`: `stat: "income_mult"`, `target` = `*`, a currency id or a source id; `value` = total multiplier at level n | Same `group` adds (1 + sum of bonuses); different groups multiply |
| Rebirths | `prestige[]`: `cost` (n = rebirths so far), `resets`, `effects` (value at rebirth count), `grants`, `max_count` | `resets.upgrades: "all"` means every upgrade priced in a reset currency |
| Pets with multipliers | `collectibles.items[]` (`value`), `collectibles.gachas[]` (`pool`, `cost`, `pity`), `collectibles.inventory` (`equip_slots`, `combine`, `stat`, `target`) | `combine: "sum"` gives 1 + sum of equipped values; best items auto-equip |
| Pet merging / duplicate refunds | `collectibles.duplicates`: `mode` `keep`, `merge` or `convert` | `merge` is an item sink; `convert` is a currency source |
| Daily rewards | `sources[]` with `kind: "daily"`, `amount` curve (n = streak day, 0-based), `cycle`, `streak_resets` | Claimed at the first session of each day |
| Offline earnings | `offline`: `enabled`, `efficiency`, `cap_minutes`, `sources`, `time_source`; upgrades with `offline_mult`, `offline_cap_add` | See `incremental-economies.md` |
| Quests | One-off: `sources[]` `kind: "once"` with `requires`. Per-visit: `kind: "per_session"`. Repeatable: fold the average payout per minute into an `active` source | There is no quest object; state the averaging in `meta.assumptions` |
| XP and levels | A currency with `kind: "xp"`, plus `levels`: `currency`, `requirement`, `rewards` | Source `rate` curves take n = player level; gate with `requires: ["level:10"]` |
| Areas / zones / stages | `unlocks[]` with `kind: "area"`, `cost`, `order`, `requires` | Non-optional unlocks are the main path; `order` drives skip and out-of-order checks |
| Cosmetics and side purchases | `unlocks[]` with `optional: true` and `desire`, or `sinks[]` with `kind: "optional"` | Bought only when cost <= `desire` x balance |
| Upkeep, rent, fuel | `sinks[]` with `kind: "recurring"`, `cost_per_minute` | Subtracted from income while playing |
| Game pass multipliers, boosts, currency packs | `products[]` in the profile or a separate catalog (`schemas/monetization_catalog.json`): `effects`, `grants`, `duration_minutes` | The reference player never buys products; only archetypes with spending rules do |
| Limited-time events | `events[]`: `start_day`, `duration_days`, `effects`, `grants`; other objects `require` the event id | `progression_simulator.py` ignores events; population runs apply them by day |
| Trading | `trading.enabled`, `trading.tax_rate`, `currencies[].tradable`, `collectibles.items[].tradable` | Switches the inflation analysis to player-driven |
| Global multiplier cap | `multiplier_rules.max_total_income_mult` | Clamps the per-source multiplier product |

After writing or editing a profile, run `python scripts/validate_profile.py --profile <file>` (exit code 0 valid, 2 invalid) before any simulator. Record anything you could not trace to code in `meta.unknowns` and anything you averaged or guessed in `meta.assumptions`.
