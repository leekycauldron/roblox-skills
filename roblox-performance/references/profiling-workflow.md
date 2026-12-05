# Profiling workflow

How to run every tool in this skill against a real place through the Roblox Studio MCP, where results end up, and what to do by hand when something cannot be automated. Facts marked "verified" were checked in Studio 0.748 on 2026-11-30/12-01; re-check them if a tool starts failing, since Studio changes often.

## Contents

1. Studio MCP tools used
2. Shared Studio etiquette
3. Installing and removing PerfKit
4. Running commands (Edit vs playtest)
5. Getting results onto disk
6. Command reference
7. Stress and benchmark stages
8. MicroProfiler, Script Profiler, scene analysis
9. Device and network simulation
10. Static analysis and Guard mode
11. Comparing and reporting
12. What scripts can and cannot read (verified)
13. Manual capture procedures

## 1. Studio MCP tools used

Server name `Roblox_Studio`; every call takes a `studio_id` from `list_roblox_studios`. Call `list_roblox_skills` first as that server instructs, and load Studio's own skills when their area comes up (`rbx-perf-profiling`, `rbx-scene-analysis`, `rbx-network-simulator`, `rbx-device-simulator-lua`). This skill builds on them and does not replace them.

| Need | Tool | Notes |
|---|---|---|
| Find the Studio and its mode | `list_roblox_studios`, `get_studio_state` | Mode is Edit or Play |
| Read the place | `search_game_tree`, `inspect_instance`, `script_read`, `script_grep`, `script_search` | Read-only |
| Run analysis / install PerfKit | `execute_luau` | `datamodel_type` is `Edit` when not playing, `Client` or `Server` during a playtest. Runs with plugin permissions. Yield (`task.wait()`) in long loops |
| Playtest | `start_stop_play` | Stage-based measurements need a playtest |
| Diagnostics | `get_console_output` | Errors and warnings from the session |
| Apply authorized changes | `multi_edit` (scripts), `execute_luau` (instances) | Optimize mode only |
| Visual check | `screen_capture` | Confirm a visual change did not alter the look |

There is no MCP tool for publishing, and this skill never publishes. `save_place` is not used unless the user asks. Comparing project versions is done with git (Rojo projects) or by benchmarking two builds under the same scenario with different `build` labels.

## 2. Shared Studio etiquette

Several agent sessions may drive the same Studio (verified: it happened while building this skill, and playtests were stopped mid-measurement).

- Before `start_stop_play(false)`, confirm the session is yours: on the Server datamodel check `workspace.DistributedGameTime` against when you started, and that `ReplicatedStorage.__PerfKit.__PerfKitCmd_Server` exists.
- If Studio is in Play mode and you did not start it, wait about 30 s and re-check instead of stopping it.
- Touch only instances named `__PerfKit*`. Leave other tools' instances alone and exclude them from your conclusions.
- Keep each measurement inside one `execute_luau` call (`PK.runAndLog`) so a stopped playtest cannot orphan a job.
- Other sessions' scripts add load and errors: note them as a confounder in the report.

## 3. Installing and removing PerfKit

PerfKit is a folder of ModuleScripts plus two host Scripts (RunContext Server and Client) placed at `ReplicatedStorage.__PerfKit`, marked with the attribute `PerfKitTemp = true`. It must be installed in Edit mode before the playtest starts, because the hosts start with the game.

**Route A: bridge (preferred).**

```bash
python scripts/bridge.py --out perf-out        # prints the URL; writes perf-out/install.luau and perf-out/bridge.json
```

Run the contents of `perf-out/install.luau` with `execute_luau` (`datamodel_type="Edit"`). Add `?runtime=1` to the bundle URL to include `assets/runtime` libraries, and `&tests=1` for the self-tests. The bridge binds to 127.0.0.1, requires its token, accepts only JSON, and writes only inside `--out`. Verified: `HttpService:GetAsync/PostAsync` to 127.0.0.1 works from `execute_luau` in Edit mode even with `HttpEnabled = false`; it is refused during a playtest ("Assistant HTTP permissions are not configured").

**Route B: chunks (no HTTP).** `python scripts/bundle.py chunks perf-out/install` writes `install_NN.luau` files; run each with `execute_luau` in Edit mode, in order.

**Route C: Rojo.** `python scripts/bundle.py rojo perf-out/rojo` writes a folder and `perfkit.project.fragment.json`; merge the fragment under `ReplicatedStorage` in the project file while profiling and remove it afterwards.

