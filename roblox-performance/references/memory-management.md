# Memory Management

Purpose: find, confirm and fix memory growth on Roblox servers and clients without mistaking caches, warm-up or GC timing for leaks. A leak is memory that keeps growing across repeated identical cycles after warm-up. Most Roblox leaks are references the script still holds (connections, tables, closures) to things the game thinks are gone. Use this file to pick the right tool, run the cycle test, and write a fix that you can verify.

## Contents
1. Leak types
2. Destroy() semantics
3. Leak vs cache vs GC noise
4. Memory tools and what they can read
5. Procedure: the cycle test
6. Fix patterns
7. Server memory limits
8. Low-end mobile memory
9. Sources

## 1. Leak types

| Type | Cause | script_audit.py rule | Typical fix |
|---|---|---|---|
| Undisconnected connections | `:Connect` to a long-lived signal (`RunService`, `Players`, `workspace`) from per-round / per-character code, never disconnected | connection-leak-risk, connect-in-hot-path | Store the connection; `:Disconnect()` on cleanup. Use a cleanup list per lifecycle. |
| References to destroyed instances | A table, upvalue or closure still points at an instance after `Destroy()`; the instance and its subtree stay in memory | (none) | Remove from tables on removal; clear upvalues; use weak tables for caches |
| Unbounded tables keyed by player | `data[player] = ...` never cleared on `PlayerRemoving` | unbounded-table-growth | Clear the key in `Players.PlayerRemoving`; do not key by `UserId` forever without cleanup |
| Per-respawn accumulation | Handlers connected to each new character/humanoid, tables of character parts, UI created per spawn | connection-leak-risk | Clean up on `CharacterRemoving` / `Humanoid.Died`; parent per-character state under the character so it goes with it |
| Per-round accumulation | Round state, spawned maps, clones left in `workspace` or `ReplicatedStorage` | clone-without-cleanup | One `cleanupRound()` that destroys, disconnects and clears; assert counts return to baseline |
| Unparented instances | `Instance.new` or `:Clone()` result with `Parent = nil` that is still referenced; never destroyed | clone-without-cleanup | `Destroy()` when done; see Destroy semantics |
| Animation / audio reference counting | Loaded `AnimationTrack`s, Sounds and their assets kept alive by references; new tracks loaded each time instead of reused | (none) | Load an animation once per `Animator`, reuse the track; destroy one-shot Sounds when finished |
| Cosmetic debris | Effects parented to `workspace` with no lifetime | (none) | Lifetime or pool; see `physics-optimization.md` |

Anything that creates objects with no matching removal path is a leak risk. Audit by pairing every create with its destroy.

## 2. Destroy() semantics

`Instance:Destroy()` (long-stable behavior):
- Sets `Parent` to nil and locks it; the instance can no longer be re-parented.
- Destroys all descendants.
- Disconnects all connections made to that instance's own events (for example `part.Touched:Connect`). Connections made from elsewhere to a long-lived signal are not affected: `Players.PlayerAdded:Connect(function() ... part ... end)` keeps the closure, and `part`, alive.
- Does not clear your variables or table entries. A Lua reference to the destroyed instance keeps its Lua-side object in memory until you drop it.

`:Remove()` is not the same; use `Destroy()`. Setting `Parent = nil` alone does not free anything while a reference exists. Verified in Studio: `Stats.InstanceCount` does NOT count instances that are outside the DataModel, so an unparented-but-referenced leak is invisible to it. In Studio use `SceneAnalysisService:GetUnparentedInstancesAsync` (the `Unparented.*` metrics of `memory.cycles`); elsewhere use the LuauHeap view of the Developer Console.

Disconnect pattern:

```lua
local Cleanup = {}
Cleanup.__index = Cleanup
function Cleanup.new() return setmetatable({ items = {} }, Cleanup) end
function Cleanup:add(item) table.insert(self.items, item) return item end
function Cleanup:clean()
    for _, item in self.items do
        if typeof(item) == "RBXScriptConnection" then item:Disconnect()
        elseif typeof(item) == "Instance" then item:Destroy()
        elseif type(item) == "function" then item() end
    end
    table.clear(self.items)
end

-- usage
local bin = Cleanup.new()
bin:add(RunService.Heartbeat:Connect(step))
bin:add(workspace.Map:Clone())
-- later
bin:clean()
```

`scripts/connection_tracker.luau` is an opt-in version of this that also reports live connection counts. It only sees what is routed through it; a count of zero from it does not prove the game has no leaks.

Weak tables for caches keyed by instance: `setmetatable({}, { __mode = "k" })` lets entries go when nothing else references the key.

## 3. Leak vs cache vs GC noise

