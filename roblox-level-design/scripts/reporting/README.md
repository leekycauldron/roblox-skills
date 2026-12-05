# Reporting

Reports and figures are produced by the Python side, not by Luau:

- `scripts/rldlib/report.py` - Markdown and single-file HTML reports, the standard figure sets.
- `scripts/rldlib/svg.py` - dependency-free SVG maps: plans, heatmaps, rays, routes, graphs, legends, scale bars.
- `scripts/rldlib/compare.py` - before/after comparison and its Markdown.

Commands that write reports: `analyze`, `racing`, `obby`, `perf`, `telemetry`, `compare`, `candidates`, `plan`,
`engine-report` (for results returned by the Studio tools). Run `python scripts/rld.py <command> --help`.
