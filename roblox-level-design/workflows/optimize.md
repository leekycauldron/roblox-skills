# OPTIMIZE workflow - improve a map from evidence, and prove the change helped

Loop: inspect -> baseline -> identify -> prioritise -> propose -> apply approved changes -> re-audit -> compare ->
check regressions -> human playtest -> analyse telemetry -> repeat. Small targeted changes; keep every version.

Load: `references/playtesting.md`; the genre reference; `references/performance.md` if cost is the concern.

## 1. Baseline

Run AUDIT. Keep the run folder as `v1/` (profile, exported layout, `analysis.json`, report). Version every later
audit as `v2/`, `v3/` with the same profile, quality and options, otherwise deltas are noise (`compare` warns).

## 2. Telemetry (optional, opt-in)

Only with the owner's explicit approval, and only for controlled playtests:

1. `luau install_recorder` (WRITES `ServerScriptService.RLD_Telemetry`). It records nothing until the attribute
   `RLD_TelemetryEnabled` is true on its Loader. Data stays in server memory: no DataStore, no external requests,
   random per-session ids, no UserId or names.
2. For events the recorder cannot see, add one-line hooks in game code (with approval):
   `Recorder.log("kill" | "damage" | "objective" | "ability" | "checkpoint" | "lap", player, data, position?)`.
   Checkpoints: `data = {checkpoint = n, result = "pass" | "fail"}`; laps: `{seconds = t}`; set
   `archetype_attribute` to the attribute holding the character or class name.
3. During the session: `luau telemetry_dump --set page=1` (Server datamodel), next pages via `--recall`; save each
   page; `python scripts/rld.py ingest page*.txt --out run/events.json`.
4. Afterwards set the attribute back to false or uninstall (`uninstall=true`). Never leave it enabled for
   production without approval.

Other sources work too: any JSONL with `{"t","type","p":[x,y,z],"id","team","arch","data"}` lines.

## 3. Analyse

```
python scripts/rld.py telemetry all run/events.json --layout run/map.json --analysis run/v1/analysis.json --out run/telemetry
```

- Heatmaps: traffic, deaths, kills, combat, objectives, falls, dwell (camping / AFK / stuck), traffic per archetype.
- Tables: per-archetype K/D and ability use, checkpoint pass/fail/fall rates, lap times, deaths within 5 s of spawn.
- `explain`: playable areas with no traffic, each with likely causes from the geometric audit - far from spawn, on
  no route, dead end or choke nearby, over-exposed, no cover, deadly approach - or "no geometric cause" (then it is
  perceptual: entrance unclear, no visible reward; check wayfinding and watch a session).
- Read the caveats printed in the report: session count, duration, sampling. Small samples find only big problems.
  Correlation is not cause; treat each explanation as a hypothesis to test with one change.

## 4. Prioritise and propose

Rank by player impact x confidence / cost. For each proposed change write a hypothesis card
(`templates/change-proposal.md`): the evidence (finding id, coordinates, numbers), the smallest change that should
fix it, the metric expected to move and by how much, what could regress, and how to undo it. Get approval per change
set. Do not bundle unrelated changes; you will not know which one worked.

## 5. Apply

Edit in Studio with normal tools (move, resize, add a part), inside the map's own Model, keeping tags and
attributes. For generated maps you may edit the layout JSON and rebuild with `replace=true`. Record each change in
the run log with before/after positions. Leave unrelated systems alone.

## 6. Re-audit and compare

```
python scripts/rld.py compare run/v1/analysis.json run/v2/analysis.json --out run/compare_v1_v2 \
    --rubric <genre> --layout-before run/v1/map.json --layout-after run/v2/map.json
```

- `compare.md`: metric deltas with verdicts, resolved / new / worsened findings, a regressions list, and a
  competitive-fairness verdict (improved / regressed / mixed / no measurable change) built from travel-time
  asymmetry, spawn exposure, mobility advantages and dominant positions.
- A change is accepted when its target metric moved as predicted and the regressions list is empty or consciously
  accepted. Otherwise revert (Ctrl+Z or the recorded positions) and try the next-smallest idea.
- The verdict is geometric. Fairness is confirmed only by play: mirrored-side win rates, first-contact positions.

## 7. Playtest and repeat

Write the test plan (`templates/playtest-plan.md`): the hypotheses, what to watch, the measure that passes or
fails each. Collect telemetry for the new version under the same conditions and compare heatmaps side by side.
Stop when findings are below the agreed bar and playtests stop surfacing structural problems.

## Rollback and versioning

- Every WRITES tool reports its undo; builds and polish output carry `RLD_Generated` / `RLD_Polish` attributes and
  are removable with `luau cleanup`.
- Keep `vN/` folders; they are the versioned record. Never overwrite a baseline.
- Do not save or publish the place on the user's behalf unless asked.
