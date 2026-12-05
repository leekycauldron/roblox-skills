# Monetization analysis

Tool: `scripts/analyze_monetization.py` (`--events` for full analysis; `--products` for a
per-product aggregate table from the dashboard or sales CSV).

## What it reports

- KPIs with explicit denominators: payer conversion (period and daily), ARPDAU, ARPPU, average
  transaction value, purchases per payer, repeat payer rate, time to first purchase (days and
  sessions), share of first purchases on day 0, top-10%-of-payers revenue share, Gini.
- Per product: sales, buyers, revenue and share, viewers and view-to-purchase rate (needs
  exposure events), repeat-buyer rate, median player age at purchase, flags.
- Concentration: top-1 and top-3 product share, HHI, and a risk flag above the configured share.
- Co-purchase overlap between products (Jaccard on buyer sets).
- Retention by payer status (descriptive).
- Furthest onboarding step reached before first purchase.
- Economy per soft currency: sources vs sinks, top transaction types, median balance trend,
  inflation flag.

## Reading product flags

| Flag | Meaning | Look at |
| --- | --- | --- |
| top earner | ≥ 25% of revenue | protect it; note concentration risk |
| exposed but rarely converts | many viewers, conversion under half the median | value, price, how the benefit is explained, whether the prompt appears at a relevant moment |
| converts well but few see it | conversion at or above median, viewers under 10% of active players | placement and timing: introduced too early or too late, buried in a menu |
| high co-purchase overlap | the same players buy both | bundle candidate, or two products duplicating value |

Without `shop_impression` / `ProductViewed` events, low payer conversion cannot be split into
"did not see it" and "did not want it". The report lists that as missing information.

## What this analysis cannot establish alone

- **Price sensitivity.** One price point gives no elasticity. Use Roblox Price Optimization
  (passes and developer products; Roblox splits users into price groups and keeps a new price
  only if total revenue rises; needs roughly 60,000 transactions in 30 days per the docs) or a
  designed price test where policy allows.
- **Regional pricing effects.** Regional pricing (Managed Pricing) adjusts prices by region, on
  by default for passes and opt-in for developer products, never above the base price and at
  most 70% below it. The dashboard's product pages list top regions with adjusted prices. Robux
  per sale therefore varies by region: do not read a lower average transaction value after
  enabling it as "players buying cheaper items". Hard-coded prices in UI will be wrong; that is
  a roblox-ui-design handoff.
- **Cannibalization.** Needs a before/after or holdout around a launch. Overlap is a lead.
- **Balance damage.** Whether a pay-for-power product hurts non-payers shows up as lower
  non-payer retention or round completion after its launch: check with `analyze_cohorts.py
  --split-date` and hand design questions to roblox-economy.

(Platform facts above read from create.roblox.com/docs/production/monetization on 2026-11-30;
re-verify before quoting.)

## Economy inflation

Flag = sources/sinks ratio at or above the threshold (default 1.5) **and** typical balances
growing at or above the weekly threshold (default 10%). Both defaults are proposals: set
`thresholds.inflation_source_sink_ratio` and `thresholds.inflation_weekly_balance_growth` in the
profile. Balances also rise as the player base ages, so confirm with balances at a fixed player
age before handing off to `roblox-economy` (design of sinks and faucet rates is theirs).

## Recommendations must protect players

Recommend: clearer value explanation, better placement at the moment of need, fairer bundles,
removing duplicated products, earnable alternatives, transparent odds.

Never recommend: fake scarcity or countdowns, prompts that interrupt play repeatedly or are hard
to dismiss, disguised ads or prices, pay-to-skip pain created for the purpose, undisclosed
random rewards, or anything aimed at exploiting children. Roblox requires odds disclosure for
paid random items and exposes `PolicyService:GetPolicyInfoForPlayerAsync()`
(`ArePaidRandomItemsRestricted`) for regions where they are restricted. Every monetization
recommendation carries a retention guardrail: if payer conversion rises and retention falls,
the change failed.
