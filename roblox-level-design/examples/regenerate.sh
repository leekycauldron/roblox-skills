#!/usr/bin/env bash
# Regenerates examples/ from the tools. Run from the skill root.
set -e
R="python scripts/rld.py"; P=examples/profiles; E=examples
rm -rf $E/layouts $E/reports; mkdir -p $E/layouts $E/reports
$R generate lanes --profile $P/hero_shooter_16p.json --seed 2 --out $E/layouts/hero_lanes.layout.json --figures >/dev/null
$R generate hub_spoke --profile $P/hero_shooter_16p.json --seed 1 --out $E/layouts/hero_hub.layout.json --figures >/dev/null
$R generate arena_ffa --profile $P/arena_tdm_12p.json --seed 1 --out $E/layouts/ffa_arena.layout.json --figures >/dev/null
$R generate circuit --profile $P/kart_racer_12p.json --seed 3 --out $E/layouts/kart_circuit.layout.json --figures >/dev/null
$R generate obby_linear --profile $P/obby_default.json --out $E/layouts/obby_course.layout.json --figures >/dev/null
$R generate sim_hub --profile $P/simulator_hub.json --out $E/layouts/simulator_hub.layout.json --figures >/dev/null
$R candidates --profile $P/hero_shooter_16p.json --seeds 1,2 --out $E/reports/hero_shooter_candidates | tail -1
rm -f $E/reports/hero_shooter_candidates/*.analysis.json $E/reports/hero_shooter_candidates/*.layout.json $E/reports/hero_shooter_candidates/candidates.json
$R analyze $E/layouts/hero_lanes.layout.json --profile $P/hero_shooter_16p.json --out $E/reports/hero_shooter_audit | head -1
$R racing $E/layouts/kart_circuit.layout.json --profile $P/kart_racer_12p.json --out $E/reports/kart_track_audit | head -1
$R obby $E/layouts/obby_course.layout.json --profile $P/obby_default.json --out $E/reports/obby_audit | head -1
python - <<PY
import sys
sys.path.insert(0, "tests"); sys.path.insert(0, "scripts")
import fixtures
fixtures.arena("exposed_spawn").save("examples/layouts/arena_v1_exposed_spawn.layout.json")
fixtures.arena(None).save("examples/layouts/arena_v2_fixed.layout.json")
fixtures.track("unsafe_ramp").save("examples/layouts/kart_unsafe_jump.layout.json")
PY
$R analyze $E/layouts/arena_v1_exposed_spawn.layout.json --profile $P/arena_tdm_12p.json --out $E/reports/arena_v1_audit | head -1
$R analyze $E/layouts/arena_v2_fixed.layout.json --profile $P/arena_tdm_12p.json --out $E/reports/arena_v2_audit | head -1
$R compare $E/reports/arena_v1_audit/analysis.json $E/reports/arena_v2_audit/analysis.json --out $E/reports/arena_v1_v2_compare --rubric competitive_shooter \
   --layout-before $E/layouts/arena_v1_exposed_spawn.layout.json --layout-after $E/layouts/arena_v2_fixed.layout.json | head -3
$R racing $E/layouts/kart_unsafe_jump.layout.json --profile $P/kart_racer_12p.json --out $E/reports/kart_unsafe_jump_audit | head -1
$R simulate $E/layouts/arena_v2_fixed.layout.json --profile $P/arena_tdm_12p.json --out $E/reports/telemetry_synthetic/events.jsonl --bots 10 --seconds 300 >/dev/null
$R telemetry all $E/reports/telemetry_synthetic/events.jsonl --layout $E/layouts/arena_v2_fixed.layout.json --analysis $E/reports/arena_v2_audit/analysis.json --out $E/reports/telemetry_synthetic | head -1
$R perf $E/layouts/hero_lanes.layout.json --out $E/reports/perf_census | head -1
# drop bulky files that the commands above regenerate
find $E -name "report.html" -delete; find $E -name "analysis.json" -delete; find $E -name "compare.json" -delete
rm -f $E/reports/telemetry_synthetic/events.jsonl $E/reports/*/racing.json $E/reports/*/explain.json $E/reports/*/telemetry.json $E/reports/*/obby.json $E/reports/*/perf.json
du -sh $E; find $E -type f | wc -l
