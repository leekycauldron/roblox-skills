# Rapid game validation

Every Track 1 plan carries a lightweight validation strategy (plan section H). Its purpose is to find
promising games quickly and stop spending on the others, not to justify continued investment.

## What to settle during planning

Only the founder can supply the first three. Ask them together, late in planning:

1. **Acquisition budget**: how much they will spend on the first test (`budgets.validation.ad_spend`).
2. **Window**: seven days at most (`window_days`); shorter is fine.
3. **Decision rule**: what result means scale, run one more improvement cycle, or move to maintenance
   mode (`brief.success_criteria`).

You supply, as ASSUMED:

4. **Advertising hypothesis**: who will click, on what promise, and why the game can pay it back.
5. **Two or three thumbnail or icon concepts** built on the game's one clippable moment.
6. **The first-session funnel**: ordered steps from join to the first repeat of the loop.
7. **The events** that measure that funnel.

## Do not invent thresholds

There is no universal number that makes a Roblox game a success, and this skill does not carry
benchmarks. In order of preference:

1. The founder's own thresholds, recorded in their words and labelled as their judgment.
2. The founder's own earlier games, from Creator Dashboard exports, with the date.
3. Comparable games or official Roblox guidance found by research, each with source and date
   (`references/competitive-research.md`). The `roblox-analytics` skill keeps benchmarks in the game
   profile with source and date and will not use them from memory either.

If none exists, the plan says: "No benchmark available; the decision is the founder's judgment against
these observed numbers", and lists what will be observed.

## What can be measured, and how well

| Metric | Source | Caveat |
|---|---|---|
| Impressions, click-through, cost per play | Ads Manager report | Available during the test |
| Average session time, visits | Creator Dashboard | Available within a day |
| First-session funnel conversion | Custom events (AnalyticsService) | Only after publishing; events are not recorded from Studio playtests |
| D1 retention | Creator Dashboard | Needs the cohort to be a day old; noisy on small cohorts |
| D7 retention | Creator Dashboard | Usually outside a first test; do not wait for it |
| Payer conversion, revenue | Dashboard, sales export | Often too few payers in a first test to read a rate |
| Revenue against acquisition cost | Economy and analytics skills' ad models | Scenario, not a forecast |

**Sample size.** A rate measured on n players has an approximate 95% margin of
`1.96 * sqrt(p * (1 - p) / n)`. At p = 0.2 that is about ±8 points with 100 players, ±4 with 400, ±2.5
with 1,000. State the expected n for the budget (budget divided by an observed or researched cost per
play; if unknown, say unknown) and which metrics will therefore be directional only. Session time and
funnel completion are readable on small samples sooner than retention and payer rates.

## Decision rule shape

Write it as three explicit branches, using the founder's numbers:

- **Scale** (increase spend): when ..., and only after ...
- **Iterate** (one more improvement cycle, then re-test): when ...
- **Maintenance mode** (stop investing; leave it published): when ...

Plus what happens when the data is too thin to tell: usually a small top-up of the same test rather
than a decision. If the founder gives only one or two branches, record those and state which is unset.

## What the build must include for the test to work

- The funnel events, fired on the server after each action succeeds, in a validated catalog
  (`roblox-analytics`, Instrument mode).
- At least one working product, so payer conversion can exist at all.
- Persistence, so D1 can exist at all.
- The clippable moment, polished, because the thumbnail and the ad depend on it.

## What stays with the founder

Publishing, creating passes and products in the Creator Hub, uploading thumbnails, starting and paying
for ads, exporting dashboard data, and the scale / iterate / stop decision. The execution session
prepares all of it and performs none of it. After the test, `roblox-analytics` (Diagnose or Report mode)
reads the exports and names which specialist owns each problem it finds.
