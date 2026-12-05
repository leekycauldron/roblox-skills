---
name: roblox-analytics
description: Roblox game analytics, user acquisition, retention, monetization and profitability analysis. Use when asked to instrument AnalyticsService events, audit tracking, analyse Creator Dashboard or Ads Manager exports, find onboarding or funnel bottlenecks, analyse retention cohorts, payer conversion, ARPDAU, product revenue or economy inflation, judge ad creatives, ROAS or an ad budget change, design or evaluate an A/B test, forecast revenue, break-even DAU, payback or cash runway, detect metric anomalies, research competitors and rank game opportunities, or write daily, weekly, launch or studio portfolio performance reports. Works from manual CSV exports when no API access exists.
license: Proprietary - internal use only
metadata:
  version: "1.0.0"
---

# Roblox Analytics

Measure what players do, find where the experience loses them or loses money, and say what to
change, with the evidence and its uncertainty. The business goal is **sustainable profit**, not
visits, CCU or engagement for their own sake.

Analysis scripts need Python 3.10+ (standard library only; matplotlib optional for charts, openpyxl optional for .xlsx). Luau modules need Roblox Studio. Network access only for the optional API fetchers.

All paths below are relative to this skill's folder (the directory containing this file).
Run scripts as `python <skill-folder>/scripts/<name>.py`; every script has `--help`.

## Ground rules (always apply)

1. **Read-only by default.** Never change production analytics, prices, ad budgets or publishing
   settings. Recommend; a human acts. Edit game scripts only in Instrument mode and only after
   the plan is approved.
2. **No invented numbers.** Platform fees, DevEx rates, ad prices and benchmarks are never taken
   from memory. They come from the game profile's `assumptions` / `benchmarks`, each with a
   source and date, looked up in official docs (see `references/financial-modeling.md`).
3. **Hypotheses are not causes.** Report what was observed, the competing explanations, a
   confidence level and how to test it. Correlation and before/after changes are leads.
4. **Respect sample size and maturity.** Give n and an interval with every rate. Never compare an
   immature D7/D30 cohort with a mature one. "Insufficient data" is a valid answer.
5. **Keep the units apart.** CCU ≠ DAU ≠ visits ≠ unique players. Gross Robux ≠ earned Robux ≠
   USD-equivalent ≠ cash received. Never deduct the platform fee twice.
6. **Official vs estimate.** Label every figure: official Roblox data, own instrumentation,
   third-party sampled data, or modelled estimate. Public CCU and visits are not revenue.
7. **Privacy.** Aggregates only; no names, chat, voice or inferred personal traits; no uploading
   data to unauthorised services; never print or store API keys. See
   `references/privacy-and-compliance.md`.
8. **No exploitative monetization.** Never recommend deceptive UI, artificial urgency, coercive
   prompts, undisclosed random purchases or tactics aimed at children.

## Step 0: establish context (every task)

1. **Game profile.** Find or create `game_profile.json` for the experience
   (`schemas/game_profile.json`; start from `templates/game_profile.template.json`). It holds
   genre, core loop, expected session length, products, costs, update history, benchmarks,
   funnels, assumptions and forecast inputs. Ask the user for what is missing; do not fill gaps
   with generic benchmarks. A racing game, an incremental simulator, a hero shooter and a social
   hangout have different normal values.
2. **Find the data that actually exists** (in this order; details in `references/roblox-analytics.md`):
   - Files the user already has: Creator Dashboard CSV exports, Ads Manager reports, sales CSV,
     spreadsheets, their own event-backend exports.
   - Official API: `scripts/fetch_roblox_analytics.py` (Open Cloud Analytics Query API) if the
     owner provides a key in `ROBLOX_ANALYTICS_API_KEY`. Never ask for the key in chat.
   - Roblox Studio MCP, if connected: it can read and edit the place and run Luau. **It does not
     give access to Creator Dashboard analytics.** Check what tools exist before assuming any.
   - For a read-only Creator Dashboard review, use a browser where the user is already signed in.
     Set the funnel, filters and date range in the dashboard and verify what is displayed. Some
     funnel views reflect those settings in URL parameters such as `tab`, `filter_CustomField1`,
     `rangeType`, `minTime` and `maxTime`. Use the dashboard controls if a link does not reproduce
     the view. Treat the recent records in **View Events** as tracking examples and use aggregate
     funnel data for rates and drop-offs.
   - Public competitor data: `scripts/competitor_snapshot.py`.
   - If none is available, ask for manual exports and say exactly which charts to export.
3. **Import and validate** data files through `scripts/import_analytics.py` before analysing.
   Read `import_quality.md` and resolve or disclose every warning. Record the filters and dates
   for any metrics read directly from the dashboard.