**Remove.** Stop the playtest, then run `scripts/snippets/uninstall.luau` in Edit mode. It deletes only instances marked `PerfKitTemp`. Stop the bridge. Stress content removes itself when a stage ends; `stress.cleanup` forces it.

The hosts refuse to serve outside Studio unless the kit folder has `AllowLive = true`. Do not set that without explicit authorization.

## 4. Running commands

```lua
local PK = require(game.ReplicatedStorage.__PerfKit.PerfKit)

PK.run("rendering", {})                      -- direct call in this context, returns a table
PK.runJson("audit", {})                      -- same, JSON string
PK.invoke("Server", "run", "physics", {})    -- through the host: runs as a game script, returns JSON
local id = PK.invoke("Client", "start", "profile", { seconds = 60 })   -- async job
PK.invoke("Client", "poll", id)              -- {"status":"running"} or {"status":"done","result":...}
PK.runAndLog("Server", "name", "benchmark", {...})   -- run through the host and print to the Studio log
PK.collect("Server", id, "name")             -- log a finished job
```

- **Edit mode**: use `PK.run` / `PK.runJson` directly. Static audits only (`game_profile`, `audit`, `instances`, `rendering`, `physics`, `npc`, `ui`, `streaming`, `network.census`).
- **Playtest**: use the hosts (`PK.invoke` / `PK.runAndLog`) so the work runs with the same permissions and scheduling as game code, and so state (a running profile, a network tap) survives between `execute_luau` calls. Wait for `__PerfKitCmd_Server` / `__PerfKitCmd_Client` to exist before the first call.
- Server and client are measured separately. For a combined picture start the client measurement as a job, then run the server one, then collect both.
- `execute_luau` returned after 45 s blocking calls in testing; for longer runs use `start` + `poll`.

## 5. Getting results onto disk

| Situation | How |
|---|---|
| Edit mode | `HttpService:PostAsync(BRIDGE .. "/save/<name>", json)` writes `perf-out/<name>.json` |
| Playtest | `PK.runAndLog(...)` / `PK.log(name, json)` prints marked chunks to the Studio log; afterwards `python scripts/collect_results.py --out perf-out` reassembles them. Verified: long log lines are truncated near 950 characters, which is why results are chunked |
| Playtest, small result | Return the JSON from `execute_luau` and save it yourself |
| Playtest, place has `HttpEnabled = true` | `PK.invoke("Server", "post", jobId, BRIDGE .. "/save/<name>")` posts from the server host. Do not enable HttpService just for this without authorization |

`collect_results.py` reads `%LOCALAPPDATA%\Roblox\logs` (macOS: `~/Library/Logs/Roblox`), newest complete emission per name wins. It only reads.

## 6. Command reference

Every result includes `schema`, `context` and provenance; every audit returns `findings[]` with `id`, `severity`, `title`, `detail`, `fix`, `provenance`, and usually `instances`. Thresholds can be overridden with `thresholds = { ... }` (defaults are at the top of each module).

| Command | Key arguments | Notes |
|---|---|---|
| `game_profile` | `genre`, `targetDevices`, `concurrentNpcs`, `concurrentProjectiles`, `simultaneousAbilities`, `visibleInstances`, `sessionMinutes`, `latencyCriticalActions`, `networkArchitecture`, `physicsComplexity`, `camera` | Arguments become `assumption` fields; everything readable is filled in. Schema: `schemas/performance_profile.json` |
| `audit` | `sections = {...}` | Default sections listed in SKILL.md |
| `instances` | `top` | Census, largest containers, mesh reuse |
| `rendering` | `top`, `thresholds` | Particles (estimated live count = Rate x max Lifetime), shadow lights, transparency, fidelity, world GUIs, post effects; on a client also measured draw calls/triangles for the current view |
| `physics` | | Unanchored parts, assemblies (runtime), collision fidelity, constraints, network ownership (server runtime), measured moving parts/contacts |
| `npc` | `includeStorage` | Non-player Humanoids: parts, scripts per NPC, enabled states, playing tracks, client-owned NPCs |
| `ui` | | StarterGui in Edit; live PlayerGui on a client (duplicate ScreenGuis, long lists, ViewportFrames) |
| `streaming` | | Streaming config, model streaming modes, persistent budget, map extent |
| `network.census` | | Remote counts and locations |
| `profile` | `seconds`, `label`, `budgetMs`, `samples` (include N raw frame times) | Blocking. `profile.start` / `profile.mark` / `profile.stop` for open-ended sessions |
| `scopes` | `reset` | Totals for code wrapped in `RuntimeProfiler.scope(name, fn, ...)` |
| `memory.snapshot` | `settleS`, `classes`, `unparented` | One reading of all memory signals |
| `memory.cycles` | `cycles` (20+), `warmup`, `settleS`, `action` | `action` is `"respawn"`, or `{ module = "Path.To.Module", fn = "name", args = {...} }` calling the game's own function once per cycle |
| `memory.watch` | `seconds`, `interval` | Passive time series for endurance runs |
| `network.tap` | `seconds`, `top`; or `network.tap.start` / `.stop` with `label` | Start it after the game has initialised |
| `tracker.report` | `top` | Only what was routed through `ConnectionTracker` |
| `stress` | `stages`, `settleS`, `origin = {x,y,z}`, `budgetMs` | See section 7 |
| `benchmark` | `name`, `trials`, `warmupS`, `cooldownS`, `stages` or `seconds`, `build`, `map`, `device`, `graphicsQuality`, `networkSimulation`, `detail` | Schema: `schemas/benchmark_results.json`. Always pass `device`, `build` and fixed `graphicsQuality` |
| `scene` | `queries = {...}` | SceneAnalysisService queries; Studio playtest only |
| `stress.cleanup` | | Removes leftover stress content |