| Observation | Likely cause | Test |
|---|---|---|
| Memory rises then flattens after several cycles | Cache or warm-up (assets, streaming, compiled scripts) | Run more cycles; if it plateaus, not a leak |
| Memory sawtooths (rises, drops) | GC cycles | Sample over a window longer than a few cycles; use the minimum or trend, not single readings |
| Memory rises a fixed amount per cycle and never falls | Leak | Cycle test (section 5) |
| Memory only rises with player count and does not drop when players leave | Normal for servers: usage "grows with players but does not shrink" ([identify](https://create.roblox.com/docs/performance-optimization/identify)) | Compare at the same player count |
| Instance count rises each cycle | Parented instances accumulating (debris, projectiles, UI clones) | `Stats.InstanceCount` and `Workspace.*` / `PlayerGui.*` class counts per cycle |
| `Unparented.*` rises each cycle (Studio) | Instances removed from the DataModel but still referenced by a script | `memory.cycles` in Studio; the metric names the holding script |
| Instance count flat, `LuaHeap` rises | Script data leak (tables, closures, connections) | `GetMemoryUsageMbForTag(LuaHeap)` per cycle; heap snapshot diff |

Luau has no forced GC: `collectgarbage("collect")` is unavailable. `collectgarbage("count")` works but is deprecated; use `gcinfo()` (KB). So you cannot force a clean baseline. Use many cycles and trend lines instead of one reading.

Classify results: monotonic growth after warm-up over at least 5 repeated identical cycles is `measured` evidence of a leak. Growth across fewer cycles is an `assumption`.

## 4. Memory tools and what they can read

| Tool | Where it works | Notes |
|---|---|---|
| `Stats:GetTotalMemoryUsageMb()` | Game scripts | OS-reported total; differs from sum of tags; matches Task Manager. |
| `Stats:GetMemoryUsageMbForTag(Enum.DeveloperMemoryTag.X)` | Game scripts | Returns 0 and warns if `Stats.MemoryTrackingEnabled` is false. Gate on it. It changes only on client restart. |
| `Stats.InstanceCount` | Game scripts | Instances in the DataModel. Verified in Studio: unparented instances are not counted. |
| `gcinfo()` | Game scripts | Luau heap in KB. |
| `debug.setmemorycategory(tag)` / `resetmemorycategory()` / `getmemorycategory()` | Game scripts | Custom tags appear in Developer Console PlaceScriptMemory and in Luau heap "Memory Categories". Tag your own subsystems. |
| Developer Console Memory tab (`F9`) | Studio test and live; client and server | CoreMemory, PlaceMemory, UntrackedMemory, PlaceScriptMemory, CoreScriptMemory. Server view needs owner or edit-permission group member. |
| Developer Console LuauHeap tab | Studio and live | "Create Snapshot"; Graph, Object Tags, Memory Categories, Object Classes, Unique References, Unparented Instances views; compare multiple snapshots. |
| `SceneAnalysisService:GetUnparentedInstancesAsync`, `GetScriptMemoryAsync`, `GetInstanceCompositionAsync`, `GetAnimationMemoryAsync`, `GetAudioMemoryAsync` | Studio, play mode only | Security None, yields. Whether they work in a live published server or client is unverified. Do not rely on them there. |
| MicroProfiler Counters mode, X-Ray memory colouring, memory flame graph and diff flame graph | Dump from client, Studio or server | See [microprofiler](https://create.roblox.com/docs/performance-optimization/microprofiler). |
| LibMP (`require("@rbx/LibMP")` in Studio via `execute_luau`; or the LibMP module) | Studio, clients, servers | `LibMP.GetMemUsed()`, counters such as `"**/Luau/heap"`. Enabling the profiler adds memory; sample a share of sessions in live games. |
| `HeapProfilerService` | Plugin only | `ServerRequestDataAsync`, `ClientRequestDataAsync` are PluginSecurity. Not for game scripts. |
| `Stats:GetMemoryUsageMbAllCategories()`, `GetMemoryCategoryNames()`, `GetHarmonyQualityLevel()` | Not callable | InternalTest capability. Mark as `unavailable`. |

Tags worth reading (Enum.DeveloperMemoryTag): `LuaHeap`, `Script`, `Instances`, `Signals`, `Animation`, `Sounds`, `StreamingSounds`, `GraphicsTexture`, `GraphicsMeshParts`, `PhysicsCollision`, `Navigation`, `Gui`, `HttpCache`. `Signals` growing points at connections.

PerfKit commands (run in Studio): `memory.snapshot` (one reading across tags and counts), `memory.watch` (sample over time), `memory.cycles` (run a repeatable create/destroy cycle and report per-cycle growth), `instances` (counts by class), `tracker.report` (connection tracker totals; only for routed connections).

## 5. Procedure: the cycle test

1. Pick one repeatable cycle: join/leave a player, respawn, start/end a round, open/close a UI, spawn/despawn an NPC wave.
2. Run 2 to 3 cycles as warm-up. Do not record.
3. Record, at the same point of each cycle (for example the quiet period after cleanup): `gcinfo()`, `LuaHeap` and `Instances` and `Signals` tags, `Stats.InstanceCount`, total MB. `memory.cycles` does this.
4. Run at least 5 more cycles (more for small leaks).
5. Fit a trend. Flat or plateau: no leak. Steady positive slope: leak. Report MB (or KB) per cycle with the sample count.
6. Find the category that grows, then the owner: `Signals` growth means connections; `InstanceCount` or class-count growth means parented instances accumulating; `Unparented.*` growth means instances retained after removal (use LuauHeap "Unparented Instances" or `SceneAnalysisService:GetUnparentedInstancesAsync` in Studio); `LuaHeap` growth means tables or closures (snapshot before and after, compare).
7. Apply the fix. Re-run the same test. Confirm the slope is near zero.

Report with provenance: "LuaHeap +180 KB per round over 8 rounds (measured, `memory.cycles`, Studio server)".

## 6. Fix patterns

| Leak | Fix | Confirm |
|---|---|---|
| Per-player table | `Players.PlayerRemoving:Connect(function(p) state[p] = nil end)` | `state` size returns to 0 when all players leave |
| Per-character connections | Add to a `Cleanup` bin, `clean()` on `CharacterRemoving` or `Humanoid.Died` | `Signals` tag flat across respawns |
| Round clones | Destroy in `cleanupRound()`; or pool (`assets/runtime/object_pool.luau`) | `Stats.InstanceCount` returns to round-start baseline |
| Retained destroyed instance | Remove from tables and nil upvalues at the same place you destroy | Heap snapshot no longer lists it |
| Repeated asset loads | Load once, reuse; destroy one-shot sounds on `Ended` | `Animation` and `Sounds` tags flat |
| Cache that grows with unique keys | Cap size (evict oldest) or use weak keys | Size bounded in the cycle test |

Do not "fix" a cache by deleting it if it removes a needed behavior; bound it instead.

## 7. Server memory limits

Source: [identify](https://create.roblox.com/docs/performance-optimization/identify#server-memory), [monitor](https://create.roblox.com/docs/performance-optimization/monitor).

- Server memory limit is `6.25 GiB + 100 MiB x peak connected players` (config, from docs). Keep usage below 50% of that. Memory grows with players and does not shrink.
- `game.ServerLowMemoryWarning` (DataModel event) is an early warning on the server. Connect a handler that logs the current tag breakdown, so you learn what filled memory. Do not use it to silently drop gameplay data.
- Use the Performance Dashboard for live-game server memory trends, not only the Developer Console.
- Estimate headroom at target scale: `limit = 6.25 GiB + 100 MiB x target_players`; compare with measured MB at that player count. Label the player-count extrapolation `estimate`.

## 8. Low-end mobile memory

Source: [test on hardware](https://create.roblox.com/docs/performance-optimization/test-on-hardware), [improve](https://create.roblox.com/docs/performance-optimization/improve).

- About 65% of a typical game's players are on Android, and of those about 60% have 2-4 GB RAM. A game that is fine on a 16 GB desktop can crash a 3 GB phone. Client crash rates above 2-3% warrant investigation.
- Texture memory dominates many scenes: 1024x1024 uses 4x the memory of 512x512. Textures are usually at most 512x512; minor images under 256x256.
- Check `GraphicsTexture`, `GraphicsMeshParts` and `Sounds` tags on a mobile client; for mobile, open the MicroProfiler from Settings and read it from a dev machine on the same network.
- Streaming: `StreamOutBehavior` (LowMemory) and radii are edit-time Workspace settings. Report them as `config`; do not try to set them at runtime.
- Test on a real low-end device for 10 to 15 minutes of active play (thermal and memory growth show up late). If no device was tested, every mobile conclusion is an `assumption`.

## Sources

- https://create.roblox.com/docs/reference/engine/classes/Stats
- https://create.roblox.com/docs/reference/engine/enums/DeveloperMemoryTag
- https://create.roblox.com/docs/reference/engine/globals/LuaGlobals
- https://create.roblox.com/docs/reference/engine/libraries/debug
- https://create.roblox.com/docs/studio/developer-console
- https://create.roblox.com/docs/studio/optimization/memory-usage
- https://create.roblox.com/docs/performance-optimization/identify
- https://create.roblox.com/docs/performance-optimization/monitor
- https://create.roblox.com/docs/performance-optimization/improve
- https://create.roblox.com/docs/performance-optimization/test-on-hardware
- https://create.roblox.com/docs/performance-optimization/scene-analysis
- https://create.roblox.com/docs/reference/engine/classes/SceneAnalysisService
- https://create.roblox.com/docs/reference/engine/classes/HeapProfilerService
- https://create.roblox.com/docs/performance-optimization/microprofiler
- https://github.com/Roblox/libmp