4. **Inspect the player flow before recommending changes.** For each drop-off you report,
   read the project's `AGENTS.md` or `CLAUDE.md`, relevant project docs and the source for that
   step. Check what players see, what they can do and how long they wait. If the source leaves
   the behaviour unclear and Studio MCP is connected, play through the step and capture it.
   - Confirm whether the proposed change already exists. If it does, investigate its defaults,
     discoverability and instrumentation before recommending a change.
   - Compare the metric window with the place's published version history and the repository's
     commit history. Identify the published build or builds the data covers. If a release falls
     within the window, split the data by release when possible or disclose the mixed window.
   - Record tracking gaps for unmeasured behaviour, such as an important button with no event.

## Modes

| Mode | Use when | Start with |
| --- | --- | --- |
| Instrument | adding or changing tracking in a place | `references/instrumentation.md` |
| Audit | judging existing tracking quality | `scripts/validate_event_catalog.py --audit-events` |
| Diagnose | "why is this underperforming?" | `scripts/generate_report.py` |
| Optimize | "what should we change?" | Diagnose, then the relevant `analyze_*.py` |
| Experiment | designing or reading an A/B test | `scripts/analyze_experiments.py` |
| Forecast | revenue, profit, break-even, runway | `scripts/forecast_revenue.py` |
| Research | market and competitors | `references/competitor-research.md` |
| Report | daily / weekly / launch / portfolio | `scripts/generate_report.py` |

### Instrument

Read `references/instrumentation.md` first. In short:

1. If Roblox's own `rbx-instrument-analytics` Studio skill is available, use it to inventory the
   place; this skill adds the catalog, validation, de-duplication and rate budgeting.
2. Write the event catalog as JSON (`schemas/event_schema.json`, example in
   `examples/analytics_catalog.example.json`). Do not re-log what Roblox dashboards already
   provide (joins, sessions, retention, Robux revenue).
3. `python scripts/validate_event_catalog.py --catalog catalog.json --emit-luau AnalyticsCatalog.luau`
4. Add `scripts/analytics_instrumentation.luau` as a server ModuleScript and call it from
   server code after each action has succeeded. Economic events are server-only.
5. Validate in Studio with `scripts/event_validator.luau` (`Validator.validate(catalog)` and
   `Validator.selfTest(Analytics)`), then in the published place with the dashboard's
   **View Events** tool. Events are not recorded from Studio playtests.

### Audit

`python scripts/validate_event_catalog.py --catalog catalog.json --audit-events data/events.csv`
reports limit usage, naming and privacy violations, events logged but undeclared, declared but
never seen, and unknown currencies. Combine with `import_quality.md` (duplicates, gaps) and
`scripts/detect_anomalies.py` (instrumented metrics collapsing while platform metrics stay
normal means broken tracking, not player behaviour). With Studio MCP, search the place's
scripts for `AnalyticsService` calls made from client code or before an action succeeds.

### Diagnose and Optimize

```
python scripts/generate_report.py --profile game_profile.json --data data/ --kind weekly --out reports/
```

`data/` holds any of `events.csv`, `daily.csv`, `ads.csv`. The report runs every analysis and
matches metric patterns to hypotheses (`references/metric-definitions.md` lists the patterns).
Then drill down with the specific tool:

| Question | Command |
| --- | --- |
| Where do new players drop? | `analyze_funnels.py --events data/events.csv --profile game_profile.json [--segment device]` |
| Is retention weak, and for whom? | `analyze_retention.py --events data/events.csv [--segment source]` (or `--cohorts` for dashboard aggregates) |
| Did the update help? Paid vs organic? | `analyze_cohorts.py --events data/events.csv --split-date YYYY-MM-DD` / `--segment acquisition_type` |
| Which products work? Is the economy inflating? | `analyze_monetization.py --events data/events.csv --profile game_profile.json` |
| Which creatives bring players who stay and pay? | `analyze_advertising.py --ads data/ads.csv --events data/events.csv --profile game_profile.json --by creative` |
| Is a bigger ad budget justified? | add `--proposed-daily-budget N` |
| Did something break or spike? | `detect_anomalies.py --daily data/daily.csv --profile game_profile.json` |

Fix order: a leak early in the funnel outranks everything after it. If players leave before
their first race, look at onboarding and waiting time before recommending more cosmetics.

For each recommended change, cite the source file or screen inspected in Step 0, describe
the current behaviour and explain how it could contribute to the measured drop-off.

### Experiment

1. Write a spec (`schemas/experiment_schema.json`, `templates/experiment-report.md`).
2. `python scripts/analyze_experiments.py design --spec exp.json` gives users per arm and
   duration. If it cannot reach the sample in the allowed time, change the design; do not
   run an underpowered test and hope.
3. Implement with Roblox Experiments / thumbnail personalization / Price Optimization where they
   fit, otherwise `scripts/experiment_assignment.luau` (stable, server-side).
