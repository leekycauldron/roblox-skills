# Funnel analysis

Tool: `scripts/analyze_funnels.py`. Finds where players leave, how long each stage takes, which
segments differ, and which step is the highest-impact bottleneck.

## Defining a funnel

In the game profile:

```json
"funnels": [{
  "name": "new_player", "window_hours": 24,
  "steps": [
    {"name": "Joined",           "where": {"event": "funnel_step", "funnel": "onboarding", "step": 1}},
    {"name": "First action",     "where": {"event": "funnel_step", "funnel": "onboarding", "step": 2}},
    {"name": "First reward",     "where": {"event": "funnel_step", "funnel": "onboarding", "step": 3}},
    {"name": "First upgrade",    "where": {"event": "funnel_step", "funnel": "onboarding", "step": 4}},
    {"name": "Round complete",   "where": {"event": "round_complete"}},
    {"name": "Saw shop",         "where": {"event": "shop_impression"}, "expected_low": true},
    {"name": "First purchase",   "where": {"event": "purchase"}, "expected_low": true},
    {"name": "Returned another day", "special": "returned_another_day", "within_days": 7, "expected_low": true}
  ]
}]
```

- `where` matches columns of the events table. Steps are strictly ordered: a step counts only
  after the previous one, inside `window_hours` of the first step.
- Mark steps where a low rate is normal (`expected_low`): purchases, returning another day. They
  are reported but not ranked as bottlenecks.
- With no definition the script auto-detects the largest `funnel_step` funnel.
- `--autocomplete-skipped` reproduces Roblox's dashboard rule (a later step implies the earlier
  ones). Strict ordering is the default because it exposes instrumentation gaps.
- Top of funnel (impression → join) comes from Roblox acquisition data, not events. Analyse it
  with `--steps-csv` (step_name, users[, segment]) built from dashboard exports, and note that
  impressions are counts, not unique players.

## What is calculated

Per step: users, share of start, step conversion with a Wilson interval, players lost, median
and p90 time from the previous step. Overall: completion rate and median completion time.
Players whose observation window is incomplete are excluded and counted, so recent joiners do
not depress later steps.

**Bottleneck ranking.** Among ordinary steps with enough players, lowest step conversion first.
For each, the script estimates extra completions if that step were lifted to the median of the
other steps, holding later conversions fixed (usually optimistic; say so).

**Segments** (`--segment device|source|version|...`): each segment's step conversion is tested
against the rest, Holm-adjusted across all tests. A device that loses 40 points at one step
points at a device-specific problem rather than a design problem.

**Versions.** Segment by `version`, or run the funnel separately on cohorts before and after a
release, to see which step moved.

## Reading results

- Fix the earliest large leak first: everything downstream multiplies through it.
- A drop tells you **where**, not **why**. Typical competing explanations for one bad step:
  the step is confusing; something before it is slow or crashes; the event fires late or not at
  all for some players; the traffic was never going to stay.
- Use the time-between-steps figures: a long median before a step suggests waiting or confusion;
  a very short one with a big drop suggests an immediate blocker.
- A step with conversion above 100% of the previous, or a sudden collapse to near zero while DAU
  is normal, is an instrumentation fault (`detect_anomalies.py` classifies this).
- Check sample sizes: steps flagged "low sample" are indicative only.

## Roblox funnel dashboard

Funnel events logged through `AnalyticsService` appear in the Creator Dashboard with breakdowns
by age group, gender, platform and custom fields, and are queryable through the Analytics Query
API (`FunnelUserTotalCount`, `FunnelUserChurnRate`, dimensions `FunnelName`, `FunnelStep`).
Export those step counts into `--steps-csv` when no event log exists.
