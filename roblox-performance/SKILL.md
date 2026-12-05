---
name: roblox-performance
description: Profiles, audits, benchmarks, stress-tests and optimizes Roblox experiences on client and server, with measurements taken in Roblox Studio through the Studio MCP. Use when asked about Roblox performance, FPS, frame-time spikes, lag, low-end mobile performance, memory leaks, network or RemoteEvent traffic, server scalability, physics, NPC or particle cost, instance streaming, performance budgets, before/after benchmarks, or reviewing Luau code and assets for performance regressions. Ships a static Luau analyzer, in-Studio profiling and audit modules (PerfKit), a stress and benchmark framework, an adaptive quality manager, and report generation.
license: Proprietary - internal use only
metadata:
  version: "1.0.0"
---

# Roblox performance engineering

The offline tools require Python 3.10 or later. Measurements require Roblox Studio with its MCP server connected. Static analysis runs offline.

Measure first, change second, measure again. Every number you report carries a
provenance label: **measured**, **config**, **static**, **estimate**,
**assumption** or **unavailable**. Never present one as another.

## Hard rules

1. **Read-only by default.** Profile and Audit modes change nothing in the game. Edit game code or assets only when the user has authorized changes (Optimize mode), and then one change at a time.
2. **Never publish, never touch live servers.** Do not publish a place, and do not stress-test or instrument public production servers, without explicit authorization for that specific action.
3. **No claim without a measurement.** "Faster" requires the same benchmark before and after, in the same environment, with the change larger than run-to-run noise. Otherwise say it is unverified.
4. **Studio is not a phone.** Studio numbers come from the developer's PC. Device emulation changes viewport and input only. Never state or imply mobile FPS from a Studio run; recommend the real-device procedure instead.
5. **Server authority stays.** Damage, hit validation, purchases, currency, inventory, progression, competitive outcomes and movement validation stay on the server. Never trade exploit resistance for server load.
6. **Preserve the game.** Do not remove effects, lighting, NPCs or physics behaviour to gain FPS without the developer's approval. Scale cosmetic detail; leave gameplay information, hitboxes, collision and fairness alone. Do not change gameplay-critical network ownership, or enable StreamingEnabled, on your own.
7. **Understand before optimizing.** Read the system you are about to change and state what it does. Prefer the smallest targeted change over a rewrite.
8. **Clean up.** PerfKit is temporary instrumentation. Remove it (`scripts/snippets/uninstall.luau`) before the session ends, and say so. Never leave it in a place that will be saved or published unless asked.
9. **Do not invent capabilities.** If a metric is not readable, report it as unavailable and give the manual procedure. The verified list of what is and is not readable is in `references/profiling-workflow.md`.

## Modes

| Mode | Use when | Changes the game? | Output |
|---|---|---|---|
| Profile | "How does it perform?" | No | frame-time percentiles, engine stats, memory, MicroProfiler / Script Profiler summaries |
| Audit | "Find the bottlenecks / risks" | No | ranked findings from static analysis + scene audits + measurements |
| Optimize | Changes are authorized | Yes, incrementally | change, re-benchmark, compare, keep or revert |
| Stress test | "Will it hold at N players / NPCs / abilities?" | Temporary synthetic load in a Studio playtest | per-stage metrics, breaking point |
| Benchmark | Comparing builds | No | reproducible result files + comparison |
| Guard | Reviewing new code or assets before merge | No | findings limited to what changed |

If the request does not name a mode, default to Profile + Audit and state that no changes were made.

## Workflow

Follow this order. Skipping the baseline is the most common way to end up with an unverifiable result.

