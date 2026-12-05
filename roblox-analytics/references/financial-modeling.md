# Financial modelling

Tools: `scripts/forecast_revenue.py`, `scripts/analyze_portfolio.py`, the financial section of
`scripts/generate_report.py`. Formulas live in `scripts/ralib/metrics.py`.

## The four stages of money

```
gross Robux sales  --(platform fee)-->  earned Robux  --(DevEx rate)-->  USD-equivalent  --(hold, minimum, eligibility, processing)-->  cash
```

- **Gross**: price paid by players. Your own purchase events (`ProcessReceipt.CurrencySpent`)
  are gross.
- **Earned**: what the creator receives. Creator Dashboard revenue and the sales CSV are
  already earned. Creator Rewards and similar programmes arrive as earned Robux directly.
- **USD-equivalent**: earned × the DevEx rate that applies to this studio. Useful for
  comparing with USD costs; it is not money in the bank.
- **Cash**: what DevEx has actually paid out.

Set `revenue_basis` (`gross` | `earned`) in the profile so the fee is applied exactly once.
Reports print the basis next to every Robux figure.

## Assumptions: look up, record, date

The scripts contain **no** fee, rate, hold period or price. They read
`game_profile.assumptions`, fail with a clear message if a needed value is missing, and warn
when `as_of` is more than 90 days old.

| Assumption | Where to look it up (official) |
| --- | --- |
| `creator_share` (per product type) | create.roblox.com/docs/production/monetization and the product-type pages (passes, developer products, subscriptions, paid access); Marketplace fees page for avatar items |
| `devex_usd_per_robux`, `devex_min_robux`, eligibility, request frequency, processing time | create.roblox.com/docs/production/monetization/developer-exchange |
| `sales_hold_days` (escrow before Robux are available) | monetization pages; hold differs by product and purchase currency |
| `ad_credit_usd_value` | create.roblox.com/docs/production/promotion/ads-manager (billing) |
| Creator Rewards terms | create.roblox.com/docs/creator-rewards |
| Regional pricing / Price Optimization | create.roblox.com/docs/production/monetization/regional-pricing and price-optimization |

Snapshot of what those pages said on **2026-11-30**, for orientation only. Do not copy into a
profile without re-reading the page:

- DevEx: standard rate USD 0.0038 per earned Robux for Robux earned from 2025-09-05, with an
  older lower rate applying to balances earned before that; a higher rate exists for qualifying
  earned Robux from age-verified 18+ US players in eligible experiences; minimum 30,000 earned
  Robux; one request per calendar month; requires age 13+, verified email, a DevEx portal
  account and tax forms; processing estimated at about 5–10 business days plus bank time.
- Subscriptions: creator share stated on the subscriptions page (differs for Robux-priced and
  local-currency subscriptions).
- Passes and developer products: the creator share was **not** stated on the pages fetched in
  this check (commonly cited figures come from older posts). Confirm on the current
  monetization page or from your own sales CSV (Robux received ÷ price).
- Sales hold: one page stated a 30-day escrow per purchase and another about 5 days for Robux
  earnings: **conflicting; unverified**. Measure it from your own transactions.
- Creator Rewards (replaced engagement-based payouts in 2025): a Daily Engagement Reward and an
  Audience Expansion Reward, paid as earned Robux after a 60-day hold, with eligibility rules.
- Ads: card billing in USD or ad credits converted from Robux; automated bidding.

If several rates apply (old and new DevEx balances, 18+ rate), use a blended rate you compute
from your own cash-out history and write the method in `assumptions.sources`.

## Forecast model (`forecast_revenue.py`)

Inputs (`profile.forecast.base`): `dau`, `monthly_dau_growth`, `payer_conversion_daily`,
`avg_transaction_robux`, `purchases_per_payer_day`, `creator_rewards_robux_per_dau_day`,
`ad_spend_usd_monthly`, `cpa_usd`, `paid_user_value_multiplier`, `retention` (D1/D7/D30), plus
`costs_usd_monthly` (development, maintenance, infrastructure, contractors, other),
`one_off_costs`, `cash` and `inputs_observation_days`.

Per month:

- organic DAU = dau × (1 + growth)^month
- paid DAU = users bought (ad spend ÷ CPA) × their expected active days from the retention curve
- gross Robux = DAU × days × payer conversion × purchases per payer-day × average transaction
- earned Robux = gross × creator share + Creator Rewards
- USD-equivalent = earned × DevEx rate
- contribution margin = USD-equivalent − ad spend
- operating profit = contribution margin − fixed costs − one-off costs
- cash-in: earned Robux become cashable after `sales_hold_days + devex_processing_days`
  (at least one month, because requests are monthly), only above `devex_min_robux`, and only if
  `devex_eligible`. Cash balance = previous + cash-in − costs paid that month.

Outputs: daily and monthly revenue, earned Robux, USD-equivalent, cash-in, operating profit,
contribution margin, break-even DAU, LTV per acquired player and break-even CPA at
`ltv_horizon_days`, ad payback day, lowest cash point and the month cash turns negative
(runway), development-budget recovery month, and a sensitivity table (each driver ±20%).

Scenarios: conservative / base / optimistic are multipliers on the base drivers. The defaults
are proposals; replace them in `forecast.scenarios` with ranges you can defend from your own
variance. They are what-ifs, not confidence intervals.

## Rules of use

- **No single-day extrapolation.** Base inputs must be averages over at least 14 days
  (`inputs_observation_days`); launch weeks and event days are not run-rates.
- **Accounting is not cash.** A month can be profitable on USD-equivalent and still run out of
  cash because payouts lag and ads are paid up front. Read the cash-balance row.
- **LTV is an estimate.** It extrapolates early retention with a power-law curve and assumes
  spend per active day is constant; cap the horizon (default 90 days) and say so.
- **Taxes, payment fees and owner pay** are not modelled unless listed as costs.
- **Ads funded with Robux** reduce cash-out rather than cash; the model assumes USD card spend.
- Show sensitivity whenever a decision depends on the forecast: which input, if wrong by 20%,
  flips the answer?

## Break-even quick reference

- Break-even DAU = monthly fixed costs + ad spend, divided by (USD per user-day × 30.44), where
  USD per user-day = payer conversion × purchases × average transaction × creator share × DevEx rate.
- Break-even CPA = LTV per acquired player at the horizon. Paying more loses money per player
  unless organic uplift (unmeasured) makes up the gap.
- Payback period = first day cumulative value per acquired player reaches CPA. Compare with
  cash runway, not only with the horizon.

## Portfolio and optional funding criteria

`analyze_portfolio.py` reports revenue, profit, ad spend, hours, return per development hour,
growth and concentration per experience, then evaluates `track2_gate.criteria`
(consecutive profitable months, average monthly net profit, cash runway, maximum revenue share
of one experience) when they are supplied. If criteria are absent, the tool reports
"not evaluable". It labels criteria marked `proposed_assumption` as proposals and flags hours
spent on longer-term projects when the funding criteria are unmet.
