# Roblox commerce, platform rules and analytics

Single home for platform numbers and policy. **Everything here was read on 2026-11-30 and will go stale.** Before quoting a fee, rate or rule to a user, or relying on it for a compliance call, re-open the source URL. The numbers the scripts use live in `templates/platform_rates.json`; update that file (and its `as_of`) when they change. Scripts warn when it is more than 90 days old.

Labels: **[verified]** read on the official page on that date; **[secondary]** staff forum post, press or search snippet; **[unconfirmed]** not found or conflicting. Help Center pages (en.help.roblox.com) blocked automated reading, so DevEx facts come from the Creator Hub page.

## Contents
1. Selling in an experience
2. Receipts and ownership checks
3. Subscriptions
4. Regional and managed pricing
5. Creator share, DevEx and Creator Rewards
6. Paid random items
7. Other policy that shapes economies
8. Advertising and acquisition
9. Analytics you can ask the user for
10. Re-verify list

## 1. Selling in an experience

| Product | Behaviour | Notes |
|---|---|---|
| Game pass | One-time purchase per user | Regional pricing on by default **[verified]** |
| Developer product | Repeatable; 1 to 1,000,000,000 Robux **[verified]** | Regional pricing is opt-in |
| Subscription | Recurring; Robux or local-currency priced | Section 3 |
| Private server | Free or monthly Robux price; a price change cancels active subscriptions; cannot combine with paid access **[verified]** | Roblox Plus members get paid private servers free |
| Avatar item sold in-experience | Creator 30%, experience owner 40%, Roblox 30%, 30-day escrow **[verified]** | Game must be a Sale Location |
| Robux transfer between players | Roblox Plus senders only, 10-500 Robux, game earns 10% **[verified]** | `PromptRobuxTransferAsync`, dedupe on `TransferRequestId` |

Sources: https://create.roblox.com/docs/production/monetization/developer-products , .../game-passes , .../private-servers , https://create.roblox.com/docs/marketplace/marketplace-fees-and-commissions , .../monetization/robux-transfers

Cross-game pass sales were disabled from 2026-05-30 **[verified]**; reports say developer products too **[secondary]**.

Never hardcode a price in UI. Regional pricing and price optimization change what each user pays; fetch it (`GetProductInfoAsync`; fields seen in samples: `PriceInRobux`, `UserBasePriceInRobux`, `PriceDiscountDetails`) **[verified]**. `GetProductInfo` is tagged deprecated in the reference; whether `PromptProductPurchase` is deprecated was inconsistent between reads **[unconfirmed]**.

## 2. Receipts and ownership checks

This is what `exploit_analyzer.py` checks code against.

Developer products **[verified]**:
- Set `MarketplaceService.ProcessReceipt` once, in one server script. Only one callback exists.
- Return `Enum.ProductPurchaseDecision.PurchaseGranted` only after the grant has succeeded and been saved; otherwise return `NotProcessedYet` and Roblox calls again when the user rejoins.
- Do not grant from `PromptProductPurchaseFinished`.
- Roblox keeps no per-user purchase history for products: store your own.
- Idempotency: the official sample records `receiptInfo.PurchaseId` inside the same `UpdateAsync` that grants, so a receipt delivered to several servers is granted once. Do not yield inside the `UpdateAsync` callback.
- Receipt fields seen in samples: `PurchaseId`, `PlayerId`, `ProductId`, `CurrencySpent`. Retry timing and refund windows are **[unconfirmed]**.

Game passes **[verified]**:
- No receipt. Check `UserOwnsGamePassAsync(userId, passId)` on the server whenever the benefit applies (it is cached); the docs say to call it rather than save ownership.
- `GetPassOwnershipAsync(player, passId)` returns `Owned`, `Active`, `StartTime`, `EndTime`.
- Pass free trials start 2026-12-02. `UserOwnsGamePassAsync` returns true during a trial and `PromptGamePassPurchaseFinished` fires on trial start, so check `Owned` before any permanent grant.

Other APIs seen in the reference: `PromptBulkPurchase` / `PromptBulkPurchaseFinished`, `GetDeveloperProductsAsync`, `RankProductsAsync`, `RecommendTopProductsAsync`, `BindReceiptHandler` (used for transfer receipts, returning `Enum.ReceiptDecision`).

Source: https://create.roblox.com/docs/reference/engine/classes/MarketplaceService

## 3. Subscriptions **[verified]**

- Two pricing modes. Robux: any price from 49 Robux, managed pricing forced on. Local currency: fixed USD tiers ($2.99, $4.99, $7.99, $9.99, $14.99), needs an ID- or phone-verified account, unavailable in some countries.
- Share: local currency 70% in month 1 and 100% from month 2; Robux 70% every month. The doc says the split is the same on every platform. Creators are paid in Robux either way.
- Holds: local currency 30 days with refund clawback; Robux about 5 days.
- Limits: 50 subscriptions per game; Robux price changes once per 60 days with 30 days notice for increases; local-currency prices cannot be changed.
- APIs: `PromptSubscriptionPurchase`, `GetUserSubscriptionStatusAsync` (server only), `GetSubscriptionProductInfoAsync`, `Players.UserSubscriptionStatusChanged`.

