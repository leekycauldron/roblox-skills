# Cohort analysis

Tool: `scripts/analyze_cohorts.py`. Compares groups of players on retention (D1, D7, D30),
7-day payer conversion, first-session length, active days in the first week and cumulative
revenue per user at D0, D1, D3, D7, D14, D30.

## Choosing cohorts

| Cohort by | Flag | Answers |
| --- | --- | --- |
| First-play date / week | `--segment first_week` | is quality changing over time? |
| Acquisition source | `--segment source` | which traffic stays and pays? |
| Paid vs organic | `--segment acquisition_type` (default) | are bought players worth it? |
| Device | `--segment device` | platform-specific problems |
| Game version | `--segment version` or `--split-date` | did an update help? |
| Game mode | `--segment mode` | which mode holds players? |
| Experiment variant | `--segment variant` | sanity check; use `analyze_experiments.py` for decisions |
| Region | `--segment region` | regional aggregates only, where available |
| Purchase status | `--segment payer_status` (in `analyze_retention.py`) | descriptive only |
| Progression milestone | a column you add to the event log | does reaching X predict staying? (prediction, not cause) |

## Rules the tool enforces

- **Maturity.** Each metric uses only players observed for its whole window (D7 revenue per user
  uses players at least 7 days old). The cumulative revenue chart therefore has a different n at
  each point; the table prints it.
- **Baseline.** Comparisons are against one baseline (`--baseline`; default organic, the
  "before" group, or the largest cohort).
- **Multiple comparisons.** All tests in a run are Holm-adjusted. Read the "Significant" column,
  not raw p-values.
- **Heavy tails.** Revenue per user is tested with Welch's t and given a bootstrap interval,
  because a few large spenders dominate. With few payers the interval will be wide: that is the
  honest answer.
- **Minimum size.** Groups under 50 mature players are shown but not tested.

## Interpreting differences

Cohorts differ in who is in them, not only in the factor that names them. Paid players may skew
to one device or country; players who joined after an update also joined in a different season
and from different sources. So:

1. Check whether the mix (device, source, region) differs between the cohorts.
2. For update impact, list everything else that changed on those dates.
3. Where the decision matters, confirm with a controlled experiment.

## Paid versus organic

Typical readings (each still a hypothesis):

- Paid D1 near organic D1: the creative brings players like your organic ones; cost is the only
  question.
- Paid D1 far below organic: the creative or targeting attracts the wrong audience
  (`analyze_advertising.py --by creative` shows which).
- Both low: the experience leaks; buying traffic will not fix it.

## Update-related changes

`--split-date` reports each metric before and from the date with intervals. A real improvement
shows in cohorts that **started** after the update; a lift in DAU alone can be returning players
checking the update once. Give it at least one full week either side so weekdays balance.