Reading `memory.cycles`: `leak-suspected` = still growing steadily through the second half; `plateau` = grew then flattened (cache or warm-up); `inconclusive` = run more cycles; stable metrics are omitted. Luau has no forced GC, so short runs are noisy.

`Unparented.*` metrics come from `SceneAnalysisService:GetUnparentedInstancesAsync` and attribute held instances to the script holding them. Verified: `Stats.InstanceCount` does not count instances that are not in the DataModel, so this is the only signal for leaks of unparented instances, and it exists only in Studio.

## 7. Stress and benchmark stages

Each stage: `{ type = ..., name = optional, seconds = 10, rampS = 1, ...params }`. Everything spawned lives under `Workspace.__PerfKitStress` and is destroyed when the stage ends, including on error.

| Type | Params | Runs on | Represents |
|---|---|---|---|
| `idle` | | either | Baseline of the scene as it is |
| `npc` | `count`, `behaviour = "wander"/"idle"/"pathfind"`, `interval`, `radius`, `template = "Path.To.Model"` | server | NPC population. Use `template` to clone the game's real NPC; without it a minimal 2-part Humanoid rig is used |
| `projectiles` | `perSecond`, `lifetime`, `speed`, `mode = "raycast"/"physical"`, `visual` | either | Scripted raycast-stepped or physical projectiles |
| `physics_debris` | `count` | server | Burst of unanchored parts |
| `aoe_queries` | `perSecond`, `radius` | either | Spatial queries from abilities |
| `particles` | `emitters`, `rate`, `lifetime` | server (seen by clients) | Effect density; measure on the client |
| `remote_spam` | `perSecond`, `payloadBytes`, `unreliable` | server | Server-to-client event volume |
| `instance_churn` | `perSecond` | either | Create/destroy pressure |
| `ui_churn` | `perSecond` | client | UI create/destroy pressure |
| `respawn` | `interval` | server | Real `LoadCharacter` cycles for connected players |
| `custom` | `module`, `fn`, `args`, `perSecond` | either | Calls the game's own function, timed as a named scope. This is how to drive real abilities |

Population steps for NPC-heavy games: run 10, 50, 100, 250, 500 as separate stages and stop at the first that breaks budget. Not every architecture reaches the higher steps.

Synthetic stages are not real players: no input, no per-player replication, no character appearance loading, no device limits. Say so in the report and confirm with real clients (Studio multi-client test or a private test server).

## 8. MicroProfiler, Script Profiler, scene analysis

**MicroProfiler through LibMP.** Run `scripts/snippets/microprofiler_capture.luau` with `execute_luau` during a playtest (`Client` or `Server`) while the workload runs. It snapshots the profiler and returns frame-time percentiles plus the top timers by inclusive ms per frame, with their group (Render, Jobs, Physics, ...). Verified working. Limits: script scopes are unnamed unless code is wrapped in `debug.profilebegin(name)` / `debug.profileend()` (which `RuntimeProfiler.scope` and `custom` stages do); iteration is slow (about 5k log entries per frame); `require("@rbx/LibMP")` resolves only from `execute_luau` and the command bar. For the full API load Studio's `rbx-perf-profiling` skill. Tag meanings: https://create.roblox.com/docs/performance-optimization/microprofiler/tag-table.md

