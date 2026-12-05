# Live operations

Read this when planning or reviewing an event, a temporary multiplier, limited-time content, a content release, a balance patch, a migration or a reset. Tool: `scripts/update_impact_analyzer.py` (logic in `scripts/econlib/update.py`); events are simulated by `scripts/econlib/engine.py`.

Labels: `[documented]`, `[published]`, `[heuristic]`, `[assumption]`, `[observed]` as defined in SKILL.md. Unlabeled sentences describe what the code does. Platform rules are as of 2026-11-30, re-verify; detail in `references/roblox-commerce.md`.

## Contents

1. Kinds of live operation and how to model each
2. Modeling an event in `profile.events`
3. Running the event analysis
4. Reading the output
5. Safeguards checklist
6. Update finding codes
7. Destructive migrations and resets
8. Events without punitive fear of missing out
9. Instrumenting sources and sinks

## 1. Kinds of live operation and how to model each

| Operation | Model as | Analyze with |
|---|---|---|
| Weekend 2x, admin-triggered boost | `events[]` entry with an `income_mult` (or `luck_mult`) effect | `--after P.json --strip-events` |
| Seasonal event with its own currency and shop | Event + a currency of `kind: "event"` + sources, unlocks and sinks that `require` the event id | `--strip-events`, then `player_simulator.py` for the event currency's flows |
| Limited-time collectible / egg | Gacha (or unlock) with `requires: ["<event id>"]` | `--strip-events` plus `collection_analyzer.py` |
| Login gift, compensation, milestone payout | Event `grants` | `--strip-events` |
| Community milestone (server-wide goal) | The reward it unlocks, as an event starting on the day you expect the goal to be met `[assumption]`; run early and late dates | `--strip-events`, two runs |
| Content release (new area, upgrades, pool) | A second profile file with the additions | `--before current.json --after proposed.json` |
| Balance patch, price change, removal | A second profile and/or catalog | `--before/--after`, `--catalog-before/--catalog-after` |

An admin command that grants currency or starts a boost is an event the profile cannot see unless you add it. Ask the user which admin tools exist and how often they are used; an unlogged "2x for everyone" every weekend is part of the real economy.

## 2. Modeling an event in `profile.events`

```json
"events": [{
  "id": "harvest_fest", "name": "Harvest Festival", "start_day": 14, "duration_days": 3,
  "effects": [{"stat": "income_mult", "target": "coins", "value": 2, "group": "temporary"}],
  "grants":  [{"currency": "coins", "minutes_of_income": 30}]
}]
```

- Active window: `start_day <= day < start_day + duration_days`, on each player's own day counter (day 0 = that player's first day; for veterans in `update_impact_analyzer.py`, day 0 = the update day).
- `effects`: applied while the event is active, with the same `stat`, `target`, `value` and `group` semantics as upgrade effects. Same `group` adds, different or missing groups multiply. Put every temporary multiplier, paid or event, in one shared group.
- `grants`: claimed once per player, at the start of their first session during the event. `minutes_of_income` uses that player's income rate at that moment; `amount` is fixed.
- Gating: while active, the event id counts as owned. Anything with `requires: ["harvest_fest"]` is available only then:
  - a source earns only during the event (event currency drops);
  - a gacha can be rolled only during the event (limited-time collectibles; items already rolled are kept);
  - an unlock or upgrade can be bought only during the event, and stays owned afterward. If it carries an `income_mult` or `power_*` effect, that effect is permanent: this is the usual origin of `EVENT_PERMANENT_BOOST`.
- An event currency is not expired by the simulator. Leftover balances stay; decide what the real game does (convert, carry to next year, delete with notice) and write it in `meta.assumptions`.
- Event grants and effects are ignored by the reference-player analyzers (`progression_simulator.py`, `monetization_analyzer.py`), which run with events off. Only population runs see events.

## 3. Running the event analysis

```
python scripts/update_impact_analyzer.py --after P.json --strip-events --veteran-days 14 --days 21 --out event.json
```

`--strip-events` uses the same profile without its `events` as the "before" version. The tool then runs four populations with identical archetypes and seeds: new players on each version for `--days`, and veterans who play the before-version for `--veteran-days` and then continue on each version for `--days`.

Timing rules that decide whether the result means anything:

- For both groups `start_day` counts from day 0 of the `--days` window: a new player's first day, and the update day for veterans (who have already played `--veteran-days` days on the before-version). An event starting at or after `--days` is seen by neither group.
- `EVENT_PERMANENT_BOOST` is evaluated only if every event's end day (`start_day + duration_days`) is at most `--days`. Otherwise the output carries a note and the check is skipped.
- Recipe: set `--days` to at least `start_day + duration_days + 3`, because income is compared over the last 3 simulated days. For a 3-day event with `start_day: 14`: `--days 21`. Veterans then meet the event two weeks after the update; new players meet it two weeks into their life.
- To study players who join during an event, make a second run with `start_day: 0`, `--days 10`; veterans then meet the event on the update day.
- Defaults are 300 players; runtime is four population runs (about 30-60 s for a deep incremental profile at 200-300 players `[assumption: one timing from the skill's development machine]`).

## 4. Reading the output

Under `events` in the JSON:

- `extra_currency_per_player.new_players` / `.veterans`: total primary-currency income per player over the run with the event, minus the same without it. This is the injection. Convert it to time before judging it: divide by the group's median income per minute at the end (`new_players.end.income_p50_before`, `veterans.end.income_p50_before`) to get "minutes of normal income added per player". Only the primary soft currency is reported; for an event currency, read `overall.flows.<currency>` from `player_simulator.py`.
- `post_event_income_ratio_new_players` / `_veterans`: a paired comparison. Each simulated player exists in both runs with the same random stream; the figure is the median, over players whose outcome changed at all, of that player's average income over the last 3 simulated days (`recent_rate`) with the event divided by without it. `new_players.end.affected_share` / `veterans.end.affected_share` say what fraction of players that is (players who were not online during the event are identical twins and are left out). 1.0 means the event left no trace. 2.0 or more after all events have ended raises `EVENT_PERMANENT_BOOST` (High at 4.0 or more) `[assumption]`.

In an exponential economy a purely temporary multiplier still leaves a head start, because the extra currency was reinvested. A ratio that decays toward 1 as `--days` grows is a head start; a ratio that stays flat or grows is a permanent effect. Run two horizons before recommending a fix. Example from test runs on `examples/healthy_incremental/event_weekend.json` (2-day 2x coin event on days 5-6 plus a 25-gem grant, `--veteran-days 14 --days 21`): with 300 players, about 65% of players were touched by the event; among them new players earned 1.48x their no-event twins fourteen days after it ended (no finding) and veterans 1.03x. With 150 players the same run gave 2.43x (`EVENT_PERMANENT_BOOST`, Medium) and 1.11x. Even paired, the ratio moves with where players sit in their rebirth cycle, so rerun with more players and another seed, and a longer `--days`, before calling an effect permanent.

Also read: `new_players.milestones` (median time to each milestone, before -> after, with `before_reached` / `after_reached`), `veterans.end` (`income_ratio`, `next_wait_*`, `idle_minutes_*`, `sink_source_*`), `winners_losers` (income ratio per archetype) and `requires_approval`.

## 5. Safeguards checklist

Check each before recommending that an event ships. "Tool" names the detector; "read code" means the profile cannot show it.