Source: https://create.roblox.com/docs/production/monetization/subscriptions

Roblox Plus ($4.99/month, launched 2026-04-30) replaced Premium for new sign-ups **[verified]**: subscribers get 10% off in-game purchases (20% from month 3), funded by Roblox, so the creator is paid on the full price. Detect with `Player.HasRobloxSubscription`. `Enum.MembershipType` has no Plus value; whether Plus users report as Premium is **[unconfirmed]**. Source: https://create.roblox.com/docs/production/monetization/roblox-plus

## 4. Regional and managed pricing **[verified]**

- The regional price is never above the default and at most 70% below it (a 100 Robux item costs 30-100). It depends on the user's economic location.
- The creator share applies to the Robux actually paid. Forecasts should apply a `regional_price_factor` below 1.0 measured from sales data.
- `MarketplaceService:GetUsersPriceLevelsAsync({userIds})` returns a price level per user (1-1000, 1000 = full price). Use it to gate gifting and trading between price levels; do not cache it.
- Price optimization: needs about 60,000 transactions in 30 days; runs about three weeks; applies only if revenue-positive.

Sources: https://create.roblox.com/docs/production/monetization/regional-pricing , .../price-optimization

## 5. Creator share, DevEx and Creator Rewards

Three different quantities; the tools keep them apart.

