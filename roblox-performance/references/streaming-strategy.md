# Streaming strategy

Purpose: instance streaming loads and unloads parts of the world around each player, which cuts client memory, join time and render load on large maps. It also changes what exists on the client at any moment, so code that assumes the whole map is present breaks. Firm rule: never enable StreamingEnabled without the compatibility audit (section 3) and explicit developer approval. Most streaming settings can only be set in Studio at edit time.

Contents
1. Properties and enums
2. Edit-time vs runtime
3. Compatibility audit before enabling
4. Failure cases to test
5. Gameplay-critical objects: Persistent and Atomic
6. Replication focus
7. Map segmentation and persistent-model budget
8. Measuring the effect
9. Decision rules
10. Sources

## 1. Properties and enums

From [streaming](https://create.roblox.com/docs/workspace/streaming) and the reference pages in the research file:

| Workspace property | Notes |
|---|---|
| `StreamingEnabled` | master switch |
| `StreamingMinRadius` | default 64; area always kept loaded |
| `StreamingTargetRadius` | default 1024; area the engine tries to load |
| `StreamingIntegrityMode` | Default, Disabled, MinimumRadiusPause, PauseOutsideLoadedArea (recommended) |
| `StreamOutBehavior` | Default, LowMemory, Opportunistic |
| `ModelStreamingBehavior` | Default, Legacy, Improved (recommended) |
| `PredictiveStreamingMode` | Default (= Disabled), Enabled, Disabled |
| `EnableSLIMAvatars` | needs StreamingEnabled, a saved place and Team Create |

| Enum | Values |
|---|---|
| `Model.ModelStreamingMode` | Default 0, Atomic 1, Persistent 2, PersistentPerPlayer 3, Nonatomic 4 |
| `ModelLevelOfDetail` | Automatic 0 (currently = Disabled), StreamingMesh 1, Disabled 2, SLIM 4 |
| `FrustumStreamingMode` | Default (= Disabled), Enabled, Disabled, Automatic |

The docs call the Workspace properties non-scriptable: set them on the Workspace object in Studio. `Workspace:ApplyRecommendedStreamingSettings()` is PluginSecurity (plugins only). Do not call it without developer approval, because it changes several settings at once.

Readability (verified in Studio): from a plugin in Edit mode, `StreamingEnabled`, `StreamingMinRadius`, `StreamingTargetRadius`, `StreamingIntegrityMode` and `StreamOutBehavior` are readable. `Workspace.ModelStreamingBehavior` is NOT readable from plugin context there. Whether a game script can read these at runtime is UNVERIFIED by docs; wrap reads in `pcall`. PerfKit `streaming` reads what it can and reports the rest as unreadable.

## 2. Edit-time vs runtime

| Item | When |
|---|---|
| Workspace streaming properties above | Edit time in Studio only |
| `Model.LevelOfDetail` | Edit time (`PluginOrOpenCloud` capability) |
| `Model.ModelStreamingMode` | Runtime scriptable (Security None) |
| `Model:AddPersistentPlayer(player?)`, `:RemovePersistentPlayer`, `:GetPersistentPlayers()` | Runtime |
| `Player.ReplicationFocus`, `Player:AddReplicationFocus(part)`, `:RemoveReplicationFocus(part)` | Runtime |
| `Player:RequestStreamAroundAsync(position, timeOut?)` | Runtime, yields; temporary; no guarantee it succeeds |
| `Player.FrustumStreaming` | Runtime |
| `Workspace.PersistentLoaded(player)` event | Runtime |

## 3. Compatibility audit before enabling

Do this first, as a read-only report to the developer. Run `scripts/script_audit.py` (rule `streaming-unsafe-reference`) and PerfKit `streaming` and `audit`.

| Check | What to look for | Fix direction |
|---|---|---|
| Direct workspace paths in client code | `workspace.Map.Door`, `workspace:FindFirstChild("X")` assumed to exist | Use `WaitForChild` with a timeout, or tag objects with CollectionService and listen for added/removed; handle nil |
| `WaitForChild` without timeout on streamed content | Infinite yield warnings, hung loaders | Add a timeout and a fallback |
| Atomic or persistent model needs | Gameplay-critical models (spawn area, shops, vehicles' key parts) that must be all present | Set `ModelStreamingMode` Persistent or Atomic (section 5) |
| `PrimaryPart` assumptions | A model streamed in non-atomically may not have its PrimaryPart or children yet | Make the model Atomic, or guard accesses |
| Client raycasts and `GetPartBoundsInRadius` for gameplay | Results change with what is loaded | Do gameplay queries on the server (the server has everything) |
| Server-to-client remotes that pass instances | The instance may not exist on that client | Pass ids or positions; resolve on the client when loaded |
| Cutscenes, minimaps, far-away camera work | Content not loaded far from the player | Use `RequestStreamAroundAsync` or a persistent low-detail proxy |
| Scripts that count or iterate map-wide | Incomplete on client | Run on server or tag-based registry |

The audit output is a list of risks with file and line. The developer must approve each change that alters gameplay code.

## 4. Failure cases to test

Test each in a published test place, on desktop and on a phone:

| Case | Symptom | Mitigation |
|---|---|---|
| Spawning before geometry is present | Player falls through the world or sees empty space | `StreamingIntegrityMode` PauseOutsideLoadedArea (recommended), `PersistentLoaded`, spawn in a persistent safe area |
| Fast vehicles or flying into unloaded regions | Pop-in, falling, collisions missing | Larger `StreamingTargetRadius` where affordable, `PredictiveStreamingMode`, `AddReplicationFocus`, integrity mode that pauses |
| Teleport into an unloaded area | Player arrives with nothing loaded | Call `Player:RequestStreamAroundAsync(position, timeOut)` before moving the character, then verify content arrived |
| Missing gameplay-critical objects (doors, quest items, spawners) | Client scripts error on nil | Mark the models Persistent or Atomic; guard nil |
| Broken client references | Stored references to parts that streamed out | Re-resolve on use; connect to `ChildAdded`/CollectionService signals; do not cache across long periods |
| Models appearing in pieces | Partial buildings | Atomic mode for models that must appear whole |
| Server-only objects | Not an issue (server is not streamed) | None |

Record for each case: pass/fail, device, and what was observed.

## 5. Gameplay-critical objects: Persistent and Atomic

| Mode | Meaning | Use for | Cost |
|---|---|---|---|
| Default | Follows `ModelStreamingBehavior` | normal map | none |
| Atomic | Model loads and unloads as a whole | buildings, vehicles, puzzles | all-or-nothing memory spike |
| Persistent | Loaded for all players while they are in the game | spawn, hub, shared objects | memory stays loaded; `Workspace.PersistentLoaded` fires after |
| PersistentPerPlayer | Persistent only for players added with `AddPersistentPlayer` | per-player objects | per-player cost |
| Nonatomic | Children stream individually | huge terrain-like models | partial presence |

Persistent-model budget: every persistent model costs memory on every client, which defeats streaming if overused. Keep the persistent set small, count persistent parts (PerfKit `streaming`, `instances`) and report it. Measure client memory (`Stats:GetTotalMemoryUsageMb`) with and without. Risk: too many persistent models = no memory saving; too few = missing objects.

## 6. Replication focus

By default a player streams around their character. `Player:AddReplicationFocus(part)` adds more streaming centers (a camera drone, a spectated player, a minimap anchor). Each extra focus costs roughly one extra player's worth of streaming work, so use few. Remove foci when done (`RemoveReplicationFocus`). Measure server `Heartbeat` and `Stats.DataSendKbps` before and after.

## 7. Map segmentation

- Build the map in logical chunks (rooms, districts, buildings) as separate models so Atomic mode and streaming granularity make sense.
- Keep sets of small parts inside models rather than loose in Workspace, so streaming and atomic modes can act on them.
- Keep shared always-needed content in a small persistent hub; segment the rest.
- Choose `StreamingTargetRadius` by what the baseline device can hold, not by the largest map view; test memory on a 2-4 GB phone (mobile-optimization.md).
- Streaming is also a render-distance tool (rendering-optimization.md section 11): lower target radius means fewer draw calls but more pop-in.

## 8. Measuring the effect

Measure the same route before and after in a test place (never production): `Stats:GetTotalMemoryUsageMb()`, `InstanceCount`, `SceneDrawcallCount`, `SceneTriangleCount`, client frame time, join time, and MicroProfiler tags `Replicator SendCluster`, `Dispatch StreamJob`, `ModelCompleteness Mega Job`. Use PerfKit `streaming`, `memory.cycles` and `benchmark` plus `scripts/compare_benchmarks.py`. Include a phone run.

## 9. Decision rules

| Situation | Action |
|---|---|
| Large map, memory-bound or slow join, developer approves audit | Plan enabling with Persistent/Atomic set, test cases of section 4 |
| Small map that fits in memory on the baseline device | Do not enable; benefit is small and risk is real |
| Audit finds many direct-path references | Report; do not enable until developer fixes or approves |
| Streaming already on and objects missing | Check `ModelStreamingMode`, `StreamingIntegrityMode`, `RequestStreamAroundAsync` before raising radius |
| Asked to "turn on streaming" without audit | Refuse to change it; run the audit and ask for approval |

## 10. Sources

- https://create.roblox.com/docs/workspace/streaming
- https://create.roblox.com/docs/workspace/streaming/techniques
- https://create.roblox.com/docs/workspace/streaming/slim
- https://create.roblox.com/docs/workspace/streaming/frustum
- https://create.roblox.com/docs/reference/engine/classes/Workspace
- https://create.roblox.com/docs/reference/engine/classes/Player
- https://create.roblox.com/docs/reference/engine/classes/Model
- https://create.roblox.com/docs/performance-optimization/microprofiler/tag-table
- Research file: research_roblox.md (verified 2026-11-30)