1. **Inspect the project.** Find out how it is built (Rojo tree on disk, or Studio-only), read the main systems, and locate the Studio instance (`list_roblox_studios`). Check whether other sessions are using the same Studio (see the workflow reference); do not stop a playtest you did not start.
2. **Establish the performance profile and budget.** Run `game_profile`, then fill every `assumption` field (population, target devices, NPC and projectile counts, simultaneous abilities, session length, latency-critical actions) from the code or by asking. Pick a genre preset from `assets/budgets/presets.json` or copy and adjust it with the developer. A simulator and a 16-player hero shooter are judged against different budgets.
3. **Capture a baseline.** Static: `scripts/script_audit.py`. Edit mode: `audit`. Playtest: `benchmark` on server and client (3+ trials), `memory.cycles` for anything that repeats (respawn, rounds, UI), `network.tap` during representative play.
4. **Identify bottlenecks.** Rank by measured impact, then frequency, then how badly it scales with players/NPCs. Use the MicroProfiler (LibMP) and Script Profiler snippets to attribute time inside a frame. Static findings are leads, not conclusions.
5. **Reproduce the workload** as a benchmark stage (built-in synthetic stage, or `custom` calling the game's own function) so the same load can be replayed.
6. **Rank candidate fixes** by expected gain against effort and gameplay risk. Present them; in read-only modes stop here.
7. **Apply authorized changes one at a time.** Record what changed.
8. **Repeat the same benchmark** (same stages, device, quality, player count, trials).
9. **Compare** with `scripts/compare_benchmarks.py`. It refuses incompatible environments and reports changes inside noise as no change.
10. **Run gameplay regression checks** on what you touched (hand off to `roblox-qa` where it exists).
11. **Revert** changes that did not help or that harmed gameplay.
12. **Report** with `scripts/generate_report.py`: verified improvements, remaining risks, untested scenarios.
13. **Recommend real-device and multiplayer validation**; give the procedure in `references/mobile-optimization.md`.

## Tools

All paths are relative to this skill directory. Full usage, arguments and output shapes: `references/profiling-workflow.md`.

**Offline (Python, no dependencies)**

| Script | Purpose |
|---|---|
| `scripts/script_audit.py` | Static Luau analysis: per-frame work, remote spam, leaks, unbounded tables, pathfinding in loops, O(n^2) scans, deopts. `--diff-base REF` for Guard mode, `--dump` for scripts exported from Studio. |
| `scripts/bridge.py` | Localhost-only bridge: serves PerfKit to Studio and saves results POSTed from Edit mode. |
| `scripts/bundle.py` | Packages PerfKit for install without the bridge (`chunks`) or for Rojo projects (`rojo`). |
| `scripts/collect_results.py` | Reassembles results that PerfKit printed to the Studio log during a playtest. |
| `scripts/compare_benchmarks.py` | Before/after comparison with noise handling, compatibility checks and budget checks. |
| `scripts/generate_report.py` | Markdown + HTML report: findings by severity and provenance, budget compliance, before/after, scores. |

**In Studio (PerfKit, installed temporarily under `ReplicatedStorage.__PerfKit`)**

| Command | Context | What it gives |
|---|---|---|
| `game_profile` | edit / play | Game performance profile with provenance per field |
| `audit` | edit / play | Runs `instances`, `rendering`, `physics`, `npc`, `ui`, `streaming`, `network.census` |
| `profile`, `profile.start` / `profile.stop` | play | Frame-time median/P95/P99, spikes, engine stats, memory, own overhead |
| `benchmark` | play | Trials x stages with aggregates; the input to compare and report |
| `stress` | play | Synthetic stages: `npc`, `projectiles`, `physics_debris`, `aoe_queries`, `particles`, `remote_spam`, `instance_churn`, `ui_churn`, `respawn`, `custom` |
| `memory.snapshot`, `memory.cycles`, `memory.watch` | play | Growth classification across repeated cycles or over time |
| `network.census`, `network.tap` | edit / play | Remote inventory; per-remote call rates with estimated payload sizes |
| `tracker.report` | play | Live connections/tasks/instances routed through `ConnectionTracker` (opt-in) |
| `scene` | play (Studio) | SceneAnalysisService: triangles/draw calls per pass, per-script memory, unparented instances |
| `selftest` | play | PerfKit's own test suite (when installed with tests) |

Snippets for `execute_luau` in `scripts/snippets/`: `microprofiler_capture.luau` (LibMP), `script_profiler_capture.luau`, `export_scripts.luau`, `uninstall.luau`.

**Reusable runtime libraries** (`assets/runtime/`, adopt into a game only when authorized): `quality_manager.luau` (Low/Medium/High/Ultra/Auto with hysteresis; cosmetic-only by construction), `object_pool.luau`, `update_scheduler.luau`, `spatial_hash.luau`. `scripts/connection_tracker.luau` is opt-in lifecycle instrumentation.

## Quick start

```bash
# 1. Static analysis needs no Studio.
python scripts/script_audit.py path/to/src --json perf-out/script_audit.json

# 2. Start the bridge (keep it running), then run perf-out/install.luau
#    with execute_luau, datamodel_type="Edit".
python scripts/bridge.py --out perf-out
```

```lua
-- 3. Edit mode: audits and the game profile go straight to disk.
local Http = game:GetService("HttpService")
local PK = require(game.ReplicatedStorage.__PerfKit.PerfKit)
local BRIDGE = "http://127.0.0.1:PORT/TOKEN" -- from perf-out/bridge.json
Http:PostAsync(BRIDGE .. "/save/audit_edit", PK.runJson("audit", {}))
return Http:PostAsync(BRIDGE .. "/save/game_profile", PK.runJson("game_profile", { genre = "hero_shooter" }))
```

```lua
-- 4. Playtest (start_stop_play), datamodel_type="Server". One call: run and log.
local PK = require(game.ReplicatedStorage:WaitForChild("__PerfKit").PerfKit)
return PK.runAndLog("Server", "bench_server", "benchmark", {
	name = "baseline", trials = 3, device = "dev PC (Studio)", build = "git:abc123",
	stages = { { type = "idle", seconds = 10 }, { type = "npc", count = 100, seconds = 15 } },
})
```

```bash
# 5. After the playtest: pull results out of the Studio log, compare, report.
python scripts/collect_results.py --out perf-out
python scripts/compare_benchmarks.py perf-out/before.json perf-out/after.json --genre hero_shooter
python scripts/generate_report.py "perf-out/*.json" --genre hero_shooter --tier low_mobile --out report.md --html report.html
```

Finish by running `scripts/snippets/uninstall.luau` in Edit mode and stopping the bridge.

## Reporting rules

- Severity is Critical / High / Medium / Low, ranked by actual impact, frequency and scaling risk. Do not pad reports with low-impact style notes; the report generator lists Low findings compactly.
- Report median, P95 and P99 frame time, never average FPS alone. Below 100 frames P99 is low-confidence; below 20 frames report no percentiles.
- On a frame-capped server, FPS stays at 60 until it saturates; use Heartbeat step time and physics step time as the load signal.
- Label synthetic workload as synthetic. Label byte figures from `network.tap` as application-level estimates.
- In Studio, memory totals include the Studio process: report growth, not absolute size.
- The overall score is a heuristic rubric. The generator withholds it when data is insufficient or Studio-only; do not compute one by hand.
- Always list what was not tested (devices, player counts, scenarios) and what could not be read.

## References

Read the one that matches the task; do not load them all.

| File | Read when |
|---|---|
| `references/profiling-workflow.md` | Running any tool: install, commands and arguments, results, MicroProfiler / Script Profiler / scene analysis, manual capture procedures, verified API availability, shared-Studio etiquette |
| `references/performance-principles.md` | Method, budgets, percentiles, provenance, prioritization |
| `references/luau-optimization.md` | Script findings and how to fix them without micro-optimizing harmless code |
| `references/memory-management.md` | Leaks, lifecycle instrumentation, telling leaks from caches |
| `references/network-optimization.md` | Remote traffic, replication, server authority |
| `references/combat-optimization.md` | Competitive combat, abilities, projectiles, hit detection at full server load |
| `references/physics-optimization.md` | Unanchored parts, collisions, constraints, ownership |
| `references/rendering-optimization.md` | Draw calls, particles, lighting, transparency, what is measurable |
| `references/npc-optimization.md` | Humanoid cost, pathfinding, swarms, population benchmarks |
| `references/streaming-strategy.md` | Instance streaming audit and failure-case tests |
| `references/ui-performance.md` | UI cost; coordinate with `roblox-ui-design` |
| `references/mobile-optimization.md` | Low-end mobile, adaptive quality, the manual real-device test procedure |
| `references/known-limitations.md` | What the tools cannot do and what needs humans, devices or multiple clients |

## Working with other Roblox skills

Stay in your lane and hand off: `roblox-level-design` owns map layout and density decisions (you supply measurements and streaming constraints); `roblox-game-feel` owns responsiveness and feedback (check that optimizations keep it); `roblox-ui-design` owns layout and usability; `roblox-economy` owns progression rules (you reduce their runtime cost, not their design); `roblox-qa` validates fixes and regressions; `roblox-analytics` supplies production performance signals where available. Performance work never overrides intended design without developer approval.
