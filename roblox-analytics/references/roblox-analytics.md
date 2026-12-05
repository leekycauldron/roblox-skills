# Roblox analytics data sources

Facts below were checked against official Roblox documentation on **2026-11-30**. Roblox changes
these surfaces often: re-open the linked page before relying on a detail. Items marked
*(unverified)* could not be confirmed from an official page.

## What exists and how to get data out

| Source | What it has | How to get it | Official? |
| --- | --- | --- | --- |
| Creator Dashboard analytics | DAU, new users, sessions, session time, D1/D7/D30 retention and cohorts, revenue, payer conversion, ARPPU, ARPDAU, acquisition sources, impressions, QPTR, demographics, benchmarks, funnels, economy, custom events | **Export** button on each chart writes a CSV of timestamps and values | Official |
| Sales data CSV (Transactions) | per-sale rows; "Revenue" is Robux received after fees; UTC; refreshed about every 48 h | download from the dashboard | Official |
| Open Cloud **Analytics Query API** (beta) | the same aggregated metrics, with breakdowns and filters | `scripts/fetch_roblox_analytics.py` with an API key holding `universe.analytics:read` | Official |
| Ads Manager reports | spend, impressions, clicks, CTR, CPC, CPM, plays, CPP, play rate, 7D playtime (est.), 30D Robux earnings (est.) | Ads Manager UI; sponsored-ads impressions/clicks/spend also via the Query API | Official |
| `AnalyticsService` events | your own economy / funnel / journey / custom / progression events, shown in dashboards | instrument the place (`references/instrumentation.md`) | Official |
| Own event backend | raw player-level events | the optional `sink` of `analytics_instrumentation.luau`, sent with HttpService to a backend you control | Yours |
| Public game endpoints | CCU, visits, favourites, votes, pass prices for any experience | `scripts/competitor_snapshot.py` | Public, not a stable documented API |
| Third-party trackers | sampled history of public stats, modelled revenue | see `references/competitor-research.md` | Third-party |

**Raw player-level events cannot be exported from the Creator Dashboard.** Funnel segmentation,
cohort revenue and per-creative retention in this skill need either the dashboard's own
breakdowns (aggregate) or your own event log. Every script states which input it needs and
degrades to aggregates where it can.

## Roblox Studio MCP: what it can and cannot do

Verified in this environment (tool list of the Studio MCP server):

- Can: read and edit the place (scripts, instances), run Luau (`execute_luau`), start/stop
  playtests, read console output, fetch official docs pages (`http_get`, allow-listed to
  create.roblox.com/docs), call Open Cloud endpoints the session is permitted to use
  (`open_cloud_invoke`), load Roblox's own skills such as `rbx-instrument-analytics`.
- Cannot: read Creator Dashboard analytics, Ads Manager data or revenue. Do not claim otherwise.
- `open_cloud_invoke` may reach the Analytics Query API only if the session has been granted
  that scope; check with the `rbx-permissions` skill and never work around a 403.
- HttpService calls from `execute_luau` may be blocked in play mode ("Assistant HTTP permissions
  are not configured"); they worked in edit mode when tested.
- Several agents may share one Studio. Do not stop a playtest you did not start.

Always list the tools actually connected before planning around one.

## Creator Dashboard facts worth knowing

- Full KPI access needs more than 10 DAU and 10 play-hours for 7 consecutive days; benchmark
  comparisons need 100+ DAU. Below that, charts are empty: that is a threshold, not zero.
- Benchmarks compare with "games with similar players", falling back to genre, then all
  experiences, shown as a 50th–90th percentile band. They are the best source for the profile's
  `benchmarks` block: copy the percentile values with the date.
- Retention: users who first played on a date and returned exactly 1, 7 or 30 days later. The most
  recent dates on D7/D30 charts are empty until they mature.
- Custom/economy/funnel charts appear about 24 h after the first event; **View Events** shows
  events in near real time for validation.
- Event dashboards keep data 90 days after the last event received.
- Analytics Home can watch up to 9 experiences; custom dashboards and real-time alerts exist.
- Dashboard time zone and exact data delay are not stated in the docs *(unverified)*. The Query
  API always buckets in UTC. Treat the last 1–2 days as provisional.

Docs: `https://create.roblox.com/docs/production/analytics/analytics-dashboard`,
`.../production/analytics/retention`, `.../monetization`, `.../acquisition`, `.../event-types`.

## Analytics Query API (official, beta)

`POST https://apis.roblox.com/analytics-query-api/v1/universes/{universeId}/metrics` with header
`x-api-key`. Body: `metric`, `granularity` (`OneDay`, `OneWeek`, `OneMonth`, `None`; finer for
performance metrics), `startTime` (inclusive) and `endTime` (exclusive) as RFC 3339, optional
`breakdown`, `filter`, `limit`. Slow queries return 202 with a `path` to poll. Data points can
carry a status: `Valid`, `Projected` (may change) or `NotStatisticallySignificant`.

- Limits: 30 metric queries per minute; polling 3,000 per minute; standard metrics go back up to
  4 years, performance metrics 28 days; ranges over 2 years need weekly or coarser buckets.
- Metric names used by the fetcher's default set: `DailyActiveUsers`, `DailyRevenue`, `Visits`
  (labelled Sessions), `ForwardD1Retention`, `ForwardD7Retention`, `ForwardD30Retention`,
  `PayingUsersCVR`, `AverageRevenuePerUser` (labelled ARPDAU). Others exist (funnel, thumbnail,
  Home-recommendation `RFY*`, sponsored-ads metrics): see the metrics page.
- The key is created by the experience owner in Creator Dashboard > Credentials. This skill
  reads it only from the `ROBLOX_ANALYTICS_API_KEY` environment variable.

Docs: `https://create.roblox.com/docs/cloud/guides/analytics` and `.../cloud/guides/analytics/metrics`.

## Requesting manual exports

When nothing automated is available, ask for exactly this, for a stated date range in UTC:

1. Engagement: DAU, new users, sessions, average session time (one CSV each).
2. Retention: D1, D7, D30 charts and the daily cohort table.
3. Monetization: revenue, paying users, payer conversion, ARPPU, ARPDAU; product and pass tables.
4. Acquisition: impressions, QPTR, new users by source.
5. Ads Manager: campaign, ad set and ad level tables with all columns.
6. Any custom funnel/economy charts in use.

Then: `python scripts/import_analytics.py --table daily --in *.csv --out data/daily.csv`
(several single-metric exports merge on date). Unknown headers are reported; map them with
`--map`. State in the report that data came from manual exports and when they were taken.
