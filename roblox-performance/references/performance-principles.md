# Performance Principles

Purpose: the method every other reference in this skill assumes. Read it before proposing any change. Performance work on Roblox fails in three ways: optimizing something that was never measured, reporting numbers without saying where they came from, and trading gameplay, visuals or security for speed nobody needed. This file gives the order of operations, the budgets, the labels that go on every number, and the rules for ranking and refusing work.

## Contents
1. Measurement-first method
2. Frame budgets
3. Percentiles, not average FPS
4. CPU-bound vs GPU-bound
5. Client vs server costs
6. Provenance labels
7. Ranking fixes
8. What must be preserved
9. When NOT to optimize
10. Sources

## 1. Measurement-first method

Do these steps in order. Do not skip to step 4.

1. State the symptom with a number: "client frame time P95 is 31 ms on the baseline device", not "it lags".
2. Reproduce it in a repeatable scenario (same place, same player count, same actions). Use `stress` or `benchmark` PerfKit commands when the scenario needs generating load.
3. Locate the cost. Start wide (`profile`, `game_profile`), then narrow (`scopes`, `instances`, `rendering`, `physics`, `npc`, `ui`, `streaming`). Static findings from `scripts/script_audit.py` are leads, not evidence.
4. Change one thing.
5. Re-measure the same scenario. Compare with `scripts/compare_benchmarks.py`. Keep the change only if the number moved by more than run-to-run noise.
6. Write the result with `scripts/generate_report.py`, with provenance labels on every number.

