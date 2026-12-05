# Monetization design

Read this when designing, reviewing or repricing Robux products. Tools: `scripts/pricing_analyzer.py` (catalog only, or with a profile) and `scripts/monetization_analyzer.py` (needs a profile; includes the pricing pass). Logic: `scripts/econlib/monetize.py`. Catalog format: `schemas/monetization_catalog.json`.

Labels: `[documented]`, `[published]`, `[heuristic]`, `[assumption]`, `[observed]` as defined in SKILL.md. Unlabeled sentences describe what the code does. Platform rules and rates are as of 2026-11-30, re-verify; `references/roblox-commerce.md` is the single home for platform numbers and policy detail, and `templates/platform_rates.json` holds the values the scripts use.

## Contents

1. Start from the value proposition
2. Product types and when each fits
3. Per-product documentation checklist
4. Price tiers and ladders
5. Bundle and pack value
6. Cannibalization and stacking
7. Finding codes
8. Practices this skill will not recommend
9. Comparing with competitor catalogs

## 1. Start from the value proposition

Before proposing any product, write one sentence: "Players come back to this game for ___." Then, for each product, one sentence: "This makes ___ better for a player who already enjoys it." If the second sentence only works as "this removes ___ that we put there", the product is selling relief from the design, and the fix belongs in the free game (`MONETIZED_FRICTION`).

Order of work `[heuristic: this skill's process]`:

1. Run `progression_simulator.py` and fix cliffs and excessive waits first. A catalog designed on top of a broken free curve inherits its problems.
2. List what players already value (speed, expression, convenience, breadth, status), then choose product types from section 2.
3. Write the catalog with `price_source: "proposed"` and every checklist field (section 3).
4. Run `monetization_analyzer.py --profile P.json --catalog C.json`; resolve Critical and High findings; rerun.
5. Only then estimate revenue, with `revenue_projector.py forecast` and inputs the user supplies or approves. Simulated Robux totals are not a forecast (`references/player-segmentation.md`).

## 2. Product types and when each fits

