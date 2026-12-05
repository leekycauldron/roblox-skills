# Map audit: <map name>

Place: <Studio instance / place name> | Map path: `<Workspace....>` | Date: <yyyy-mm-dd> | Mode: **read-only - nothing was modified**

## Answer
<Two to four sentences answering exactly what was asked, with the numbers that support it.>

## Scope and method
- Questions: <...>
- Geometry: <exported from Studio (N parts, M approximated by bounding boxes, terrain as columns?) | planned layout>
- Profile: `<path>`; measured: <...>; user-provided: <...>; **assumed: <...>**
- Tools run: <analyze (quality), sightlines (engine), verify, pathfinding, boundary_check, perf_census, racing, obby, telemetry>
- Tools NOT run and why: <...>
- Thresholds changed from defaults: <none | list>

## Findings
| ID | Severity | Type | Position (x, y, z) | Finding | Evidence | Method | Confidence |
|---|---|---|---|---|---|---|---|

For each finding at major or above:

### <ID> <title>
- Where: `<x, y, z>` (floor level <n>); nearest named part: `<instance path>`
- Evidence: <numbers>
- Engine verification: <confirmed | refuted | not run>
- False-positive check: <what was checked and the result>
- Recommended fix (smallest that works): <specific geometry change with coordinates or sizes>
- Expected effect: <metric and direction>; possible side effects: <...>

## Measurements
- Travel times per archetype: <table or link to report.md>
- Spawns: <table>
- Key metrics: <table>
- Score (optional): <value> with coverage <x%>; unscored: <categories>. Heuristic summary, not a prediction.

## Figures
<overview, exposure, sightlines, cover, width, routes, access, spawns, graph; engine heatmaps if run>

## Not covered
- <human perception: composition, clarity, fun>
- <mechanics not modelled: scripted doors, abilities, vehicles>
- <runtime performance: only a static census was taken>

## Recommended next steps
1. <fix order>
2. Human playtest to confirm: <hypothesis, measure, pass/fail> (see `templates/playtest-plan.md`)