**Script Profiler.** `scripts/snippets/script_profiler_capture.luau` drives `ScriptProfilerService` (plugin security, so `execute_luau` only) on the Server datamodel and returns the functions with the most sampled time, with source and line. Verified working for the server. For clients or outside Studio use the manual procedure in section 13.

**Scene analysis.** `scene` wraps `SceneAnalysisService` (playtest only): measured triangles and draw calls per render pass for the current view, per-script Luau memory, unparented instances by holding script, animation and audio memory. For hotspot sweeps and the full interpretation guide load Studio's `rbx-scene-analysis` skill. Exclude shadow passes when judging creator-controllable cost.

## 9. Device and network simulation

- **Device emulation** (`StudioDeviceSimulatorService`, Studio skill `rbx-device-simulator-lua`): set the device before entering Play. It changes viewport, resolution and input. It does not emulate CPU, GPU, memory or thermal limits, so it is useful for UI layout and for making the client render at phone resolution, and useless for predicting phone frame rate.
- **Network simulation** (`settings().Network`, Studio skill `rbx-network-simulator`): latency and jitter are the useful knobs; simulated loss is capped at 0.5%. The settings persist across Studio restarts and places. Read the six values before any benchmark and record them in `networkSimulation`; a "clean" run with leftover latency is not clean. Restore what you found.
- **Graphics quality**: `UserGameSettings.SavedQualityLevel` is readable on the client; Automatic lets the engine change quality mid-run. Ask the user to fix the quality level in the playtest's settings menu and pass it as `graphicsQuality`.

## 10. Static analysis and Guard mode

```bash
python scripts/script_audit.py src/ --json perf-out/script_audit.json          # Rojo tree
python scripts/script_audit.py --dump perf-out/scripts.json --json ...         # exported from Studio
python scripts/script_audit.py src/ --diff-base origin/main --fail-on high     # Guard: changed lines only
python scripts/script_audit.py src/ --streaming                                # add streaming-assumption checks
python scripts/script_audit.py --list-rules
```

For Studio-only projects run `scripts/snippets/export_scripts.luau` in Edit mode (set `BRIDGE`) to write `perf-out/scripts.json`.

The analyzer tracks block structure, so it knows what runs inside `RunService` per-frame callbacks, `BindToRenderStep`, tight wait loops, loops and event handlers. It cannot know call frequency or data sizes: every finding is `static` with a confidence. Confirm with a profile before changing code. Suppress a reviewed line with `-- perf-ok` or `-- perf-ok: rule-id`.

Guard mode for assets: run `audit` in Edit mode on the branch's place and compare counts with the baseline audit (parts, emitters and estimated live particles, shadow lights, unanchored parts, remotes, GuiObjects). Flag increases that cross a threshold or exceed about 10%.

## 11. Comparing and reporting

```bash
python scripts/compare_benchmarks.py before.json after.json --genre hero_shooter --tier desktop \
    --json perf-out/comparison.json --md perf-out/comparison.md [--fail-on-regression]
python scripts/generate_report.py "perf-out/*.json" --notes notes.json --title "..." \
    --genre hero_shooter --tier low_mobile --out report.md --html report.html
```

- Compare one context at a time (server with server, client with client). Exit code 2 means the environments differ (context, device, graphics quality, player count, map, network simulation, viewport, or stage parameters); fix the run rather than using `--force`.
- A change is reported only if it exceeds the threshold percentage, twice the run-to-run noise, and a per-metric floor. Single-trial runs yield `unverified`.
- Named scopes (custom stages, `RuntimeProfiler.scope`) are compared per call, which is the most direct evidence for a code change.
- `generate_report.py` recognises inputs by their `schema`. `notes.json` carries what only you know: `summary`, `changes`, `untested`, `risks`, extra `findings` (with `id`, `severity`, `title`, `detail`, `fix`, `provenance`, optional `effort`, `gameplayRisk`, `category`).
- Budgets: `--genre` picks a preset from `assets/budgets/presets.json`; `--budget file.json` uses a project copy (schema `schemas/performance_budget.json`); `--tier` is `desktop`, `mid_mobile` or `low_mobile`.
- Scores: categories are scored only when their inputs exist; mobile responsiveness needs a benchmark from a physical device; the overall score is withheld for Studio-only data unless `--allow-studio-score` is passed.

