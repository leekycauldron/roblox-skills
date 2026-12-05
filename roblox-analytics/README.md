# roblox-analytics

An agent skill that turns a coding agent into a Roblox game analyst: instrumentation, data
ingestion, retention, funnels, cohorts, monetization, advertising, experiments, forecasting,
anomaly detection, competitor research and decision-oriented reports. Use a separate profile for
each experience.

The agent-facing instructions are in `SKILL.md`. This file is for people installing and
maintaining the skill.

## Install

The folder name must stay `roblox-analytics` (it matches the skill's `name`).

**Claude Code** (personal, all projects):

```powershell
Copy-Item -Recurse .\roblox-analytics "$env:USERPROFILE\.claude\skills\roblox-analytics"
```

or per project: copy to `<project>\.claude\skills\roblox-analytics`. Invoke with
`/roblox-analytics`, or let Claude load it when a request matches the description.

**OpenAI Codex** (user scope):

```powershell
Copy-Item -Recurse .\roblox-analytics "$env:USERPROFILE\.agents\skills\roblox-analytics"
```

or per repository: `<repo>\.agents\skills\roblox-analytics`. Restart Codex; invoke with
`$roblox-analytics` or `/skills`. `agents/openai.yaml` supplies the display name.

**Requirements:** Python 3.10 or newer. The analysis scripts use only the standard library.
Optional: `matplotlib` (charts; without it scripts still write JSON and Markdown), `openpyxl`
(reading `.xlsx`), `tzdata` (IANA time-zone names on Windows; UTC and numeric offsets work
without it).

**Check the install:**

```powershell
python -m unittest discover -s tests
```

## Roblox Studio MCP

Studio MCP is optional. With it connected the agent can:

- inspect the place's scripts for existing `AnalyticsService` calls (audit),
- add `scripts/analytics_instrumentation.luau`, `scripts/event_validator.luau`,
  `scripts/experiment_assignment.luau` and the generated `AnalyticsCatalog` as ModuleScripts
  under ServerScriptService (instrument, after you approve the plan),
- run `EventValidator.validate(catalog)` and `EventValidator.selfTest(Analytics)` with
  `execute_luau`,
- read Roblox's documentation pages and load Roblox's own `rbx-instrument-analytics` skill.

Studio MCP does **not** provide Creator Dashboard analytics, Ads Manager data or revenue. Those
come from CSV exports or the Open Cloud Analytics Query API (`scripts/fetch_roblox_analytics.py`,
key in `ROBLOX_ANALYTICS_API_KEY`). If several agents share one Studio, they must not stop each
other's playtests.

## What is in the folder

| Path | Contents |
| --- | --- |
| `SKILL.md` | agent instructions: modes, commands, rules |
| `references/` | 13 topic guides loaded on demand |
| `scripts/*.py` | 15 command-line tools; shared code in `scripts/ralib/` |
| `scripts/*.luau` | instrumentation module, catalog validator + self-test, experiment assignment |
| `schemas/` | game profile, event catalog, dataset tables, experiment spec, studio portfolio |
| `templates/` | report templates, blank game profile, example opportunity and portfolio files |
| `examples/` | Example event catalogs and instructions to generate synthetic analyses |
| `tests/` | synthetic data generator and unit/scenario tests |

### Tools

| Script | Purpose |
| --- | --- |
| `import_analytics.py` | normalize and validate CSV/JSON/XLSX exports into canonical tables |
| `fetch_roblox_analytics.py` | download daily metrics from the official Analytics Query API |
| `competitor_snapshot.py` | snapshot public stats of any experiences into a growing CSV |
| `validate_event_catalog.py` | check an event catalog against Roblox limits; emit the Luau catalog; audit an event log |
| `analyze_retention.py` | cohort retention with maturity masking and intervals |
| `analyze_funnels.py` | step conversion, timing, segment differences, bottleneck ranking |
| `analyze_cohorts.py` | segment and before/after comparisons with multiple-testing correction |
| `analyze_monetization.py` | payer and product metrics, concentration, economy inflation |
| `analyze_advertising.py` | per-creative/campaign economics, attribution checks, recommendations, budget scenarios |
| `analyze_experiments.py` | A/B test design and evaluation |
| `forecast_revenue.py` | scenarios, profit, cash flow, break-even, sensitivity |
| `detect_anomalies.py` | weekday-aware anomaly detection with severity and classification |
| `score_opportunities.py` | weighted ranking of market opportunities with evidence checks |
| `analyze_portfolio.py` | studio profit, concentration, return per hour, Track 2 gate |
| `generate_report.py` | the 14-section experience report, or the portfolio report |

## Validation results

See `tests/README.md` for what was run and the results, including the Luau self-test executed in
Roblox Studio.

## Known limitations

- **No raw-event export from Roblox.** Player-level analysis (funnel segments, cohort revenue,
  per-creative retention) needs your own event backend fed by the module's `sink`, which you
  must build and host. Without it the tools work on dashboard aggregates with less detail.
- **Creator Dashboard CSV headers were not available to test against.** The importer maps
  headers by alias and reports anything it does not recognise; expect to supply `--map` for
  some exports the first time.
- **`fetch_roblox_analytics.py` was tested against a mocked transport only**, built from the
  official guide (no API key was available). The API is in beta and may change.
- **`competitor_snapshot.py` uses public endpoints that are not a stable documented API.** They
  responded correctly on 2026-11-30; they can change or rate-limit without notice.
- **Benchmarks are yours to supply.** With no `benchmarks` in the profile the diagnostic patterns
  stay silent rather than guess; the report lists the gap.
- **Platform economics are not built in.** DevEx rate, creator share and hold periods must be
  looked up and entered; two official statements about sales hold periods conflicted at the
  time of writing.
- **Diagnoses are pattern matches producing hypotheses**, with default impact/effort ratings.
  They do not replace watching players or running experiments.
- **LTV and forecasts extrapolate** early retention with a power-law curve and constant spend
  per active day. Scenario bands are what-ifs, not confidence intervals.
- **Anomaly detection** learns weekday effects from history (weak under about four weeks) and
  does not model seasons or holidays unless listed as known incidents.
- **Experiment analysis assumes player-level randomization** and independent players. Server- or
  session-level designs, sequential testing beyond one interim look, and CUPED-style variance
  reduction are not implemented.
- **Ads:** creative-level player quality needs tagged players or Roblox's own estimates; budget
  scenarios assume a CPA elasticity that is unknown until tested; ads funded by Robux-to-credit
  conversion are not modelled in the cash forecast.
- **Price sensitivity, regional pricing effects and cannibalization** cannot be measured from
  observational data here; the tools say so and point to Roblox's pricing tools.
- **Luau module:** verified by a mock-service self-test in Studio, not against live
  `AnalyticsService` ingestion (events are not recorded from Studio). `LogJourneyEvent` is not
  wrapped. Lifetime de-duplication of milestones needs a flag from your own saved data.
- **Third-party platforms:** RoUtility and "Atlas" could not be verified to exist; RoMonitor and
  PlaySurge were only partially verified. Their terms of use were not reviewed.
- **Privacy guidance is not legal advice.**
