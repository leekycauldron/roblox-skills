# Mobile optimization

Purpose: low-end phones and tablets are the binding constraint for most Roblox experiences. This file gives the device facts, the engineering targets, what Studio emulation can and cannot tell you, and a manual procedure for real-device measurement. Targets here are engineering goals, not guarantees. Studio on a desktop PC says nothing about phone FPS.

Contents
1. Device population facts
2. Targets
3. Low-end realities (memory, thermal, fill-rate, touch UI)
4. What automatic quality already does
5. What Studio device emulation does and does not do
6. Manual real-device testing procedure
7. Decision rules
8. Sources

## 1. Device population facts

From [test-on-hardware](https://create.roblox.com/docs/performance-optimization/test-on-hardware):

| Fact | Value |
|---|---|
| Android share of a typical game's players | about 65% |
| Of those Android players, RAM 2-4 GB | about 60% |
| Of those, RAM 4-8 GB | about 35% |
| Of those, RAM above 8 GB | about 5% |
| Players on devices scoring 10,000-20,000 Passmark | over 50% |
| Suggested test devices | Infinix Smart 9, Motorola Moto G05, Oppo A18, Amazon Fire HD 10 (2023), Samsung Galaxy S22 Ultra |

These are Roblox's published averages for a typical game, not your game. Check your own Performance Dashboard ([monitor](https://create.roblox.com/docs/performance-optimization/monitor)) before choosing a baseline device.

## 2. Targets

| Target | Frame budget | Status |
|---|---|---|
| 30 FPS on baseline low-end device | 33.33 ms | Minimum. Treat misses as defects. |
| 60 FPS where feasible | 16.67 ms | Goal for mid/high devices and light scenes. |

Budgets from [identify](https://create.roblox.com/docs/performance-optimization/identify). Pick a baseline device from section 1 and record it in the report. Roblox publishes no universal draw-call, triangle or instance budget; [design](https://create.roblox.com/docs/performance-optimization/design) only shows how to derive your own limit from a baseline device. Do not invent a pass/fail number; derive one from measurements on the baseline device.

## 3. Low-end realities

| Constraint | What happens | Measure | Risk of the fix |
|---|---|---|---|
| Memory (2-4 GB devices) | Client crashes when the OS kills the app. Roblox says a client crash rate above 2-3% warrants investigation ([identify](https://create.roblox.com/docs/performance-optimization/identify)). | `Stats:GetTotalMemoryUsageMb()`, Developer Console Memory tool (PlaceMemory by tag), LuauHeap snapshots | Smaller textures and less streamed-in content reduce fidelity |
| Thermal throttling | Sustained load heats the device and the OS lowers clocks, so FPS decays over minutes. Roblox's thermal test is 10-15 minutes of active play. | FPS and frame time at minute 1 vs minute 10-15 | Lowering sustained load can mean lower fidelity |
| GPU fill-rate / overdraw | Large transparent layers, particles and full-screen effects cost per pixel, which hurts mobile GPUs first. Red frame bars in MicroProfiler mean render-bound with GPU wait over 2.5 ms ([microprofiler](https://create.roblox.com/docs/performance-optimization/microprofiler)). | `Stats.RenderGPUFrameTime`, MicroProfiler frame colours | Fewer or smaller transparent layers changes the look |
| Touch UI | Many animated GuiObjects, UILayouts and tweens cost CPU on the main thread. | MicroProfiler tags `Render/PreRender/UpdateUILayouts`, `Render/PreRender/TweenService`; `Stats.UI2DDrawcallCount` | Simplified HUD changes UX; keep touch targets usable |

Memory note: `Stats.GetMemoryUsageMbForTag` returns 0 and warns when `Stats.MemoryTrackingEnabled` is false; gate on it ([research](#8-sources)). `GetTotalMemoryUsageMb` is OS-reported and matches Task Manager.

## 4. What automatic quality already does

Documented in the research file and Roblox pages:
- Shadows (and the `ShadowMapSystem` job) are not performed at quality levels below 4 ([tag-table](https://create.roblox.com/docs/performance-optimization/microprofiler/tag-table), [improve](https://create.roblox.com/docs/performance-optimization/improve)).
- Draw distance is engine-controlled. Even at the lowest quality it is at least 500 studs. There is no Camera property for max render distance; do not design around exact distances ([design](https://create.roblox.com/docs/performance-optimization/design)).
- `MeshPart.RenderFidelity = Automatic` picks mesh detail by distance: under 250 studs highest, 250-500 medium, beyond 500 lowest ([RenderFidelity](https://create.roblox.com/docs/reference/engine/enums/RenderFidelity)).
- Particle rate scaling by quality level: commonly described, but NOT confirmed in the research file. Do not assume exact behavior; test on device.

Script access: `UserSettings().GameSettings.SavedQualityLevel` is readable (Security None), but Roblox advises against changing effects based on it. `settings().Rendering.QualityLevel` and `GraphicsQualityLevel` are not available to game scripts. So per-device quality tiers must come from your own measurement (frame time), not from reading the quality setting.

The skill's `assets/runtime/quality_manager.luau` provides adaptive quality (Low/Medium/High/Ultra/Auto). It only touches instances tagged as cosmetic and uses hysteresis. Use it for cosmetic detail only; never for gameplay-relevant objects.

## 5. Studio device emulation: what it is and is not

Studio has `StudioDeviceSimulatorService` (covered by Studio's built-in `rbx-device-simulator-lua` skill).

| Emulated | NOT emulated |
|---|---|
| Viewport size, resolution, orientation | CPU speed |
| Touch/input mode, safe areas | GPU speed and fill-rate |
| UI layout at phone aspect ratios | Memory limits and OS memory kills |
| | Thermal throttling |
| | Mobile graphics driver behavior |

Rules: use it to check UI layout, scaling, safe areas and touch input. Never quote Studio FPS or `RenderGPUFrameTime` as a phone result. Any report that includes Studio numbers must label them "desktop Studio, not representative of mobile". PerfKit commands run in Studio (`profile`, `rendering`, `ui`, `memory.cycles`) give relative before/after comparisons on the same machine only.

## 6. Manual real-device testing procedure

The agent cannot do this; give the developer these steps and ask them to return the data. Do not publish anything or change place settings without developer authorization.

1. Pick the baseline device (section 1). Charge to above 50%, close other apps, note the room is not hot.
2. Ask the developer to publish the build to a private test place (a separate place or a private/unlisted copy). Publishing is a developer action; do not do it yourself without explicit authorization. Never test on the live production place.
3. Join the test place on the device.
4. Record the conditions in the table below before starting.
5. Enable overlays. Settings menu -> MicroProfiler: On, then from a computer on the same network open the shown `IP:port` in a browser. The page shows the 30 most recent frames; append `/90` for more; "Re-capture" refreshes ([microprofiler](https://create.roblox.com/docs/performance-optimization/microprofiler)). Mobile uses Network verbosity Low by default.
6. Open the Developer Console from Settings -> Developer Console (or `/console` in chat) for Memory, LuauHeap and ScriptProfiler ([developer-console](https://create.roblox.com/docs/studio/developer-console)). Performance Stats is `Ctrl+Alt+F7` on desktop; a phone has no keyboard shortcut, so check the Settings menu for the stats option (not documented in the research file; UNVERIFIED).
7. Run each scenario 3 times (idle spawn, busiest combat/NPC scene, fastest traversal, UI-heavy menu, 10-15 minute sustained play).
8. For each run capture: MicroProfiler "Save to file" HTML from the web UI at the worst moment, Developer Console memory screenshot, and observed FPS at start and end.
9. Cool down between runs: let the device return to room temperature (about 10 minutes, screen off) so run 2 does not inherit run 1's heat.
10. Return files and the condition table to the agent. The agent compares with `scripts/compare_benchmarks.py` and writes up with `scripts/generate_report.py`.

Record for every run:

| Field | Example |
|---|---|
| Device model | (exact model) |
| OS and version | |
| Roblox graphics quality setting | Automatic or fixed level |
| Thermal state | cool / warm / hot to touch |
| Battery saver | on / off |
| Battery level | |
| Network type | Wi-Fi / 4G / 5G |
| Scenario and run number | |
| Build or commit id | |

Shortcut caveat: the docs list both `Ctrl+F6` and `Ctrl+Alt+F6` for the desktop MicroProfiler; on mobile use the Settings toggle.

## 7. Decision rules

| Observation on baseline device | Likely area | Next step |
|---|---|---|
| Frame bars red or blue in MicroProfiler | GPU/render bound | See rendering-optimization.md |
| Frame bars orange | CPU: scripts, physics, animation | See npc-optimization.md and `scripts/script_audit.py` |
| FPS decays over 10-15 min, recovers after cooldown | Thermal throttling | Reduce sustained load, not peak |
| Client crash or memory climbing | Memory | Check texture sizes, streaming (streaming-strategy.md), `memory.cycles` |
| Good on desktop Studio, bad on phone | Expected | Trust the phone |

## 8. Sources

- https://create.roblox.com/docs/performance-optimization/test-on-hardware
- https://create.roblox.com/docs/performance-optimization/design
- https://create.roblox.com/docs/performance-optimization/identify
- https://create.roblox.com/docs/performance-optimization/improve
- https://create.roblox.com/docs/performance-optimization/monitor
- https://create.roblox.com/docs/performance-optimization/microprofiler
- https://create.roblox.com/docs/performance-optimization/microprofiler/tag-table
- https://create.roblox.com/docs/studio/developer-console
- https://create.roblox.com/docs/reference/engine/enums/RenderFidelity
- https://create.roblox.com/docs/reference/engine/classes/UserGameSettings
- Research file: research_roblox.md (verified 2026-11-30)