## 12. What scripts can and cannot read (verified)

| Item | Status |
|---|---|
| `Stats.HeartbeatTime`, `PhysicsStepTime` (seconds), `DataSendKbps`, `DataReceiveKbps`, `PhysicsSendKbps`, `PhysicsReceiveKbps`, `InstanceCount`, `PrimitivesCount`, `MovingPrimitivesCount`, `ContactsCount` | Readable on client and server. `HeartbeatTimeMs` / `PhysicsStepTimeMs` are deprecated names |
| `Stats.FrameTime`, `RenderCPUFrameTime`, `RenderGPUFrameTime`, `Scene*/Shadows*/UI2D*/UI3D*` draw-call and triangle counts | Client only; they read 0 on a server, so PerfKit omits them there |
| `Stats:GetTotalMemoryUsageMb`, `GetMemoryUsageMbForTag(Enum.DeveloperMemoryTag)` | Readable. In Studio the total includes the Studio process (2-3 GB): use deltas |
| `Stats.DataReceiveKbps` on the Studio play server | Read 0 in testing even while clients fired remotes; do not rely on it in Studio |
| `Stats.InstanceCount` | Counts DataModel instances only, not unparented ones |
| `gcinfo()` | Luau heap in KB. There is no forced GC |
| `StatsItem:GetValue()` (e.g. `Stats.PerformanceStats.Ping`) | Plugin security: `execute_luau` on the Client datamodel only |
| `ScriptProfilerService`, `SceneAnalysisService`, LibMP via `@rbx/LibMP` | `execute_luau` (Studio). `SceneAnalysisService` also answered from game-script context in a Studio playtest |
| `Lighting.Technology` | Not readable, even from plugin context. Use `LightingStyle` and `PrioritizeLightingQuality` |
| `Workspace.StreamingEnabled`, `StreamingMinRadius`, `StreamingTargetRadius`, `StreamingIntegrityMode`, `StreamOutBehavior` | Readable in Edit mode from `execute_luau` |
| `Workspace.ModelStreamingBehavior`, `PhysicsSteppingMethod` | Not readable; reported as unavailable. Check the Properties panel |
| `CollisionFidelity`, `RenderFidelity` | Read through guarded access; if unreadable they are counted as unreadable |
| Per-mesh triangle counts, texture resolution, overdraw, occlusion results | Not readable. Proxies only; use `scene` for measured per-pass totals |
| Per-remote bytes on the wire | No API. `network.tap` estimates from argument types; the MicroProfiler network mode is the official route |
| `UnreliableRemoteEvent` payloads over the size limit | Dropped before delivery: a 1200-byte test payload never reached the server tap |
| `HttpService` from `execute_luau` | Edit mode: allowed to localhost. Playtest: refused |
| `MemStorageService`, `plugin` global | Not available to `execute_luau` |

## 13. Manual capture procedures

Use these when automation is unavailable (real devices, live servers, client Script Profiler). Ask the user to perform them and to send you the files or numbers; do not claim you ran them.

**MicroProfiler dump (desktop client or Studio).** Open the MicroProfiler (`Ctrl+F6`; the docs also mention `Ctrl+Alt+F6`), reproduce the problem, pause with `Ctrl+P`, then Dump > save N frames to HTML. Open the HTML in a browser; for a flame graph use its Export menu. A binary dump (Dump > binary format, `.gprx`) can be analysed offline with LibMP under Lute.

**Server MicroProfiler dump.** In a live or test server, open the Developer Console (`F9`, or type `/console` in chat) > MicroProfiler > ServerProfiler, choose frames (up to 60 per the docs) and start. The dump is saved on the machine that requested it.

**Script Profiler.** Developer Console > ScriptProfiler > choose Client or Server > Record, reproduce, Stop, then Export to JSON (written to the Roblox logs folder). The export has the same `Functions` / `Nodes` / `Categories` shape the capture snippet summarises.

**Memory.** Developer Console > Memory shows categories for client and server. For per-script Luau memory use the LuauHeap tab: take a snapshot, run the cycle (e.g. 20 respawns), take another, compare.

**Performance stats on a device.** In the Roblox menu > Settings enable Performance Stats to show memory, CPU, GPU, send/receive and ping. See `references/mobile-optimization.md` for the full real-device procedure and what to record.

Give imported numbers the provenance `measured` and name the device and build they came from.