- **Gross Robux**: what players spend.
- **Earned Robux**: creators "generally earn 70%" of in-experience sales **[verified]** (https://create.roblox.com/docs/production/earn-on-roblox), on the Robux actually paid.
- **Cash**: Earned Robux x DevEx rate.

DevEx **[verified]** (https://create.roblox.com/docs/production/monetization/developer-exchange):
- $0.0038 per Earned Robux (30,000 = $114).
- $0.0035 for balances earned before 2025-09-05; those are cashed out first.
- $0.0054 for qualifying purchases by age-verified U.S. 18+ players in eligible experiences (announced 2026-04-30, effective 2026-06-08 **[secondary]**).
- Minimum 30,000 Earned Robux; one request per calendar month; requires age 13+, verified email, tax form, good standing.
- Purchased Robux, transferred Robux and trading proceeds are not Earned Robux.

Creator Rewards **[verified]** (https://create.roblox.com/docs/creator-rewards) replaced engagement-based payouts on 2025-07-24:
- Daily Engagement Reward: 5 Robux per Active Spender per day. An Active Spender has spent $9.99+ in the past 60 days; they must play 10+ minutes and your experience must be one of the first three they launch that day.
- Audience Expansion Reward: 35% of the first $100 of a new or reactivated user's platform-wide purchases in their first 60 days, under referral conditions.
- Paid as Earned Robux after a 60-day hold.

Eligibility is narrow, so do not derive Creator Rewards from DAU. Enter the measured figure as `creator_rewards_robux_per_day`; it arrives already earned and takes no further fee.

## 6. Paid random items **[verified]**

Source: https://create.roblox.com/docs/production/monetization/paid-random-items and https://about.roblox.com/community-standards

- Scope: anything random bought with Robux directly or indirectly (through a paid currency, keys, spin tickets), including enhancement, combination and luck-modifier items.
- Before the player spends: show every outcome with numerical percentage odds that total 100%. A bare "(i)" icon is not a sufficient way to reach the odds. Update the odds when modifiers are active or once-only outcomes are used up.
- Every outcome must provide some benefit to the user.
- `PolicyService:GetPolicyInfoForPlayerAsync(player)`: if `ArePaidRandomItemsRestricted` is true, block or replace paid random items for that player; if `IsPaidItemTradingAllowed` is false, no trading of paid items or their outcomes.
- Roblox does not publish the list of restricted countries. Always use the flag.
- Promoted passes and rewarded-ad rewards cannot be random items.

In the profile: mark a gacha `robux_priced: true` when it can be bought with Robux in any way, and set `odds_disclosed` / `region_gated` from what the code actually does. The collection analyzer raises `PAID_RANDOM_ODDS_UNDISCLOSED` and `PAID_RANDOM_NOT_REGION_GATED`.

## 7. Other policy that shapes economies **[verified]**

Community Standards (https://about.roblox.com/community-standards):
- Simulated and actual gambling are prohibited; no real money, Robux or in-game items of value may be exchanged in connection with gambling.
- Circumventing Roblox payment systems or fees is prohibited, as is third-party buying, selling or trading of Robux and off-platform sales of accounts or virtual content.
- Directing users off Roblox is prohibited except through Social Links.
- Misleading content used to drive monetization is prohibited.
- No personalized ads for under-18s.

No explicit rule on fake timers or fake scarcity was found **[unconfirmed]**. The tools flag `FAKE_SCARCITY` and `DECEPTIVE_DISCOUNT` under the misleading-content rule and as a matter of fairness to a young audience.

## 8. Advertising and acquisition

Ads Manager **[verified]** (https://create.roblox.com/docs/production/promotion/ads-manager):
- Sponsored experience tiles on Home and in Search. Auto-bidding only: you set a daily or lifetime budget and a duration.
- Paid with ad credits (card billing in USD, or Robux converted to credits, which is irreversible).
- Audiences: all, new (never played or 180+ days ago), recent, lapsed; plus location, age, gender, genre, device.
- Reported metrics: Amount Spent, Impressions, Clicks, Plays, Playtime, CPP (cost per play), Earnings, ROAS, Estimated ROAS. Earnings include ad revenue, Creator Rewards and in-game purchases, not subscriptions.
- Ads Manager shows no retention. Objective names have changed more than once; do not hardcode them.
- Staff figures **[secondary]**: 1 ad credit = 263 Robux (Sep 2025); average CPP around $0.007-0.011 (disputed by developers in the same thread). Treat any CPP as an input to measure, not a constant.

Retention and value of ad-acquired players live in the Creator Hub Acquisition dashboard, per source: users with plays, D7 retention, 7-day playtime per user, 30-day payer conversion, 30-day revenue per user **[verified]** (https://create.roblox.com/docs/production/analytics/acquisition). Feed those into `templates/ads_inputs.template.json` as separate segments.

Qualified play-through rate **[secondary]**: the share of users who have a qualified play after seeing the experience in recommendations. Roblox publishes no numeric threshold for "qualified".

Earning from ads: Immersive Ads and Rewarded Video require an ID-verified 13+ publisher and a minimum audience; rewarded-video rewards must be a non-random developer product granted through `ProcessReceipt`, and ads cannot gate progress **[verified]** (https://create.roblox.com/docs/production/promotion/rewarded-video-ads). Enter such income as `other_earned_robux_per_day`.

## 9. Analytics you can ask the user for

Do not assume access. Ask for exports or screenshots.

Creator Hub dashboards **[verified]** (https://create.roblox.com/docs/production/analytics/analytics-dashboard): Day 1 / Day 7 / Day 30 Retention, Average Session Time, ARPPU, ARPDAU, Conversion Rate (payer conversion), Play Through Rate. Benchmarks are shown as the 50th-90th percentile of similar experiences and need 100+ DAU. Roblox publishes no fixed "good" value for any of these; any such number is a heuristic.

Economy events **[verified]** (https://create.roblox.com/docs/production/analytics/economy-events): `AnalyticsService:LogEconomyEvent(player, flowType, currencyName, amount, endingBalance, transactionType, itemSku?, customFields?)` with `Enum.AnalyticsEconomyFlowType` (Source, Sink) and `Enum.AnalyticsEconomyTransactionType` (IAP, TimedReward, Onboarding, Shop, Gameplay, ContextualPurchase). Server-only, published places only, data appears after about a day. The Economy dashboard shows sources and sinks by category and average wallet balance for payers and non-payers: the measured counterpart of `inflation_analyzer.py`. Recommend adding these events when a game has none. Confirm the exact signature in the API reference before writing code.

Open Cloud Analytics Query API **[verified]** (https://create.roblox.com/docs/cloud/guides/analytics): `POST https://apis.roblox.com/analytics-query-api/v1/universes/{UniverseId}/metrics`, scope `universe.analytics:read`; example metrics DailyActiveUsers, DailyRevenue, ForwardD1Retention, PayingUsersCVR. Beta status **[secondary]**.

Mapping to tool inputs:

| Creator Hub | Tool input |
|---|---|
| DAU, Average Session Time, sessions per user | `dau` or `ccu` + `avg_session_minutes` + `sessions_per_dau` |
| Conversion Rate, ARPPU | `payer_conversion_daily`, `arppu_robux_daily` (gross Robux) |
| ARPDAU | `arpdau_robux` (use instead of the pair above, never both) |
| D1/D7/D30 Retention | archetype `daily_participation`; ads `retention` |
| Monthly sales CSV | `gross_robux_per_day`, product mix |
| Ads Manager Amount Spent, Plays, CPP | `campaign.spend`, `plays`, `cpp` |

## 10. Re-verify before relying on

1. DevEx rates and the U.S. 18+ eligibility rules.
2. Creator share for each product type; subscription split.
3. Pass free trials and `GetPassOwnershipAsync` semantics.
4. `GetProductInfo` / `PromptProductPurchase` deprecation status.
5. Regional pricing defaults and the discount floor.
6. Paid random item rules and policy flags.
7. Creator Rewards amounts and eligibility.
8. Ads Manager objectives, ad-credit pricing, minimum budgets.
9. Roblox Plus vs Premium detection.
10. Rewarded video eligibility thresholds (sources disagreed).
