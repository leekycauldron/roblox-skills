# Change proposal <map> v<N> -> v<N+1>: <short name>

Status: proposed | approved by <who, when> | applied | reverted

## Evidence
- Finding(s): <ID, type, position `x, y, z`, numbers> from `<vN/analysis.json>`
- Telemetry (if any): <heatmap / table reference, sessions, caveats>
- Engine verification: <confirmed | not run>

## Hypothesis
If we <smallest geometry change>, then <metric> moves from <a> to about <b>, because <mechanism>.

## Change (smallest that tests the hypothesis)
| Instance (path) | Before (pos / size / rot) | After | Type |
|---|---|---|---|
| | | | move / resize / add / remove |

Not changed: spawns' logic, objectives' scripts, anything outside `<map path>`.

## Expected effect and risks
- Target metric: <key> expected <direction and size>
- Could regress: <e.g. a new sightline through the moved doorway; route diversity; mobility shortcut>
- Fairness impact: <none / mirrored on both sides / asymmetric because ...>

## Verification
1. Re-export and `analyze` with the same profile and options -> `v<N+1>/`
2. `python scripts/rld.py compare vN/analysis.json vN+1/analysis.json --out compare_vN_vN+1 --rubric <genre>`
3. Accept if the target moved as predicted and the regressions list is empty (or each entry is accepted here: <...>)
4. Human check: <what to watch in the next playtest>

## Rollback
<Ctrl+Z | restore the "Before" values above | `luau cleanup --set build_id=...` and rebuild vN from `vN/layout.json`>

## Result (fill after)
- Target metric: <before> -> <after>; verdict: <improved / unchanged / regressed>
- New or worsened findings: <...>
- Decision: keep | revert | iterate