| Risk | Check |
|---|---|
| Permanent damage (income or power that outlasts the event) | `EVENT_PERMANENT_BOOST`, `UPDATE_INVALIDATES_INVESTMENT`; inspect every event-gated unlock for `income_mult` / `power_*` effects |
| Item oversupply | `collection_analyzer.py` `supply_per_1000_rolls` for the event pool times simulated rolls per player; in trading games compare with the supply of existing top-tier items |
| Unbounded multiplier stacking | `exploit_analyzer.py --profile P.json` (also part of `economy_simulator.py`): `MULTIPLIER_STACKING_UNBOUNDED` (High) fires when three or more paid or event `income_mult` effects combine to 20x or more and `multiplier_rules.max_total_income_mult` is not set `[assumption]`. `PAID_MULTIPLIER_STACKING` covers paid products alone (`references/monetization-design.md`). Fix: one additive `group` for all temporary multipliers, or set the cap in the profile and enforce the same cap in server code |
| Repeated claims | The simulator grants once per player by construction; the real game must store the claim in saved data and check it on the server. `exploit_analyzer.py --code src/`: `REWARD_CLAIM_REPEATABLE`, `REMOTE_NO_RATE_LIMIT` |
| Event duplication (items or currency duplicated through trading or rollback during the event) | `exploit_analyzer.py --code`: `NO_SESSION_LOCK`, `TRADE_NOT_ATOMIC`, `SAVE_NO_BINDTOCLOSE`. Limited items are the most valuable duplication target in the game |
| Permanent progression skips | `UPDATE_PROGRESSION_SKIP`; grants sized with `minutes_of_income` rather than fixed amounts so late-game sizing does not flood early players |
| Client clock abuse of event windows | Read code: the event window and any timer must use server time |
| Paid random items in the event | `references/collection-economies.md` section 9; displayed odds must be updated while an event luck modifier is active `[documented]` (https://create.roblox.com/docs/production/monetization/paid-random-items; as of 2026-11-30, re-verify) |

## 6. Update finding codes

All are category `update_sustainability`. Simulation-based codes have status `hypothetical`: they describe simulated players under archetype assumptions.

| Code | Severity | Meaning | Required action | Human approval |
|---|---|---|---|---|
| `DESTRUCTIVE_MIGRATION` | Critical | Simulated veterans lose something they own (currency removed or capped, owned item or upgrade removed, level clamped) | Migration plan: convert, refund or grandfather | Yes |
| `CONTENT_REMOVED` | Critical for products, else High | A currency, upgrade, unlock, collectible, product or prestige is removed; no simulated veteran owned it, real players may | Query live data for owners first | Yes |
| `PURCHASED_BENEFIT_CHANGED` | Critical | `effects`, `grants` or `unlocks` of a paid product change | If weaker: make-good for existing buyers | Yes |
| `LIVE_PRICE_CHANGE` | Medium | `price_robux` changes | Authorization; consider recent buyers | Yes |
| `LEVEL_CAP_LOWERED` | High | `max_level` / `max_count` lowered or newly imposed | Grandfather or compensate levels above the cap | Yes |
| `CURRENCY_CAP_CHANGED` | High | A currency cap is lowered or newly added | Grandfather balances above a new cap | Yes |
| `UPDATE_PROGRESSION_SKIP` | Medium; High if under 0.2x | New-player milestones arrive in under half the time | Reduce new rewards or gate them later | No |
| `UPDATE_SLOWS_PROGRESSION` | Medium | Milestones take over 1.5x as long | Confirm it is intended; announce it | No |
| `UPDATE_BLOCKS_CONTENT` | High | A milestone reached by over 20% of players is now reached by under half as many | Find the new gate; fix | No |
| `UPDATE_INVALIDATES_INVESTMENT` | Medium; High at 10x | Veterans' median income is 3x or more the same players' on the current version and `UPDATE_PROGRESSION_SKIP` also fires | Scale new content off existing progress (multiply, do not replace) or cut new rates | No |
| `UPDATE_INCOME_STEP` | Low | Veterans' median income is 3x or more but no existing milestone is skipped (a normal new top tier) | Resize fixed currency packs and event rewards for the new income | No |
| `UPDATE_NERFS_VETERANS` | High | Veterans earn 33% or more less | Reconsider, or compensate and explain | No |
| `UPDATE_INFLATION_RISK` | Medium | Veterans' unspent balance (in minutes of income) more than doubles, exceeds `idle_balance_saturation_minutes` (120) and the spent/earned ratio falls | Add sinks sized for veteran income | No |
| `UPDATE_UNEVEN_IMPACT` | Medium | One archetype's veteran income falls (ratio under 0.8) while another's rises (over 1.25) | Check that the losing group is not the majority | No |
| `UPDATE_DEVALUES_PRODUCT` | Medium | A fixed-amount currency pack is worth under half as many minutes of veteran income | Resize or switch to `minutes_of_income` | No (the resulting product change needs it) |
| `EVENT_PERMANENT_BOOST` | Medium; High at 4x | Section 4 | Make rewards cosmetic, time-limited or small | No |
| "Introduced by the update: ..." | as original | Any progression, flow or pricing finding present after and absent before, with its original code | See the reference for that code | No |

The six "Yes" rows are collected in `requires_approval` and printed under `REQUIRES EXPLICIT APPROVAL`. For these the agent must stop, show the user the finding and the affected share of players, and obtain an explicit yes before writing code or changing configuration. "No" rows still need the user's design decision; they do not take anything away from existing players. `resolved_findings` lists what the update fixes.

## 7. Destructive migrations and resets

- What the simulated migration does: balances above a new cap are clamped; a removed currency's balance is lost; upgrade levels above a new maximum are clamped; removed upgrades, unlocks and collectibles are dropped. Each loss is counted per kind and id in `veterans.migration_losses` with the share of veterans affected.
- Simulated veterans are a 14-day cohort by default. Long-time real players own more. Raise `--veteran-days`, and treat `CONTENT_REMOVED` as "ask for live ownership data", never as "nobody owns it".
- Order of preference `[heuristic: common live-ops practice]`: grandfather (existing owners keep it) > convert to something of at least equal value > refund the currency spent > remove with compensation and notice. A removal with nothing given back is not an option this skill recommends.
- Paid products: never weaken or remove a purchased benefit without a make-good. Game passes are one-time purchases `[documented]` (https://create.roblox.com/docs/production/earn-on-roblox; as of 2026-11-30, re-verify); the buyer paid for a permanent benefit.
- Full resets (wipes, forced prestige, season resets of earned progress): model as an `--after` profile, expect `DESTRUCTIVE_MIGRATION`, and require approval. Prefer an opt-in prestige with a reward, or a seasonal ladder that resets rank but not owned content.
- Data safety: migrate in a development place first, keep the old fields until the new ones are verified, make the migration idempotent, and version the saved data. The skill's tools are read-only and do not perform any of this.

## 8. Events without punitive fear of missing out

Design rules `[heuristic: this skill's position; no Roblox rule requires them]`:

- Missing the event must not leave a player permanently weaker. Exclusive rewards are cosmetic, titles or collectibles with value 0; anything with gameplay effect returns later or has a permanent, slower route.
- Size the goal for a casual schedule. Check the event unlock's `reached_share` for `engaged_casual` and `new_casual` in `player_simulator.py`; if only `optimizer` finishes, the event is a chore for everyone else.
- No daily-streak requirement that one missed day voids. If a streak exists, set `streak_resets: false` or add catch-up.
- Announce start and end dates and keep them. A timer that resets or a "last chance" that returns next week is false scarcity: this skill treats it as covered by Roblox's rule against misleading content used to drive monetization `[documented]` (https://about.roblox.com/community-standards; as of 2026-11-30, re-verify) and as an ethics issue `[assumption]`; no explicit Roblox rule on fake timers was found. Mark such offers `limited_time.genuine: false` in the catalog so `FAKE_SCARCITY` fires.
- Do not pair a hard deadline with a paid skip for the grind you sized. If the event sells acceleration, state the free time to finish and keep it inside the event window for a casual schedule.
- Leave gaps between events. Back-to-back multipliers become the baseline; then normal weeks feel like a nerf (`UPDATE_SLOWS_PROGRESSION` in reverse) and the next event has to be bigger.

## 9. Instrumenting sources and sinks

The next audit is only as good as the measured data it can use. Ask the user to log every currency change, as of 2026-11-30, re-verify (https://create.roblox.com/docs/production/analytics/analytics-dashboard `[documented]`; detail in `references/roblox-commerce.md`):

- `AnalyticsService:LogEconomyEvent` with `Enum.AnalyticsEconomyFlowType.Source` or `.Sink` and a transaction type: `IAP`, `TimedReward`, `Onboarding`, `Shop`, `Gameplay` or `ContextualPurchase`. Read the current API page for the full argument list before writing the call; do not write it from memory.
- Call it on the server at the same place the balance changes, so logged flow and real flow cannot diverge.
- The economy dashboards then show sources and sinks by category and the average wallet balance for payers and non-payers.

Mapping to this skill `[assumption]`: log event grants and event sources so that the event can be identified in the data (whatever labeling the current API offers), so the post-event review can compare measured injection with `extra_currency_per_player`. Compare the measured sink/source ratio with `sink_source_ratio`, and measured wallet balances with the simulated balance percentiles, remembering that the dashboard shows an average over a mixed-age live population while the simulation is a single cohort (`references/player-segmentation.md` section 8). After the event, replace the assumptions in the profile with the measured rates and rerun.
