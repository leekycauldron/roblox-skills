# NPC optimization

Purpose: keep crowds of NPCs inside the server Heartbeat budget and the client frame budget without removing NPCs that gameplay needs. NPC cost comes from the character controller (Humanoid), animation, pathfinding, AI logic and replication. Reduce update frequency and detail by distance and importance; keep behavior near players identical. Population targets are not achievable for every architecture; measure and stop at the first step that breaks budget.

Contents
1. Where NPC cost comes from
2. Humanoid overhead and alternatives
3. Pathfinding
4. Staggered AI and time budgets
5. Distance-based AI and animation detail
6. Spatial hashing for targets
7. Client cosmetics, light server simulation
8. Network ownership
9. Lifecycle and pooling
10. Benchmarking at 10/50/100/250/500
11. Sources

## 1. Where the cost shows up

| Cost | MicroProfiler tag / counter | Notes |
|---|---|---|
| Humanoid step | `Simulation/gameStepped/stepHumanoid` | per Humanoid, per frame |
| Animation | `Simulation/gameStepped/stepAnimation` | animation on server and client |
| Pathfinding | `computePath`, `rasterizeTile`, `preprocess/getPrimitivesOverlapping` | memory tag `Navigation` |
| Physics | `stepContacts`, `stepWorld`; `Stats.PhysicsStepTime`, `ContactsCount`, `MovingPrimitivesCount` | many moving parts |
| Scripts | Script Profiler, Heartbeat | AI loops |
| Replication | `Replicator/ProcessPackets`, `Stats.DataSendKbps` | position and animation traffic |
| Avatar invalidation | `updateInvalidatedFastClusters` over 4 ms | editing avatar hierarchy after creation |

