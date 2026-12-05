# Luau Optimization

Purpose: Luau-specific performance facts and the script patterns that actually cost frame time on Roblox. Use it to judge findings from `scripts/script_audit.py`, to write fixes, and to avoid "optimizing" code that is already fine. Every fix here is only worth applying where a profile (`profile`, `scopes`, Script Profiler) shows the code is hot; otherwise it is a style change.

## Contents
1. Engine facts
2. Event-driven vs polling
3. Caching references and avoiding scans
4. Allocation in hot paths
5. Scheduler: task library vs legacy
6. Parallel Luau and Actors
7. Object pooling, spatial partitioning, staggered updates
8. Patterns NOT to optimize
9. script_audit.py rule map
10. Sources

## 1. Engine facts

From [luau.org/performance](https://luau.org/performance/) and the [native code generation](https://create.roblox.com/docs/luau/native-code-gen) page.

| Fact | Consequence |
|---|---|
| Table field access is inline-cached when the key is a compile-time constant (`t.field`), the access path has no metatable, and objects share a shape. | Prefer `t.field` over `t[name]`. Keep objects of one class built with the same fields in the same order. |
| Global chains like `math.max` are resolved at load time ("imports"). | No need to localize `math`, `string`, etc. |
| `getfenv`, `setfenv`, `loadstring` mark the environment impure and deoptimize. `getfenv` does so even when only reading. Inlining is disabled for modules that use `getfenv`/`setfenv`. | Remove them from hot modules. `script_audit.py` flags this as `deoptimizing-call`. |
| `obj:Method()` calls are fast. `__index` should point straight at a table. Avoid `__index` functions and deep inheritance chains. | Flatten class hierarchies in hot code. Caching methods in locals is not productive. |
| Fastcall builtins: `assert`, `type`, `typeof`, `rawget`, `rawset`, `rawequal`, `getmetatable`, `setmetatable`, `tonumber`, `tostring`, all of `math` except `noise`/`random`/`randomseed`, `bit32`, some `string` and `table` functions. Must be a direct call (or a localized one), not method form. | `string.byte(s)` is faster than `s:byte()`; the gain is small. |
| Generalized iteration `for k, v in t` is recommended. `pairs` and `ipairs` perform comparably. `for i = 1, #t` is slightly slower. | Do not rewrite loops for speed alone. |
| `table.create(n, value?)` preallocates. `table.insert` is the fastest append when size is unknown. Writes to known indexes of a preallocated table are fastest. Table literals with all fields at once beat incremental field adds. | Preallocate when you know the size and the table is built often. |
| GC is incremental. Temporary tables and userdata in tight loops create GC work. | See section 4. |
| Native 3-wide float `vector` type and `vector` library (`create`, `magnitude`, `normalize`, `cross`, `dot`, `lerp`, `clamp`, `min`, `max`, ...). | Vector math in hot loops can avoid allocating `Vector3` objects; check the [vector library](https://create.roblox.com/docs/reference/engine/libraries/vector) before converting. |
| `buffer` library: fixed-size byte storage, `read/write` i8..f64, bit ops, `copy`, `fill`; 1 GiB limit. | Use for dense numeric data and network payloads. Not a general replacement for tables. |
| `--!optimize 0\|1\|2`. Studio testing defaults to 1; live games default to 2 (inlining, loop unrolling, constant folding of builtins). | Benchmarks in Studio differ from live. Set `--!optimize 2` in a benchmark script to match live, and label the result with the level. |

### Native code generation

- `--!native` (whole script) or `@native` (single function). Supported only for server-side scripts and client-side scripts on Android. Not a fix for client PC or iOS.
- Costs: compile time at server start, extra memory, a total native code size limit (compilation stops when reached). Limits: 64K instructions per block, 32K blocks per function, 1M instructions per module.
- Deopts: `getfenv`/`setfenv`, builtins called with non-numeric arguments, mistyped arguments to annotated functions. Breakpoints disable native for that function. Annotate `Vector3` parameters.
- Best for numeric loops (pathing math, procedural generation, simulation). Little gain for code dominated by Roblox API calls, since those are engine calls, not Luau.
- Verify: Script Profiler shows `<native>` for native functions; `debug.dumpcodesize()` works only in the Studio Command Bar (Server view). Measure before and after with `benchmark`; if no gain, remove the annotation.

## 2. Event-driven vs polling

Polling loops cost every cycle whether anything changed. Prefer signals.

| Pattern | Replace with | Confirm |
|---|---|---|
| `while true do if part.Value ~= last then ... end task.wait() end` | `part:GetPropertyChangedSignal("Value")` or `.Changed` | Script's share of `Heartbeat` in `scopes` drops |
| Loop checking a player's health | `Humanoid.HealthChanged` | Same |
| Loop waiting for a child to exist | `instance.ChildAdded` or `WaitForChild` once | Same |
| Per-frame distance check to trigger an area | Touched/zone events, or a low-rate scan (section 7) | Same |

```lua
-- before: polls every frame
RunService.Heartbeat:Connect(function()
    if door.Open.Value then openDoor() end
end)

-- after: reacts to the change
door.Open.Changed:Connect(function(isOpen)
    if isOpen then openDoor() end
end)
```

Some polling is correct: continuous systems (movement, camera, interpolation) need a per-frame step. Keep those, but keep them cheap. Use `PreRender` for camera and visuals, `PreSimulation`/`Heartbeat` for logic. `RenderStepped` and `Stepped` still work but are superseded for new work ([RunService](https://create.roblox.com/docs/reference/engine/classes/RunService)).

## 3. Caching references and avoiding scans

Costly: repeated tree searches in a per-frame or per-event path. `script_audit.py` rules `repeated-descendant-scan`, `per-frame-expensive-call`, `nested-loop-scan`.

```lua
-- before: scans the tree every frame
RunService.Heartbeat:Connect(function()
    for _, d in workspace:GetDescendants() do
        if d:HasTag("Coin") then spin(d) end
    end
end)

-- after: maintain the set from tag signals (CollectionService)
local CollectionService = game:GetService("CollectionService")
local coins = {}
for _, c in CollectionService:GetTagged("Coin") do coins[c] = true end
CollectionService:GetInstanceAddedSignal("Coin"):Connect(function(c) coins[c] = true end)
CollectionService:GetInstanceRemovedSignal("Coin"):Connect(function(c) coins[c] = nil end)
RunService.Heartbeat:Connect(function()
    for c in coins do spin(c) end
end)
```

Rules:
- Resolve `FindFirstChild`, `WaitForChild`, `GetService` once, outside the hot path, and store the result.
- With StreamingEnabled, cached references to streamed-in parts can become invalid when they stream out. Clear the cache from `AncestryChanged`/`Destroying`, or use `ModelStreamingMode` on critical models. `script_audit.py` rule `streaming-unsafe-reference` flags suspect cases.
- Do not cache across a respawn: character parts are new instances.
- Confirm with `scopes` (script time per function) or `debug.profilebegin("label")` / `debug.profileend()` around the hot block, viewed in the MicroProfiler.

## 4. Allocation in hot paths

| Smell | Fix |
|---|---|
| `{}` or `table.clone` per frame per entity | Reuse one scratch table; `table.clear(t)` between uses |
| String concatenation in a loop (`s = s .. x`) | Collect into a table, `table.concat` once |
| Closures created per frame (`task.spawn(function() ... end)`) | Hoist the function; pass arguments |
| `Instance.new("Part")` then set properties then `.Parent` last | Set `Parent` last (set it after properties). Avoid the `Instance.new(class, parent)` form (rule `instance-new-parent-arg`). |
| Many `Vector3.new`/`CFrame.new` per entity per frame | Reuse where the values do not change; profile first, these are cheap |

```lua
-- before
RunService.Heartbeat:Connect(function()
    local nearby = {}
    for _, p in players do
        if (p.Position - origin).Magnitude < 50 then nearby[#nearby + 1] = p end
    end
    use(nearby)
end)

-- after: scratch table reused
local nearby = table.create(32)
RunService.Heartbeat:Connect(function()
    table.clear(nearby)
    for _, p in players do
        if (p.Position - origin).Magnitude < 50 then nearby[#nearby + 1] = p end
    end
    use(nearby)
end)
```

Only reuse a scratch table if `use` does not keep a reference to it. Confirm with `gcinfo()` deltas over a fixed window (KB; allocation rate) and the MicroProfiler `GC` tag.

## 5. Scheduler: task library vs legacy

| Legacy | Use | Why |
|---|---|---|
| `wait(n)` | `task.wait(n)` | Legacy `wait` is throttled and resumes on a coarser schedule; `task.wait` resumes on Heartbeat. |
| `spawn(f)` | `task.spawn(f)` (immediate) or `task.defer(f)` (end of the resumption point) | Legacy `spawn` adds a delay. |
| `delay(t, f)` | `task.delay(t, f)` | Same. |
| `tick()` | `os.clock()` for timing, `Workspace:GetServerTimeNow()` for synchronized time | `tick` is not officially deprecated but has issues ([globals](https://create.roblox.com/docs/reference/engine/globals/RobloxGlobals)). |

`script_audit.py` rules: `legacy-scheduler`, `spawn-in-hot-path`, `busy-loop-no-yield`. A loop that never yields freezes the thread; every `while true do` needs a `task.wait()` or a signal wait. Wake-ups from `task.wait` and `WaitForChild` run under the `WaitingHybridScriptJob` budget (about 30 per second in the tag table), so thousands of independent waiting threads can queue. Prefer one scheduler loop that drives many objects (`assets/runtime/update_scheduler.luau`) over one waiting thread per object.

Confirm with `scopes`: legacy-wait wake latency and `WaitingHybridScriptJob` share.

## 6. Parallel Luau and Actors

Source: [multithreading](https://create.roblox.com/docs/scripting/multithreading).

- Scripts must be descendants of an `Actor`. Scripts under the same Actor run serially relative to each other, so use many Actors, divided by logical unit (per NPC group, per chunk).
- `task.desynchronize()` enters the parallel phase; `task.synchronize()` returns. `signal:ConnectParallel(fn)` runs the handler in parallel. `require()` cannot be called in a desynchronized phase.
- Instances cannot be modified in a parallel phase. Compute in parallel, then synchronize and apply.
- Thread safety is per member (reference pages show Safe / ReadSafe / Unsafe). Verified examples: `Raycast`, `Blockcast`, `Spherecast`, `GetPartBoundsInBox`, `GetPartBoundsInRadius`, `GetPartsInPart`, `GetNetworkOwner`, `Humanoid:GetState`, `Player:GetNetworkPing` are Safe. `Shapecast` is Unsafe. `Stats` properties are ReadSafe; `Stats` methods are Unsafe. Check the page for any other API.
- Data sharing: `Actor:SendMessage`, `Actor:BindToMessageParallel`, `SharedTable` (shared without copying, atomic updates).
- Good fits: NPC decision logic with many raycasts, raycast validation, procedural generation. Poor fits: code that mostly writes to instances, tiny workloads (the sync overhead exceeds the gain), long unyielding computation (still blocks that Actor).

```lua
-- Script parented to an Actor
local RunService = game:GetService("RunService")
RunService.Heartbeat:ConnectParallel(function()
    -- parallel phase: read-only queries and math
    local hit = workspace:Raycast(origin, dir, params)
    task.synchronize()
    -- serial phase: apply results to instances
    if hit then marker.Position = hit.Position end
end)
```

Measure: MicroProfiler Threads mode (web UI) shows work on worker threads; compare frame P95 with and without Actors. If no gain, remove the complexity.

## 7. Object pooling, spatial partitioning, staggered updates

| Technique | Use when | Runtime library | Confirm |
|---|---|---|---|
| Object pooling | Many short-lived clones (projectiles, hit effects, NPCs) | `assets/runtime/object_pool.luau` | `GC` tag and `Stats.InstanceCount` stable; clone cost gone from `scopes` |
| Spatial hashing | "Who is near X" queries over many entities; replaces all-pairs distance (`all-pairs-distance`) | `assets/runtime/spatial_hash.luau` | Cost scales ~linearly, not quadratically, as entity count rises |
| Staggered updates | Work that does not need every frame (AI sensing, label refresh, LOD) | `assets/runtime/update_scheduler.luau` | Per-frame ms flatter; P99 lower |
| Quality scaling | Effects budgeted per device | `assets/runtime/quality_manager.luau` | Frame P95 on the low-end device |

Staggering rule: update entity `i` on frames where `(frame + i) % N == 0`, so load spreads across frames instead of spiking. N is a gameplay decision (reaction latency); do not choose N so large that behavior visibly changes.

## 8. Patterns NOT to optimize

Do not report or "fix" these without a profile showing otherwise.

- Localizing builtins (`local max = math.max`). Imports resolve at load, and fastcall works on direct calls. Little effect in modern Luau.
- Caching methods in locals (`local find = workspace.FindFirstChild`). The docs say it is not productive.
- `pairs` vs `ipairs` vs generalized iteration. Comparable.
- `for i = 1, #t` vs `for _, v in t`. Slight difference only.
- `s:byte()` vs `string.byte(s)`. Real but negligible outside tight loops.
- Short, one-time loops at load time with a few hundred iterations.
- `Vector3.new` in code that runs a few times per second.
- Splitting a readable function into many tiny ones, or merging them, "for inlining". `--!optimize 2` already inlines in live games.

## 9. script_audit.py rule map

| Rule id | Typical fix |
|---|---|
| per-frame-expensive-call, repeated-descendant-scan, nested-loop-scan, all-pairs-distance | Sections 3 and 7 |
| polling-loop, busy-loop-no-yield | Section 2, and always yield |
| legacy-scheduler, spawn-in-hot-path | Section 5 |
| table-copy-in-hot-path, instance-new-parent-arg | Section 4 |
| deoptimizing-call | Section 1 |
| connect-in-hot-path, connection-leak-risk, unbounded-table-growth, clone-without-cleanup | `memory-management.md` |
| remote-in-hot-path, client-trusted-value, server-side-cosmetics | `network-optimization.md` |
| ui-write-per-frame, pathfinding-in-loop, streaming-unsafe-reference | Cache or throttle; reuse paths; see `physics-optimization.md` for queries |

All rules are `static` evidence. Promote to `measured` with `scopes` or `benchmark` before ranking a fix highly.

## Sources

- https://luau.org/performance/
- https://create.roblox.com/docs/luau/native-code-gen
- https://create.roblox.com/docs/scripting/multithreading
- https://create.roblox.com/docs/reference/engine/classes/RunService
- https://create.roblox.com/docs/reference/engine/classes/Actor
- https://create.roblox.com/docs/reference/engine/libraries/table
- https://create.roblox.com/docs/reference/engine/libraries/buffer
- https://create.roblox.com/docs/reference/engine/libraries/vector
- https://create.roblox.com/docs/reference/engine/libraries/debug
- https://create.roblox.com/docs/reference/engine/globals/RobloxGlobals
- https://create.roblox.com/docs/performance-optimization/microprofiler/task-scheduler
