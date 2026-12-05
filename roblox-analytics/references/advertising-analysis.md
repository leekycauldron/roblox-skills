# Advertising and user-acquisition analysis

Tool: `scripts/analyze_advertising.py`. Compares campaigns, ad sets, creatives (thumbnails),
audiences, devices, dates or game versions (`--by`), and gives each one recommendation.

## Ads Manager facts (official docs, read 2026-11-30; re-verify)

- Bidding is automated. CPC, CPM and CPP are reported outcomes, not bids.
- Billing is by card in USD, or by ad credits created by converting Robux (irreversible; credits
  are only usable on ads). If spend is in credits, put `ad_credit_usd_value` in the profile's
  assumptions, or the tool cannot compare spend with revenue.
- Report columns include spend, impressions, CPM, clicks, CTR, CPC, plays, CPP, play rate,
  7-day playtime (estimated) and 30-day Robux earnings (estimated, excluding subscriptions).
  Attribution is click-based; plays and earnings lag by up to 48 hours and count events up to
  30 days after the ad was served. **D1/D7 retention and ROAS are not report columns.**
- Targeting: audience type (all, new, recent, lapsed), location, age, gender, genre, device.
- Sponsored-ads impressions, clicks and USD spend are also available from the Analytics Query API.
- No minimum budgets or prices are recorded here on purpose: they change. Look them up.

## Getting player quality per creative

Ads Manager tells you cost; quality needs one of:

1. Roblox's estimates (7D playtime, 30D Robux earnings) as `playtime_7d_hours` and
   `attributed_robux` with `attribution_method: platform_reported`.
2. Your own event log with players tagged by campaign/creative
   (`--events`; the tool then counts D1, D7 and revenue of the tagged players itself).
   `AnalyticsService:GetPlayerSegmentsAsync` gives a coarse `UserAcquisitionSource`; exact
   creative-level tagging depends on what join data your experience can read. If you cannot tag
   by creative, run one creative per campaign for a period and compare periods, and say that
   the comparison is confounded by time.

## Attribution versus assumption

`attribution_method` per row: `platform_reported`, `cohort_tracked`, `assumed_all_revenue`,
`unspecified`.

- Only the first two can produce a ROAS. Anything else is labelled an assumption and ROAS is
  reported as unknown unless tagged players exist in the event log.
- If claimed attributed revenue exceeds 1.5× what tagged players actually spent, or all campaigns
  together claim more than the experience earned, the tool says attribution is overstated.
- Organic revenue is never assigned to ads. Ads may lift organic discovery; that is real but
  unmeasured here, and must be described as such.

## Recommendation rules (defaults are proposals; override in `thresholds.ads`)

| Recommendation | Rule |
| --- | --- |
| insufficient_data | under 5,000 impressions or 200 acquired players |
| replace_creative | D1 of its players is significantly (Holm p < 0.05) at least 25% below the others; high CTR makes this more likely a misleading thumbnail |
| improve_onboarding | every creative **and** organic players fall below the profile's weak D1 benchmark: the leak is in the experience |
| scale | ROAS ≥ 1.2 on revenue observed so far |
| continue_testing | ROAS 0.8–1.2, or ROAS unknown |
| reduce_budget | ROAS 0.3–0.8 (or a low-quality campaign/audience) |
| pause_campaign | ROAS under 0.3 |

High CTR or QPTR is never treated as profit. "Scale" means raise budget in steps and re-measure:
cost per player usually rises with spend.

## Is a bigger budget justified?

`--proposed-daily-budget N` models: CPA rising with budget as (ratio)^elasticity for
elasticities 0, 0.3 and 0.6 (unknown until tested); value per acquired player from a
retention-curve LTV capped at `ltv_horizon_days`; payback day; optional `thresholds.max_payback_days`.
Verdicts: `justified` (positive margin even at the highest elasticity, and payback within the
limit), `marginal: test a smaller step`, `not_justified`, `insufficient_data`. The scenario pools
every row in the table: filter the file to the creatives you would actually scale.

Also check cash: spend leaves on day 0, revenue returns over the payback period and only after
DevEx holds (`forecast_revenue.py` models this).

## Questions to answer in an ad review

1. Does each thumbnail show real gameplay? (compare CTR with D1 of its players)
2. Do acquired players engage and return like organic ones? (`paid_vs_organic`)
3. Is cost per **retained** player, not per click, acceptable?
4. Does value per acquired player exceed CPA within the horizon, and within the cash runway?
5. What is assumed rather than measured? Say it.

This skill never changes budgets, bids or campaign state. It produces a recommendation for the
owner to action.
