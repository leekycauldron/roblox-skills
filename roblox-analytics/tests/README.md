# Tests and validation

```
python -m unittest discover -s tests                        # from the skill folder; about 3 minutes
python -m unittest discover -s tests -p "test_stats*.py"    # fast unit tests only
```

Standard library only. All data is **synthetic**, produced by `tests/synthetic.py` with fixed
seeds; nothing here describes a real experience.

## What is covered

| File | Covers |
| --- | --- |
| `test_stats_and_finance.py` | Wilson intervals, two-proportion and Welch tests, chi-square and t distributions against textbook values, sample size, Holm, SRM, Gini/HHI, power-law fit; gross→earned→USD conversion (fee applied once), assumption handling, LTV and payback; forecast revenue chain by hand, break-even DAU, payout lag and minimum, ineligibility, scenario ordering, sensitivity, single-day warning |
| `test_import.py` | number/percent/date parsing, time-zone conversion and mixed zones, ambiguous dates, header mapping, missing values, date gaps, duplicate and conflicting records, partial final day, schema drift, personal-data columns dropped, id hashing, multi-file merge |
| `test_scenarios.py` | each planted problem is found (table below); incomplete cohorts masked; segment and device differences; anomaly detection incl. weekday pattern, instrumentation fault vs broad drop, known events; report structure (14 sections), missing-information handling, aggregate-only data |
| `test_experiments_and_tools.py` | experiment design and all verdicts (win, inconclusive, peeking, SRM, guardrail), Luau/Python assignment parity, event catalog limits and privacy rules, opportunity scoring, portfolio and Track 2 gate, Analytics Query API client and competitor snapshot against fake transports, every CLI end to end |

## Synthetic scenarios and what must be detected

| Scenario | Planted | Verified detection |
| --- | --- | --- |
| `healthy_baseline` | nothing | no diagnosis, no recommendation (no false alarm) |
| `poor_onboarding` | 42% continue past step 1 | top bottleneck Joined → First action; `poor_onboarding` ranked first |
| `low_first_session_engagement` | 100 s first sessions, steps completed | `low_first_session_engagement`, not `poor_onboarding` |
| `high_session_weak_retention` | 25-minute sessions, D1 8% | `high_session_low_d1` |
| `strong_retention_weak_monetization` | D1 46%, payer conversion ~0.2% | `high_retention_low_payer` |
| `unprofitable_acquisition` | ads at $0.55–0.70 per play | negative operating result; creatives → pause/reduce; budget increase `not_justified` |
| `economy_inflation` | sources +7%/day, weak sinks | inflation flag; healthy baseline not flagged |
| experiment `significant` | true lift 15%, 9,000 per arm | `treatment_wins`, interval excludes zero |
| experiment `inconclusive` | 1,500 per arm | `inconclusive_keep_running`; never a winner |
| experiment `srm` / `guardrail` | broken split / session length −20% | `invalid` / `do_not_ship` |
| missing data | blanks, date gaps | reported; blanks stay missing, never zero |
| duplicate events | repeated rows, conflicting keys | removed and counted; conflicts flagged |
| incomplete cohorts | partial last day, immature D7/D30 | masked; naive average shown to be biased low |
| `misleading_attribution` | click-bait creative; each creative "claims" all revenue | `replace_creative`; attribution flagged and not used for ROAS |
| `revenue_anomaly` | 7× purchase rate on one day | flagged on that date, direction up, high/critical |
| `successful_update` | D1 22% → 34% from day 18 | significant lift with interval; baseline without update shows none |
| `strong_launch_rapid_decline` | 6-day burst, D1 7% | `strong_launch_rapid_decline` |

## Results of the last full run (2026-11-30, Windows 11, Python 3.14.3)

- **Python:** `Ran 106 tests` — `OK` (0 failures, 0 errors). Matplotlib 3.11 present, so chart
  files were also produced and size-checked.
- **Luau, executed in Roblox Studio (edit mode) through Studio MCP `execute_luau`:**
  - `EventValidator.selfTest(Analytics)`: **38/38 passed** (mock `AnalyticsService`; covers
    de-duplication, type validation, catalog enforcement, per-player throttle, batching, rate
    budget, personal-data refusal, dry-run, sink).
  - `EventValidator.validate` on the catalog generated from
    `examples/analytics_catalog.example.json`: **Catalog OK**; 14 representative calls through
    the generated catalog all accepted, 17 service calls, nothing dropped.
  - `experiment_assignment.luau` hashes and assignments match `ralib/assignment.py` exactly
    (values pinned in `test_assignment_matches_luau_reference_values`). The first version used
    plain FNV-1a and split 30,000 consecutive ids 51.8/24.0/24.1 against a 50/25/25 plan; a
    mixing finalizer was added and the split became 50.0/24.7/25.3.
- **Live endpoints:** `competitor_snapshot.py`'s three public endpoints returned HTTP 200 with
  the expected fields on 2026-11-30.

## Not tested

- `fetch_roblox_analytics.py` against the real Analytics Query API (no API key available): only
  against a fake transport built from the official guide.
- Live `AnalyticsService` ingestion: events are not recorded from Studio, so the Luau module was
  verified with a mock service. Validate in a published test place with **View Events**.
- Real Creator Dashboard and Ads Manager export files: none were available; header mapping is
  by alias and may need `--map`.
- `.xlsx` input (code path exists, needs `openpyxl`; not exercised by the suite).
- `skills-ref validate` was not run (tool not installed); frontmatter was checked by hand
  against the published specification (name matches folder, description 685 characters,
  SKILL.md 231 lines).

## Re-running the Luau checks

In Studio, add the three `.luau` files as ModuleScripts under ServerScriptService and run in
the command bar or via Studio MCP:

```lua
local V = require(game.ServerScriptService.EventValidator)
print(V.formatSelfTest(V.selfTest(require(game.ServerScriptService.Analytics))))
print(V.format(V.validate(require(game.ServerScriptService.AnalyticsCatalog))))
```
