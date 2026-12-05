# Retention analysis

Tool: `scripts/analyze_retention.py` (`--events` for player-level data, `--cohorts` for dashboard
aggregates). Output: pooled Dn with Wilson 95% intervals, per-cohort table, curve and heatmap,
segment tests, and shape observations.

## Definition used

Classic calendar-day retention on first-play cohorts in UTC, the same as Roblox's dashboard:
Dn = share of players who first played on date C and played again on date C+n. Not "within n
days" (rolling) and not "n×24 hours later". State the definition whenever you quote a number.

## Maturity and reporting delay

- A cohort counts toward Dn only when date C+n is fully observed. The script masks immature
  cells; the heatmap draws them grey. The test suite shows that treating them as zero
  understates D7 by more than 10%.
- The final calendar day in an export is usually partial. It is dropped automatically unless
  events run past 23:00 UTC; override with `--last-complete-date`. Add `--reporting-lag-days` if
  your source lags.
- When comparing two periods, compare cohorts with the same maturity (for example D7 of cohorts
  that are all at least 7 days old), never last week's D7 against a week that is still filling in.

## Reading the numbers

- Always quote n and the interval. A D7 of 8% on 150 players has an interval of roughly 5–13%.
- Pool mature cohorts for a headline number; use the per-cohort table to see change over time.
- Shape ratios: D7/D1 shows whether players who return once keep returning (mid-term goals);
  D30/D7 shows long-term stickiness (content depth, social ties, live operations).
- Judge "low" or "high" only against the profile's benchmarks (your targets, the dashboard's
  similar-experience percentiles, or this game's history). Genres differ widely.

## Segments

`--segment device | source | version | region | mode | campaign | creative | variant |
payer_status | acquisition_type | first_week`. Each segment is tested against all others pooled,
with Holm correction across segments. Only segments flagged significant should be called
different. Progression-milestone segments: tag players in your event log (for example a
`version`-like column for "reached level 5 on day 0") and segment on it.

`payer_status` is descriptive only: players who stay are the ones who get the chance to pay.

## Patterns and what they suggest (hypotheses to test)

| Observation | Likely areas |
| --- | --- |
| Low D1 with short first sessions | onboarding friction, slow time-to-fun, loading, mismatched traffic |
| Low D1 with long first sessions | nothing persistent to return to, session ends on a final or frustrating note |
| Healthy D1, steep fall by D7 | early progression wall, difficulty spike, content exhausted in a few sessions |
| Healthy D7, weak D30 | shallow long-term goals, no social or live-ops reasons to return |
| Retention steps up or down on a date | an update, a traffic-mix change, an event (check `update_history`, ads, sources) |
| Paid cohorts far below organic | creative or targeting attracts the wrong players |
| One device far below the rest | performance or controls on that device (hand to roblox-performance / roblox-ui-design) |

## Update impact

`analyze_retention.py --split-date YYYY-MM-DD` and `analyze_cohorts.py --split-date` compare
cohorts that started before and after. Report the difference with its interval and say what else
changed in the same window. Before/after is weaker evidence than an A/B test.

## Aggregate-only workflow

Export the D1/D7/D30 charts or the cohort table, import with `--table cohorts` (long format:
cohort_date, cohort_size, day, retained; or wide: cohort_date, cohort_size, d1, d7, d30), and run
with `--cohorts ... --last-complete-date`. Segment breakdowns then depend on the dashboard's own
breakdown exports.
