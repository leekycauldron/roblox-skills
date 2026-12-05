# Examples — SYNTHETIC DATA

The event catalogs describe a fictional experience. The commands below generate synthetic
inputs and sample reports on demand. Run them from the skill folder.

| Folder | What it shows | Regenerate |
| --- | --- | --- |
| `poor_onboarding/` | events with a planted onboarding leak; `report/weekly_report.md`, forecast and charts | `python tests/synthetic.py --scenario poor_onboarding --organic-per-day 60 --out examples/poor_onboarding/data` then `python scripts/generate_report.py --profile examples/poor_onboarding/data/game_profile.json --data examples/poor_onboarding/data --out examples/poor_onboarding/report` |
| `misleading_attribution/` | two ad creatives, one click-bait with over-claimed attribution; advertising and cohort reports. generate the event data with the command | `python tests/synthetic.py --scenario misleading_attribution --organic-per-day 60 --out examples/misleading_attribution/data` |
| `experiments/` | a significant and an inconclusive A/B test with plan and reports | `python tests/synthetic.py --experiment significant --out examples/experiments` |
| `portfolio/` | portfolio report from `templates/studio_portfolio.example.json` (placeholder numbers) | `python scripts/generate_report.py --portfolio templates/studio_portfolio.example.json --out examples/portfolio` |
| `opportunities/` | ranking from `templates/opportunities.example.json` (placeholder evidence) | `python scripts/score_opportunities.py --in templates/opportunities.example.json --out examples/opportunities` |
| `analytics_catalog.example.json` | an event catalog for a racing game | validate with `python scripts/validate_event_catalog.py --catalog examples/analytics_catalog.example.json` |

Other scenarios: `python tests/synthetic.py --list`.