Tags from [tag-table](https://create.roblox.com/docs/performance-optimization/microprofiler/tag-table); NPC guidance from [improve](https://create.roblox.com/docs/performance-optimization/improve#humanoids). PerfKit `npc` command reports NPC counts and per-step costs; `stress` stage type `npc` ramps populations.

## 2. Humanoid overhead and options

| Option | Effect | Measure | Gameplay risk |
|---|---|---|---|
| `Humanoid:SetStateEnabled(state, false)` for unused states (e.g. Climbing) | Official advice; fewer state checks | `stepHumanoid` time | NPC cannot enter that state; disable only states the NPC never needs |
| `Humanoid.EvaluateStateMachine = false` | Disables internal physics and state machine: no forces, no floor or ladder sensors, no collision changes | `stepHumanoid`, `PhysicsStepTime` | NPC will not walk, stand or fall by itself. Use only for static or fully script-driven NPCs |
| `AnimationController` + `Animator` for static NPCs | No Humanoid state machine | `stepHumanoid` gone, `stepAnimation` remains | Lose Humanoid features (health, MoveTo) |
| Custom controller + `AnimationController` for moving NPCs | You own movement | frame time at population | More code, more bugs; test slopes and collisions |
| `ControllerManager` (+ ControllerBase subclasses) | Physics-based character controller alternative | `stepWorld` and script cost | Different movement feel; test thoroughly |

Rules:
- Use `Animator:LoadAnimation`. `AnimationController:LoadAnimation` is deprecated.
- Do not edit the avatar hierarchy after creation; use `Motor6D.Transform` for procedural animation instead of changing C0/C1.
- Play NPC animations on the client when the NPC is cosmetic or far away (section 7).
- `Workspace.ClientAnimatorThrottling` exists; whether it is scriptable at runtime is UNVERIFIED. Treat as an edit-time setting and ask the developer.
- Check with a benchmark that disabling a state did not break navigation (jumping onto ledges, falling).

## 3. Pathfinding

[Pathfinding](https://create.roblox.com/docs/characters/pathfinding) limits: straight-line start-to-finish distance must not exceed 3,000 studs; node budget is 20,000 nodes; waypoint Y within +/-65,536 studs.

| Pattern | Do | Avoid |
|---|---|---|
| `PathfindingService:CreatePath(params)` | Create once per NPC (or per agent type) and reuse the Path object | Creating a Path every update |
| `Path:ComputeAsync` | Recompute on a timer (for example 0.5-2 s), when the target moves farther than a threshold, or on `Path.Blocked` | Calling it every frame or inside a Heartbeat loop |
| Crowds | Share one computed path between agents with similar start and end; follow a leader | One path per NPC per tick |
| Agents far from players | Use straight-line steering or simple waypoints | Full navmesh queries for unseen NPCs |
| World changes | Reduce part count and navmesh tile invalidation (moving anchored parts re-rasterizes tiles) | Constantly resizing walls near NPC areas |

Use `Path.Blocked` and `Path.Unblocked` to react to blockage, and `Path:CheckOcclusionAsync` for a waypoint check. Do not use the deprecated `ComputeRawPathAsync`, `ComputeSmoothPathAsync`. `scripts/script_audit.py` rule `pathfinding-in-loop` flags ComputeAsync inside loops.

"Flow-field" style shared guidance for large crowds has no Roblox API: you write it. A coarse grid with precomputed directions toward a goal is one design; measure it against per-NPC paths before adopting.

Measure: `computePath`/`rasterizeTile` time in MicroProfiler, paths computed per second (count in your own code), server Heartbeat. Risk: stale paths make NPCs walk into new obstacles; keep the Blocked handler.

## 4. Staggered AI updates and time budgets

Never run every NPC's AI each frame. Use `assets/runtime/update_scheduler.luau`: staggered, time-budgeted updates. Typical pattern:
- Split NPCs into N buckets; update bucket `frame % N` each tick.
- Give each frame an AI time budget (for example 1-2 ms); measure with `os.clock()` and stop when exhausted; resume next frame.
- Use priority tiers: near the player updates often, distant NPCs rarely.
- Wrap work with `debug.profilebegin("NPC_AI")` / `debug.profileend()` so it shows in MicroProfiler.

Measure: server Heartbeat time (`Stats.HeartbeatTime`, Developer Console Server Jobs) at fixed population before and after. Risk: slower reaction times for distant NPCs; keep near-player and combat-active NPCs at full rate.

Parallel Luau can help AI logic (raycast checks, scoring) when work is split across several Actors; instances cannot be modified in parallel phases. `WorldRoot:Raycast` and `GetPartBoundsInRadius` are thread-safe; `Shapecast` is not ([multithreading](https://create.roblox.com/docs/scripting/multithreading)). Try it only if serial scheduling is not enough.

## 5. Distance-based AI and animation detail

| Distance band (tune per game) | AI | Animation | Replication |
|---|---|---|---|
| Near | full rate | full | normal |
| Mid | reduced rate | reduced (fewer tracks, no IK) | normal |
| Far | idle/simplified or dormant | paused or cosmetic only | consider not simulating |

Spawn NPCs only near players where design allows ("spawn only near players", pool them). Always preserve the gameplay outcome: a distant NPC that matters (a boss, a quest NPC) must keep state even when its animation stops. Measure frame time and Heartbeat with 3 players spread out vs clustered.

## 6. Spatial hashing for targets

All-pairs distance checks between NPCs and targets grow with N squared. Use `assets/runtime/spatial_hash.luau` for nearest-target and aggro lookups; update an NPC's cell only when it moves a cell. `scripts/script_audit.py` rule `all-pairs-distance` flags the quadratic pattern. Alternatively `workspace:GetPartBoundsInRadius` with `OverlapParams` (`MaxParts`, collision group filter) for occasional queries; do not use `BruteForceAllSlow` in live experiences. Measure script time in Script Profiler before and after. Risk: cell size too large or small hides targets or wastes lookups; test at the edge of the aggro radius.

## 7. Client cosmetics with light server simulation

For large crowds, the server owns lightweight state (position, health, target), and clients render cosmetic representations (models, animation, effects) from that state. Savings: server animation and physics for crowd members, replication of part CFrames. Costs and risks:
- Hits and collisions that matter must be decided by server state, not by the client's cosmetic model (exploit risk).
- Cosmetic positions must be smoothed from low-rate server updates (interpolate); mismatch looks like drift.
- Use buffers or compact tables for batched updates; `UnreliableRemoteEvent` payloads over 1,000 bytes are dropped; client-to-server throttle is about 500 requests/s per client per remote type ([remote](https://create.roblox.com/docs/scripting/events/remote)).
- Measure `Stats.DataSendKbps` on the server and client frame time.
This is an architecture change: get developer approval first.

## 8. Network ownership

`BasePart:SetNetworkOwner(player)` hands physics simulation of an NPC to a client, moving cost from the server to that client. `SetNetworkOwner(nil)` keeps it on the server. The server always owns anchored parts. Security trade-off: a client that owns an NPC can send forged positions, so any NPC that affects scoring, damage or economy should stay server-owned or be validated. Use `SetNetworkOwnershipAuto()` for default behavior. Measure with Studio Visualization Options -> Network owners and `Stats.PhysicsSendKbps`. See [network-ownership](https://create.roblox.com/docs/physics/network-ownership).

## 9. Lifecycle and pooling

Pool NPCs instead of Clone/Destroy churn: `assets/runtime/object_pool.luau`. On release: stop animations, disconnect events, clear targets and path state, reposition, reset health. Destroyed or unparented instances still referenced leak memory (`Stats.InstanceCount` does not count them; in Studio `memory.cycles` reports them as `Unparented.*`); check with `memory.cycles` and the LuauHeap "Unparented Instances" view. Risk: stale state on reuse; add a reset test.

## 10. Benchmarking NPC populations

Populations of 10, 50, 100, 250 and 500 are test steps, not promises. They are not achievable for every architecture or every device. Procedure:
1. Use `stress` with stage type `npc`, or `benchmark`, with identical NPC behavior at each step. Fix camera, player count and map region.
2. At each step (10, 50, 100, 250, 500) record: server `Stats.HeartbeatTime` (budget about 16.67 ms at 60 Hz), client `FrameTime`, `PhysicsStepTime`, `DataSendKbps`, `Stats:GetTotalMemoryUsageMb()`, `InstanceCount`.
3. Run each step 3 times; use the median.
4. Stop at the first step that breaks budget. Report the last passing step as the measured capacity, with the architecture and device.
5. Apply one optimization at a time and re-run with `scripts/compare_benchmarks.py`.
6. Test the client on a real phone for the cosmetic side (mobile-optimization.md section 6); server numbers come from a published test server, not Studio.

## 11. Sources

- https://create.roblox.com/docs/characters/pathfinding
- https://create.roblox.com/docs/reference/engine/classes/PathfindingService
- https://create.roblox.com/docs/reference/engine/classes/Path
- https://create.roblox.com/docs/reference/engine/classes/Humanoid
- https://create.roblox.com/docs/reference/engine/classes/ControllerManager
- https://create.roblox.com/docs/reference/engine/classes/AnimationController
- https://create.roblox.com/docs/performance-optimization/improve
- https://create.roblox.com/docs/performance-optimization/microprofiler/tag-table
- https://create.roblox.com/docs/scripting/multithreading
- https://create.roblox.com/docs/scripting/events/remote
- https://create.roblox.com/docs/physics/network-ownership
- Research file: research_roblox.md (verified 2026-11-30)