4. `python scripts/analyze_experiments.py evaluate --spec exp.json --data exp_users.csv`
   Use `--interim` for a planned early look. Verdicts: `treatment_wins`, `treatment_loses`,
   `no_meaningful_effect`, `inconclusive`, `inconclusive_keep_running`, `do_not_ship`, `invalid`.
   Report the verdict the tool gives. Never stop because a favourable number appeared.

Details and pitfalls: `references/experimentation.md`.

### Forecast

Fill `forecast` and `assumptions` in the profile, then
`python scripts/forecast_revenue.py --profile game_profile.json --out reports/`.
Output: conservative / base / optimistic scenarios, monthly gross and earned Robux,
USD-equivalent, cash received after payout delays, operating profit, contribution margin,
break-even DAU, break-even CPA, ad payback, cash runway and a sensitivity table.
Never extrapolate from a single good day (`inputs_observation_days` under 14 triggers a warning).
See `references/financial-modeling.md`.

### Research

Follow `references/competitor-research.md`: build a watchlist including declining and failed
experiences, snapshot public stats over time (`scripts/competitor_snapshot.py`), record every
statistic with source, date and reliability, then rank with
`python scripts/score_opportunities.py --in opportunities.json`. Never call a niche unoccupied
without showing the search that supports it.

### Report

- Experience: `generate_report.py --profile ... --data ... --kind daily|weekly|launch --out reports/`
- Studio: `generate_report.py --portfolio studio_portfolio.json --out reports/`

Every substantive report has the 14 sections in `templates/weekly-performance.md`. Lead with
decisions. Cut any statistic that does not support one.

## Interpreting uncertainty

- A rate without n and an interval is not a finding. Intervals that overlap heavily mean "no
  detectable difference", not "the same".
- p < 0.05 after many comparisons is expected by chance; the tools apply Holm correction, so
  use their adjusted values.
- A non-significant result is not proof of no effect: compare the interval with the smallest
  effect that would matter.
- Before/after comparisons carry everything else that changed on those dates.
- Payers retain better largely because engaged players buy; that does not show purchases cause
  retention.
- Third-party revenue figures are models built on public CCU. Treat them as order-of-magnitude.

## Comparing before and after a change

1. Record the change in `update_history` (date, version, label) before shipping.
2. Prefer an A/B test. If impossible, compare cohorts that started after the change with those
   before (`analyze_cohorts.py --split-date`), on mature windows only, and list what else changed.
3. State the result as an estimate with an interval and the acceptance criterion it was judged
   against.

## Working with other Roblox skills

This skill measures outcomes, finds problems and verifies whether changes worked. It does not
design the fix when another skill owns the discipline:

| Problem found | Hand off to |
| --- | --- |
| Economy inflation, progression walls, weak return incentives, pricing structure | `roblox-economy` |
| Core loop not engaging, slow time-to-fun | `roblox-game-feel` |
| Unclear onboarding UI, poor shop presentation, thumbnails | `roblox-ui-design` |
| Map flow, spawn-to-action distance | `roblox-level-design` |
| Suspected bugs, exploits, broken events | `roblox-qa` |
| Loading time, crashes, frame rate | `roblox-performance` |

A handoff contains: the evidence, the relevant metrics with n, the suspected causes marked as
untested, and measurable acceptance criteria. `generate_report.py` writes these under
"Handoffs to other studio skills". After the other skill ships its change, this skill measures
whether the acceptance criteria were met.

## Optional portfolio funding criteria

For a portfolio that tracks established experiences separately from longer-term projects,
`track2_gate` can evaluate funding criteria provided by the owner. Report the outcome only
against the configured criteria. Label criteria marked `proposed_assumption` as proposals.
For an example with fictional data, see `templates/studio_portfolio.example.json`.

## Reference map (read only what the task needs)

| File | Read when |
| --- | --- |
| `references/roblox-analytics.md` | finding data: dashboards, exports, the Query API, what Studio MCP can and cannot do |
| `references/instrumentation.md` | adding or auditing events; Luau module API; limits |
| `references/metric-definitions.md` | exact formulas, denominators, diagnostic patterns |
| `references/retention-analysis.md` | cohorts, maturity, interpreting curves |
| `references/funnel-analysis.md` | defining funnels, bottleneck ranking, pitfalls |
| `references/cohort-analysis.md` | segment comparisons, update impact |
| `references/monetization-analysis.md` | products, payers, economy, ethics |
| `references/advertising-analysis.md` | Ads Manager data, attribution, recommendation rules |
| `references/discovery-analysis.md` | QPTR, recommendation signals, what is confirmed vs inferred |
| `references/experimentation.md` | A/B design, peeking, guardrails, Roblox's built-in tools |
| `references/competitor-research.md` | market research workflow, third-party platforms and their reliability |
| `references/financial-modeling.md` | fees, DevEx, cash timing, break-even, where to look up current rates |
| `references/privacy-and-compliance.md` | what may be collected, stored and shared |

Tests: `python -m unittest discover -s tests` (synthetic scenarios; see `tests/README.md`).
Known limitations: `README.md`.
