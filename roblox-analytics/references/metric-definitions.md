# Metric definitions

One definition per metric, one denominator, one time basis (UTC calendar days). When a number
from the Creator Dashboard and one from your own events disagree, check the definition first.
"Roblox" notes give the dashboard's wording as read on 2026-11-30.

## Never interchangeable

| Term | Meaning |
| --- | --- |
| CCU | players online at one instant. Average and peak are different numbers |
| DAU | unique players with at least one join that UTC day (Roblox: "unique players who joined the game at least once that day") |
| WAU / MAU | unique players in 7 / 30 days. Not a sum of DAU |
| Visits / sessions | joins; one player can produce many |
| Unique players (period) | distinct players across the period; smaller than summed DAU |
| User-days | summed DAU across days; the denominator of ARPDAU |

## Acquisition

| Metric | Formula | Notes |
| --- | --- | --- |
| Impressions | times the experience was shown | from Roblox only |
| CTR | clicks / impressions | says nothing about player quality |
| Play-through rate | plays / impressions | Roblox discovery: plays after seeing it in Recommended for You |
| Qualified play-through rate (QPTR) | qualified plays / impressions | Roblox defines a qualified play as a "meaningful play session"; **no numeric threshold is published** |
| CPC / CPM / CPP | spend / clicks; spend / impressions × 1000; spend / plays | reported, not bid types (bidding is automated) |
| Cost per acquired player (CPA) | spend / unique new players attributed | if only plays are known, say so: plays are not unique new users |
| New players | first-ever play in the period | |
| Paid vs organic | by acquisition source of first play | uplift of organic caused by ads is not measurable from this |

## Engagement

| Metric | Formula |
| --- | --- |
| Average session duration | total play time / sessions (Roblox's definition). Medians are more robust; say which you report |
| Sessions per player | sessions / user-days |
| Gameplay participation rate | players who started a round or core activity / active players |
| Round completion rate | rounds completed / rounds started |
| Time to first meaningful interaction / first reward | seconds from join to the milestone (median, p90) |
| Session abandonment | sessions ending before a named milestone / sessions |
| Stickiness | DAU / MAU |

## Retention

| Metric | Formula |
| --- | --- |
| Dn retention (classic) | of players whose first play was on date C, the share who played on date C+n. Matches Roblox ("returned after their first visit in 1, 7, 30 days"; D7 measured on the 8th day) |
| Cohort retention curve | Dn for n = 1, 3, 7, 14, 30 on mature cohorts only |
| Returning player rate | (DAU − new users) / DAU |
| Reactivation | players active today whose previous activity was more than N days ago (state N) |
| Churn | 1 − retention over a stated window |

A cohort is **mature** for Dn only when date C+n is fully observed. Immature cells are missing,
not zero.

## Monetization

| Metric | Formula | Notes |
| --- | --- | --- |
| Payer conversion (daily) | paying users that day / DAU | Roblox's definition |
| Payer conversion (period) | unique payers / unique active players in the period | always higher than the daily figure; never mix |
| ARPDAU | revenue / user-days | Roblox's API calls this `AverageRevenuePerUser` |
| ARPU (period) | revenue / unique players in the period | |
| ARPPU | revenue / unique payers | Roblox's is per day; a period ARPPU is larger |
| Average transaction value | revenue / purchases | |
| Purchase frequency | purchases / payers | |
| Time to first purchase | days (and sessions) from first play to first purchase | |
| Revenue concentration | top-1 and top-3 product share, HHI; top-10% payer share, Gini | |
| Repeat payer rate | payers with ≥ 2 purchases / payers | |
| Estimated LTV | Σ over days of retention(n) × revenue per active day, capped at a stated horizon | an estimate: say so and give the horizon |

## Money (four stages; see `financial-modeling.md`)

| Stage | Meaning |
| --- | --- |
| Gross Robux sales | what players paid |
| Earned Robux | after Roblox's platform fee. Dashboard "revenue" and sales-CSV "Revenue" are already this |
| USD-equivalent | earned Robux × the DevEx rate that applies to you. Accounting figure |
| Cash | USD received after holds, minimum, eligibility and processing |

| Metric | Formula |
| --- | --- |
| Contribution margin | USD-equivalent revenue − advertising spend (and other variable costs) |
| Net operating profit | contribution margin − fixed operating costs |
| ROAS | revenue attributed to ads / ad spend, same currency, stated window and attribution method |
| Payback period | first day cumulative value per acquired player ≥ CPA |
| Break-even DAU | (fixed costs + ad spend per month) / (USD per user-day × 30.44) |
| Break-even CPA | LTV per acquired player at the stated horizon |

Set `revenue_basis` in the profile (`gross` or `earned`). `earned_robux()` applies the creator
share only to gross amounts, so the fee cannot be deducted twice.

## Diagnostic patterns (`ralib/diagnostics.py`)

Levels "low/high" come only from the profile's `benchmarks`. Each match is a hypothesis.

| Pattern | Investigate first |
| --- | --- |
| High impressions, low QPTR | thumbnail and icon, audience fit, whether the proposition is clear at a glance |
| High QPTR, short first session | onboarding, loading and waiting time, ads promising something else |
| Long sessions, low D1 | persistent progression, how sessions end, reasons to return |
| Good retention, low payer conversion | product value, visibility, timing, price, audience |
| Revenue but negative profit | acquisition cost, fixed costs, margin; cash timing |
| Strong launch, rapid decline | cohort quality, content exhaustion, paid dependence, falling recommendation exposure |
| Low conversion at an early funnel step | that step: friction, bugs, device differences |
| Sources outpacing sinks, rising balances | faucet/sink balance (hand to roblox-economy) |
| Paid D1 far below organic D1 | creative and targeting |
