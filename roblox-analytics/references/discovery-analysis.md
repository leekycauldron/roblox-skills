# Discovery analysis

How an experience's performance relates to Roblox's organic discovery. Three kinds of statement
appear in this file and must stay separate in every report:

- **Confirmed**: stated in official Roblox documentation (read 2026-11-30; re-verify).
- **Inferred**: a relationship seen in this experience's own data.
- **Speculative**: an explanation with no direct evidence. Label it or leave it out.

Never state recommendation-algorithm weights, thresholds or "the algorithm wants X" beyond the
confirmed list. Roblox does not publish them.

## Confirmed platform guidance

Source: `https://create.roblox.com/docs/discovery` and the Acquisition analytics page.

- Signals Roblox names for Home recommendations, in its stated order of importance:
  most important are **play-through rate**, **first-play bounce rate**, **play days per user**
  and **playtime per user**; also important are **intentional co-play days per user**,
  **qualified play sessions per user**, **spend days per user** and **Robux spent per user**.
- Play-through rate: how often users play after seeing the experience in Recommended for You.
- First-play bounce rate is a negative signal, reported in buckets (under 60 s, 61–180 s).
- A "qualified play" is a meaningful play session. **No numeric threshold is published.**
- A custom thumbnail is required to receive Home recommendation impressions.
- The Acquisition dashboard splits new and returning users across traffic sources (including Home
  recommendations, Search, Charts, sponsored and search ads, teleports and a catch-all for
  unattributed or external traffic; read the current list on the dashboard).
- Thumbnail personalization: up to 5 active thumbnails; Roblox allocates traffic by QPTR per
  user group and re-allocates regularly; under about 1,000 DAU results may not be meaningful.
- The Analytics Query API exposes Home-recommendation signal metrics (names beginning `RFY`,
  for example `RFYPlayThroughRate`) and conversion metrics (`ClickCVR`, `ImpressionCVR`,
  `EndToEndCVR`, `QualifiedEndToEndCVR`).

## What to analyse

| Question | Data | How |
| --- | --- | --- |
| Is exposure the limit, or conversion? | impressions, QPTR by day | `daily.csv`; `detect_anomalies.py`; the report's "high impressions, low QPTR" pattern |
| Which sources bring players who stay? | new users, D1 by source | `analyze_cohorts.py --segment source` or dashboard breakdowns |
| Did an update change organic exposure? | impressions and Home-recommendation new users before/after | daily series with `update_history`; at least 2 weeks each side |
| Are we buying traffic that hurts our signals? | paid vs organic first-session length and D1 | `analyze_advertising.py --events` |
| Do thumbnails differ? | QPTR and first-session length per thumbnail | thumbnail personalization results; `analyze_advertising.py --by creative` for sponsored |

## Inferred relationships: how to state them

Write: "In the 3 weeks after v1.4, D1 rose from 22% to 31% and Home-recommendation impressions
rose 40% (own dashboard data). Roblox lists play days per user as a recommendation signal, so
the retention gain is a plausible contributor. Seasonality and the concurrent ad pause were not
controlled for."

Do not write: "Improving D1 by 9 points increases impressions by 40%."

Checks before inferring anything:

1. Did total platform traffic move (holiday, platform event)? Compare with your other
   experiences or tracked competitors (`competitor_snapshot.py` history).
2. Did paid spend change? Ads change both the audience mix and the engagement signals.
3. Is the series long enough for weekday effects (two full weeks each side)?
4. Is the metric final? The newest days are often provisional (`Projected` status in the API).

## Practical order of work

The confirmed signals are the same things this skill already measures: getting players into
play, keeping first sessions from bouncing, bringing them back on more days, and spend.
Diagnose with the standard report; treat discovery as a consequence to monitor, not a system to
game. Tactics that inflate a signal without real engagement (bait thumbnails, forced AFK time)
show up as worse bounce and retention figures and are outside what this skill recommends.