Mechanisms as of 2026-11-30, re-verify, detail in `references/roblox-commerce.md`: game passes are one-time and developer products are repeatable `[documented]` (https://create.roblox.com/docs/production/earn-on-roblox); subscriptions recur and are checked with `GetUserSubscriptionStatusAsync` on the server `[documented]`.

| Product | Catalog `type` / `category` | Fits when | Watch for |
|---|---|---|---|
| Permanent perk game pass | `gamepass` / `multiplier`, `vip`, `convenience` | The benefit is permanent and understood in one line | `PAY_TO_PROGRESS_STRONG`, stacking |
| Repeatable developer product | `developer_product`, `repeatable: true` / `currency_pack`, `boost` | The benefit is consumed; the player may want it again | `PACK_VALUE_DECAYS`; grant only in `ProcessReceipt` |
| Cosmetics | `gamepass` or `developer_product` / `cosmetic` | Any genre; the only safe primary product in competitive games | No gameplay effect, including visibility |
| Starter bundle | `gamepass` / `starter_bundle` with `bundle_of` or `grants` | New players need an obvious, cheap first purchase | Must be a real saving (`BUNDLE_NO_SAVING`) |
| Character / content unlock | `gamepass` / `character_unlock`, `content_unlock` with `unlocks` | The content is also earnable and the product is a shortcut | `free_alternative`; fairness codes in `references/competitive-economies.md` |
| Save slots | `gamepass` / `slot` | Players replay with different builds | Slot 1 must be complete on its own |
| Loadouts | `gamepass` / `loadout` | Build variety matters | Indirect competitive impact if switchable mid-match |
| Convenience | `gamepass` / `convenience` (auto-collect, bigger backpack, teleport) | Removes repetition the player has already mastered | If the repetition is the wait you tuned, it is monetized friction |
| Multipliers | `gamepass` / `multiplier` with `income_mult` effect | Incremental and tycoon games | One additive `group` for all paid multipliers; cap the total |
| Timed boost | `developer_product` / `boost` with `duration_minutes` | Short sessions, events | Duration counts play minutes in the simulator |
| Subscription | `subscription` / `vip`, `season_pass` | The game ships content on a regular cadence | Benefits end when it lapses; price must sit on a listed tier (`SUBSCRIPTION_PRICE_TIER`) |
| Private servers | `private_server` / `other` | Social, roleplay, trading or grinding with friends | No economy advantage inside the server (private-server farming is an exploit route) |
| Seasonal content | `gamepass` or `developer_product` / `season_pass`, `cosmetic`, with `limited_time` | Real, dated seasons | `limited_time.genuine` must be true; see `references/live-operations.md` |
| Random item | any / `random_item`, or a product with `gacha` | Collection games, with full disclosure | `references/collection-economies.md` section 9 |

Further platform facts to respect, all `[documented]`, as of 2026-11-30, re-verify, detail in `references/roblox-commerce.md`: check pass ownership on the server; pass free trials begin 2 Dec 2026 and the purchase-finished event fires on trial start, so check `Owned` from `GetPassOwnershipAsync` before any permanent grant; regional pricing is on by default for passes and opt-in for developer products, so never hardcode a price in UI; rewarded video ads must grant a non-random developer product through `ProcessReceipt` and cannot gate progress.

## 3. Per-product documentation checklist

The skill requires all eleven items for every product in a deliverable. Fill the catalog fields; the tool supplies the rest in `products[]` of the `monetization_analyzer.py` JSON (`--out`).

| Item | You write (catalog) | Tool output |
|---|---|---|
| Description | `description` | echoed; missing -> listed in `undocumented` |
| Target segment | `target_segment` (an archetype id or a plain description) | echoed; missing -> `undocumented` |
| Price | `price_robux` (default price) or `price_usd_monthly` | `price_robux`, `pricing.products[].tier`, `usd_per_sale`, `usd_per_sale_at_regional_floor` |
| Purchase frequency | `purchase_frequency`, `repeatable` | `purchase_frequency` (falls back to `once` / `repeatable`) |
| Gameplay benefit | `effects`, `grants`, `unlocks`, `duration_minutes`, `bundle_of` | `gameplay_benefit` text built from those fields |
| Free alternative | `free_alternative.unlock`, or `description` + `est_minutes` | `free_alternative[]` with `free_minutes` measured on the reference run when an unlock is named (projected and marked `estimated: true` if not reached in the horizon); otherwise marked "stated in catalog" |
| Progression impact | nothing | `progression_impact` `{milestone, free_minutes, paid_minutes, speedup}`, `income_ratio_at_horizon`, `power_ratio_at_horizon` (one-time products); `pack_value` in minutes of income at minutes 15, 60, 240 and the horizon (currency packs) |
| Competitive impact | `competitive_impact` | echoed; missing -> `undocumented`; fairness findings |
| Potential revenue contribution | nothing | `earned_robux_per_sale`, `usd_per_sale` only. Volume is not estimated here: use `revenue_projector.py forecast` with stated conversion inputs, per scenario |
| Implementation complexity | `implementation_complexity` (`low` / `medium` / `high`) | echoed |
| Compliance | `odds_disclosed`, `regional_pricing`, `limited_time`, `reference_price_robux`, `was_ever_sold_at_reference`, `prompts_per_session` | `compliance[]` reminders per product type, plus findings |

`undocumented` tracks only description, target segment and competitive impact. Check the other fields yourself before delivering. Revenue per sale is default price x creator share x DevEx rate; creators "generally earn 70%" `[documented]` (https://create.roblox.com/docs/production/earn-on-roblox; as of 2026-11-30, re-verify), and regional pricing, refunds and holds lower the realized figure.

## 4. Price tiers and ladders

Tiers used by the tool `[assumption]`, overridable in `profile.targets`: entry is at or under `entry_price_max_robux` (99), premium is at or over `premium_price_min_robux` (800), everything between is mid.

Ladder rules `[heuristic: common free-to-play practice]`:

- At least one clearly valuable entry product (`NO_ENTRY_PRICE` otherwise). Many players hold small Robux balances; the first purchase is the hardest.
- At least one repeatable or subscription unless the game is deliberately "buy once" (`NO_REPEAT_PURCHASE`).
- With four or more priced products, one premium option for players who want to spend more (`NO_PREMIUM_TIER`).
- Each step up should give visibly more per Robux or a different kind of benefit, never the same benefit at a worse rate (`PRICE_INCONSISTENT`, `PACK_VALUE_INVERTED`).
- Regional pricing means a player may pay as little as 30% of the default price `[documented]` (as of 2026-11-30, re-verify; `references/roblox-commerce.md`). Quote `usd_per_sale_at_regional_floor` next to `usd_per_sale` so nobody plans on the default price.

Anchoring and decoy effects (a high price shown first raising willingness to pay; a dominated middle option steering choice) are reported by Tversky & Kahneman (1974) and Huber, Payne & Puto (1982) `[published, from memory - not re-verified]`. Effect sizes from adult laboratory studies do not transfer to children's Robux purchases. Do not design a product whose only job is to make another look cheap: if it is never meant to be bought, it is a misleading reference.

Observed asking prices, for orientation only `[observed]`: third-party guides list Blox Fruits game passes at roughly 200-3,000 R$, Pet Simulator 99 exclusive eggs at around 400 R$ with bundle tiers, and Rivals skin cases at around 249 R$ with a season pass. These come from guides, not the live store, and say nothing about sales volume or revenue.

## 5. Bundle and pack value

- Currency packs: `currency_packs[]` gives `per_robux` and `bonus_vs_smallest` for each pack of the same currency (products with `category: "currency_pack"` only). Bigger packs must never give less per Robux than the best smaller one.
- Fixed-amount packs lose value as income grows. `pack_value` shows the same pack in minutes of the reference player's income at several points; `PACK_VALUE_DECAYS` fires when the late value is under `pack_min_minutes_of_income` (10) and the early value is more than 5 times the late one, and `PACK_SKIPS_PROGRESSION` when it is worth over `pack_max_hours_of_income` (48) early `[assumption]`. Prefer `grants: [{"currency": ..., "minutes_of_income": N}]`, which scales with the buyer's progress; in the real game compute it on the server from saved state.
- Bundles: `bundles[]` gives `parts_total` and `discount` from the listed prices of `bundle_of` products. No saving is `BUNDLE_NO_SAVING` (High, because presenting it as a deal is misleading); over 75% off is `BUNDLE_CANNIBALIZES` (Low: confirm it is intended) `[assumption]`.

## 6. Cannibalization and stacking

- Multiplier effects with the same `group` add (`1 + sum of bonuses`); different groups, and effects with no group, multiply. Three ungrouped x2 passes are x8; in one group they are x4.
- `stacking[]` lists the combined multiplier per stat and target across all products. Two or more paid `income_mult` products combining above `paid_speedup_max` (4.0; 3.0 competitive `[assumption]`) raise `PAID_MULTIPLIER_STACKING` (High above three times the limit).
- Two one-time products with identical effects and unlocks at different prices raise `PRODUCT_CANNIBALIZED`.
- `PRICE_INCONSISTENT` compares permanent income multipliers by Robux per doubling (`price / log2(multiplier)`); a spread above 3x is flagged.
- Event multipliers stack with paid ones. The cross-check is `MULTIPLIER_STACKING_UNBOUNDED` from `exploit_analyzer.py --profile` (see `references/live-operations.md`).

## 7. Finding codes

Pricing pass (both scripts):

| Code | Severity | Meaning | Fix |
|---|---|---|---|
| `PRICE_UNVERIFIED` | Medium | `price_source: "ui_only"` | Confirm against server config or `MarketplaceService:GetProductInfoAsync` |
| `COMPETITOR_LISTING_ONLY` | Low | `price_source: "competitor_listing"` | Keep; repeat the caveat in the report |
| `PRODUCT_UNPRICED` | Low | No `price_robux` or `price_usd_monthly` | Add the price |
| `DECEPTIVE_DISCOUNT` | High | `reference_price_robux` above the price and `was_ever_sold_at_reference: false` | Remove the "was" price or use one really charged |
| `FAKE_SCARCITY` | High | `limited_time.genuine: false` | Make the limit real or remove the countdown |
| `PURCHASE_INTERRUPTIONS` | Medium | `prompts_per_session` above `prompts_per_session_max` (1) | Prompt only on player intent |
| `SUBSCRIPTION_PRICE_TIER` | Low | `price_usd_monthly` not in the tier list in `templates/platform_rates.json` | Use a listed tier; re-verify the list |
| `REGIONAL_PRICING_OFF` | Low | Developer product at 100 R$ or more with `regional_pricing: false` | Opt in, or record why not |
| `NO_ENTRY_PRICE`, `NO_REPEAT_PURCHASE`, `NO_PREMIUM_TIER` | Medium, Medium, Low | Section 4 | Section 4 |
| `PACK_VALUE_INVERTED` | Medium | Section 5 | Re-size the pack |
| `BUNDLE_NO_SAVING`, `BUNDLE_CANNIBALIZES` | High, Low | Section 5 | Re-price |
| `PAID_MULTIPLIER_STACKING`, `PRODUCT_CANNIBALIZED`, `PRICE_INCONSISTENT` | Medium/High, Medium, Low | Section 6 | One additive group or a cap; merge or differentiate; re-price |

Monetization pass (`monetization_analyzer.py` only):

| Code | Severity | Meaning | Fix |
|---|---|---|---|
| `PAY_TO_PROGRESS_STRONG` | Medium; High above 2x the limit | A one-time product speeds the latest shared milestone by more than `paid_speedup_max` | Lower the multiplier; make free pace good on its own |
| `PACK_VALUE_DECAYS`, `PACK_SKIPS_PROGRESSION` | Medium | Section 5 | Scale packs with progress; tier them by stage |
| `FREE_PATH_NOT_REACHED` | Medium | A sold unlock is not earned free within `--minutes` and there is no income in its currency to project from | Check the currency's sources, then shorten the path |
| `FREE_PATH_TOO_LONG` | Medium | A sold unlock takes over `free_unlock_max_hours` (40; beyond `--minutes` the time is projected from end-of-horizon income) | Shorten the free path |
| `MONETIZED_FRICTION` | Medium, low confidence | A progression cliff or excessive wait exists and the catalog sells currency packs, boosts or multipliers | Fix the cliff first |
| `PAID_RANDOM_ODDS_UNDISCLOSED` | Critical | Random product without `odds_disclosed` | `references/collection-economies.md` section 9 |
| `PAY_TO_WIN_DIRECT`, `PAY_TO_WIN_INDIRECT`, `PAID_EXCLUSIVE_STRONGEST`, `PAID_ONLY_GAMEPLAY`, `ROSTER_PAYWALL`, `FREE_ROSTER_TOO_SLOW` | varies by genre | Fairness | `references/competitive-economies.md` section 6 |

## 8. Practices this skill will not recommend

If a user asks for one of these, say no, give the reason, and offer the honest alternative. The audience includes children; Roblox prohibits misleading content used to drive monetization `[documented]` (https://about.roblox.com/community-standards; as of 2026-11-30, re-verify).

| Practice | Reason | Offer instead |
|---|---|---|
| Deceptive discounts (a "was" price never charged) | A fabricated saving is misleading content `[documented]` | A real launch price that later rises, stated plainly |
| False scarcity (resetting timers, fake stock counts) | No explicit Roblox rule on timers was found; this skill treats it as covered by the misleading-content rule and as an ethics issue `[assumption]` | Genuinely dated offers with the end date shown |
| Excessive prompts | Unsolicited prompts interrupt play and pressure players who cannot weigh the purchase `[heuristic]` | A shop the player opens; one contextual prompt at most |
| Deliberately frustrating free progression | The product then sells relief from the design, not value; it also damages retention for the non-paying majority `[heuristic]` | Fix the curve, then sell speed on top of a pace that is already acceptable |
| Undisclosed odds | Required disclosure for paid random items `[documented]` (https://create.roblox.com/docs/production/monetization/paid-random-items; as of 2026-11-30, re-verify) | Full odds table before purchase, pity, a non-random alternative |
| Exploiting younger players' limited financial understanding (obscured Robux cost, chained currencies that hide the price, pressure wording, "last chance" on a permanent item) | Children cannot evaluate these; it is the audience's defining vulnerability `[assumption: ethics position of this skill]` | Robux price visible at the point of purchase; plain descriptions |

Also never propose routing payment outside Roblox (prohibited `[documented]`, Community Standards) or any simulated gambling mechanic (prohibited `[documented]`, Community Standards).

## 9. Comparing with competitor catalogs

- Build a catalog with `price_source: "competitor_listing"` and `as_of`, then run `pricing_analyzer.py --catalog competitor.json`. The run carries `COMPETITOR_LISTING_ONLY` so the caveat reaches the report.
- A listing is an asking price `[observed]`. It is not evidence of sales volume, revenue, conversion or that the price is "right". Popularity of the game is not evidence that a given product sells.
- Compare structure, not outcomes: number of tiers, entry price, presence of repeatables, what is sold (power, time, looks). Record where each price was read (live store, in-game shop, third-party guide) and the date; third-party guides go stale.
- Do not copy a competitor's price on the argument that "it works for them". Use listings to check that a proposed ladder is not far outside the genre's visible range, then justify each price by the player's own time (`pack_value`, `free_alternative`).
- Payer concentration makes averages from any source misleading; see `references/player-segmentation.md` before reasoning from ARPPU or "average spend".
