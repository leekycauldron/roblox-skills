# Known limitations

What this skill cannot do, grouped by cause. State the relevant ones in every report instead of working around them silently.

## Platform limits (no tool can fix these from scripts)

- **No device performance from Studio.** Studio runs on the developer's PC. Device emulation changes viewport and input only. Mobile frame rate, thermal throttling and memory limits need a physical device (procedure in `mobile-optimization.md`).
- **No forced garbage collection in Luau.** Memory readings are post-settle minimums and carry collector timing noise. Leak verdicts need 20+ cycles and are evidence, not proof.
- **No per-remote byte counts.** `network.tap` estimates payload size from argument types. Whole-connection kbps is measured, but covers all replication, and `DataReceiveKbps` read 0 on the Studio play server in testing.
- **Sending side of remotes is invisible.** The tap counts what arrives in the tapped context. `FireAllClients` fan-out is inferred by tapping one client. RemoteFunctions are listed, not counted. Oversized UnreliableRemoteEvent payloads are dropped before the tap sees them.
- **Unparented instance leaks are visible only in Studio**, through `SceneAnalysisService`. `Stats.InstanceCount` does not count them.
- **Not readable:** per-mesh triangle counts, texture resolution, overdraw, occlusion results, `Lighting.Technology`, `Workspace.ModelStreamingBehavior`, `Workspace.PhysicsSteppingMethod`. Rendering findings based on counts are proxies and say so.
- **Studio memory totals include the Studio process** (2-3 GB observed). Use growth, not absolute size.
- **Studio runs Luau at optimization level 1 and without client native code generation**; live servers and clients differ. Script timings are relative, not absolute.
- **Frame caps hide headroom.** A capped client or server reports about 16.7 ms until it saturates. Use Heartbeat/physics step time, render CPU/GPU time, and MicroProfiler group times to see load below the cap.

## Tool limits

- **Static analysis is pattern-based.** `script_audit.py` tracks blocks, loops, per-frame callbacks and event handlers, but not types, data flow across files, call frequency or data sizes. It misses problems hidden behind helper functions or modules, and can flag code that is rarely executed. It does not parse every Luau construct; unusual formatting can hide a pattern.
- **Synthetic stress is not real play.** Built-in NPC rigs are minimal 2-part Humanoids, projectiles are plain parts, and no stage reproduces player input, per-player replication or character appearance loading. Use `template` and `custom` stages to drive the game's real content, and still confirm with real clients.
- **One context per benchmark.** Client and server are measured separately; in a Studio playtest they share one machine, so each side's numbers include the other's load.
- **ConnectionTracker is opt-in.** It counts only connections, tasks and instances routed through it. Nothing can enumerate all connections in a game.
- **The network tap must start after game initialisation.** A remote with no listener queues events for its first listener; the tap must not be first.
- **MicroProfiler script scopes are unnamed** unless code is wrapped in `debug.profilebegin`/`profileend`. Scope labels are not exposed by LibMP yet.
- **Script Profiler automation covers the server in Studio.** Client captures and live games need the Developer Console.
- **Scores are heuristics.** Categories without inputs are not scored; the overall score is withheld for insufficient or Studio-only data. A score is never a prediction of device performance.
- **Guard mode for assets** compares audit counts between two place states; it does not understand art intent.
- **Shared Studio.** If another session stops the playtest, in-flight jobs are lost. Keep measurements in single calls and re-run.

## Needs a human, more clients, or a device

| Need | Why |
|---|---|
| Physical low-end and mid-range phones | Real frame rate, memory, thermal behaviour |
| Multi-client test (Studio test server with N clients, or a private server) | Per-player replication, real network ownership, character load, full-server combat |
| Developer Console captures on live/test servers | Server MicroProfiler dumps, client Script Profiler, LuauHeap snapshots |
| Fixed graphics quality during benchmarks | Automatic quality changes results between runs |
| Developer decisions | Budgets, which effects are gameplay-critical, enabling streaming, network ownership, publishing |
| Visual review | Confirming an optimization kept the intended look |