Official loop: design, identify, improve, monitor ([overview](https://create.roblox.com/docs/performance-optimization)). Profile on the real target device where possible; Studio on a desktop hides mobile problems ([test on hardware](https://create.roblox.com/docs/performance-optimization/test-on-hardware)).

Run-to-run noise: repeat the scenario at least 3 times and look at the spread before calling a 5% difference real. If the spread is larger than the effect, the claim is `assumption`, not `measured`.

## 2. Frame budgets

| Target | Budget per frame |
|---|---|
| 30 FPS | 33.33 ms |
| 60 FPS | 16.67 ms |
| 120 FPS | 8.33 ms |
| 240 FPS | 4.17 ms |

Source: [identify](https://create.roblox.com/docs/performance-optimization/identify), [MicroProfiler](https://create.roblox.com/docs/performance-optimization/microprofiler). The client defaults to a 60 FPS cap (users can raise it to 240 on Windows). The server heartbeat is capped at 60.

The budget covers everything in the frame: scripts, physics, animation, networking, and render submission. A script that costs 4 ms uses a quarter of a 60 FPS frame. When reporting, convert to ms per frame first and share of budget second.

Roblox publishes no universal draw call, triangle or instance count budget. The docs give only an illustrative example of deriving your own limit for a baseline device. Do not quote a draw-call or triangle "limit". Derive one from a measured baseline device and label it `assumption` until the device is measured.

## 3. Percentiles, not average FPS

Average FPS hides spikes. A game averaging 58 FPS with a 120 ms hitch every 3 seconds feels broken.

| Statistic | Use it for |
|---|---|
| Median (P50) | Typical frame. What the player feels most of the time. |
| P95 | One frame in 20 is worse than this. Sustained roughness. |
| P99 | One frame in 100. Hitches, GC pauses, spawn bursts, asset loads. |
| Max | Only to find the hitch to investigate. Do not gate on it. |
| Average | Avoid. Acceptable only alongside percentiles. |

Rules:
- Collect per-frame samples (`Stats.FrameTime` is seconds, client scripts only; `Stats.HeartbeatTime` is seconds). Compute percentiles over a window of several hundred frames or more. Report the sample count.
- Discard a warm-up period (asset loading, streaming-in, JIT) and say how long it was.
- Frame time in ms is the unit. FPS = 1 / FrameTime is derived and non-linear: going from 30 to 31 FPS saves 1.08 ms, 60 to 61 saves 0.27 ms.
- `Stats.HeartbeatTimeMs` and `Stats.PhysicsStepTimeMs` are deprecated. Use `HeartbeatTime` and `PhysicsStepTime` (seconds).

Confirm the improvement: P95 and P99 frame time on the same scenario before and after, via `profile` / `benchmark` and `scripts/compare_benchmarks.py`.

## 4. CPU-bound vs GPU-bound

Decide this first. Script fixes do nothing for a GPU-bound client, and fewer triangles do nothing for a script-bound one.

| Signal | Reading |
|---|---|
| MicroProfiler frame bar orange (Jobs wall time > Render wall time) | CPU-bound: scripts, physics, animation. |
| Frame bar blue | Render-bound. |
| Frame bar red | Render-bound and GPU wait over 2.5 ms. |
| `Stats.RenderGPUFrameTime` high vs `RenderCPUFrameTime` | GPU side. |
| `Stats.SceneDrawcallCount` / `SceneTriangleCount` / `Shadows*` high | Likely render cost; compare to a baseline, not a fixed number. |
| Large `Heartbeat`, `Simulation/*`, script tags | CPU work you can attribute to code. |

Source: [MicroProfiler](https://create.roblox.com/docs/performance-optimization/microprofiler), [Stats](https://create.roblox.com/docs/reference/engine/classes/Stats). Open the MicroProfiler with `Ctrl+F6` or `Ctrl+Alt+F6` (the docs disagree; try both).

If neither side is clearly dominant, the frame is likely waiting on something else (vsync, thermal throttling, streaming). Say so and mark it `assumption`.

## 5. Client vs server costs

| | Client | Server |
|---|---|---|
| Budget | Per-device frame time (16.67 ms @60) | Heartbeat steps per second (capped at 60) |
| Cost drivers | Rendering, UI layout, animation, particles, local scripts | Scripts for all players, physics for owned parts, replication, pathfinding |
| Does not do | Authoritative game logic | Rendering (so Render*/Scene* stats are not meaningful there; values on server are unverified, expect 0) |
| Scales with | Scene complexity near the camera, device class | Player count, NPC count, simulated parts |
| Memory | Device RAM (low-end Android: 2-4 GB for ~60% of Android players) | `6.25 GiB + 100 MiB x peak connected players`; keep under 50% |

Source: [identify](https://create.roblox.com/docs/performance-optimization/identify), [test on hardware](https://create.roblox.com/docs/performance-optimization/test-on-hardware).

Moving cost from server to client is a valid fix only for cosmetic work (see section 8). Moving cost from client to server fixes nothing if the server was the bottleneck at scale.

Server numbers: Developer Console, Server Jobs tab, Heartbeat row, "Steps Per Sec"; Server Stats tab for average ping; MicroProfiler server recording from the Developer Console (max 60 frames, max 4 s delay) ([developer console](https://create.roblox.com/docs/studio/developer-console)).

## 6. Provenance labels

Every number in a report carries exactly one label. A reader must be able to tell a measurement from a guess.

| Label | Meaning | Example |
|---|---|---|
| measured | Read from a profiler, Stats property, or timer in a run you executed | "P95 frame time 24.1 ms (measured, `profile`, 900 frames, Studio, desktop)" |
| config | Read from a property or setting in the place file | "StreamingTargetRadius 1024 (config)" |
| static | Derived by reading code without running it | "3 `GetDescendants` calls inside Heartbeat (static, `script_audit.py`)" |
| estimate | Computed from measured inputs by stated arithmetic | "Saves ~1.2 ms/frame: 0.4 ms per call x 3 calls (estimate)" |
| assumption | Believed but not checked; state what would verify it | "Mobile P95 will be ~2x desktop (assumption, no device tested)" |
| unavailable | The tool or API cannot provide it here | "Per-remote bytes (unavailable: no API; use MicroProfiler network view)" |

Why: agents and humans act on numbers. An estimate that reads like a measurement gets a wrong fix prioritized. Also record the environment: Studio vs live, device, player count, `--!optimize` level (Studio testing defaults to 1, live games default to 2, so Studio script timings differ from live).

Never invent a capability. Examples of `unavailable` on Roblox: per-remote byte counts, triangle count property on a MeshPart, `Lighting.Technology` reads from game scripts, `StatsItem:GetValue()` outside plugins, forced garbage collection. When a tool is restricted to plugins or Studio, say so.

## 7. Ranking fixes

Score each candidate:

priority = measured impact x frequency x scaling risk

| Factor | How to get it |
|---|---|
| Measured impact | ms per occurrence, or MB, from a profile. A `static` finding with no profile gets impact "unknown" and ranks below measured ones. |
| Frequency | Per frame, per second, per player, per event. A 0.05 ms cost every frame (3 ms per second of CPU at 60 FPS) can outrank a 5 ms cost that happens once per round. |
| Scaling risk | How cost grows with players, NPCs, parts, session length. O(n^2) loops and unbounded tables rank up even if they are cheap today. |

Order: (1) things that break the budget now, (2) things that will break it at target scale, (3) leaks, (4) everything else. Include effort and risk to gameplay as tie-breakers. Report the top 3 to 5, not every finding.

Confirm the ranking was right: after the top fix, re-profile. If the frame did not improve, the ranking was wrong; update it from the new profile instead of continuing down the old list.

## 8. What must be preserved

Optimization that changes the game is a design change. Ask before doing it.

| Preserve | Rule |
|---|---|
| Gameplay | Same outcomes for the same inputs. Do not lower tick rates, hit detection precision or spawn counts without the owner agreeing. |
| Visual identity | Do not strip lighting, effects, materials or particle density to win milliseconds when a cheaper equivalent exists. Prefer pooling, culling and level-of-detail to deletion. The docs advise against changing effects based on `SavedQualityLevel` ([design](https://create.roblox.com/docs/performance-optimization/design)). |
| Server authority | Damage, purchases, currency, inventory, progression, competitive outcomes and movement validation stay on the server. Never trade exploit resistance for lower server load. See `network-optimization.md`. |
| Determinism for players | Network ownership changes and physics settings can change what players see and what they can exploit. Treat as gameplay/security decisions. |

Cosmetic work (debris, hit sparks, UI tweens, ambient animation) may move to the client. Authoritative state may not.

## 9. When NOT to optimize

| Situation | Action |
|---|---|
| No measurement shows a problem | Do not change code. Report "within budget" with the numbers. |
| Cost is under about 1% of the frame budget and not growing | Leave it. Readability beats a 0.1 ms win. |
| Only a micro-optimization is available (see `luau-optimization.md`, harmless patterns) | Leave it. |
| Fix needs a gameplay, visual or security change the owner has not approved | Report it as an option with its trade-off. |
| Cost is in a path that runs once (load, round start) and is under a few ms | Leave it unless it causes a visible hitch (P99). |
| The bottleneck is the other side (GPU vs CPU, server vs client) | Fix the correct side or report it. |
| Measured on a device far above the target (high-end desktop) | Mark conclusions `assumption` for low-end devices; test on a low-end device before claiming done. |
| Memory is growing but plateaus | That is a cache or warm-up, not a leak. See `memory-management.md`. |

An honest "no change needed, here are the numbers" is a valid result.

## Sources

- https://create.roblox.com/docs/performance-optimization
- https://create.roblox.com/docs/performance-optimization/identify
- https://create.roblox.com/docs/performance-optimization/design
- https://create.roblox.com/docs/performance-optimization/test-on-hardware
- https://create.roblox.com/docs/performance-optimization/microprofiler
- https://create.roblox.com/docs/studio/developer-console
- https://create.roblox.com/docs/reference/engine/classes/Stats
