# Physics Optimization

Purpose: reduce physics and spatial-query cost without changing how the game plays. Physics cost is driven by how many parts are simulated and awake, how many contacts they generate, how complex their collision shapes are, and how often scripts query the world. Most wins come from simulating fewer things (anchoring, sleeping, filtering) rather than tuning the solver. Measure first: physics shows up as `Simulation/physicsSteppedTotal` and `worldStep` in the MicroProfiler and as `Stats.PhysicsStepTime` in scripts.

## Contents
1. Measure physics load
2. Anchoring, assemblies, sleeping
3. Collision fidelity and shape cost
4. CanCollide, CanTouch, CanQuery
5. Collision groups
6. Constraints
7. Adaptive timestepping
8. Network ownership
9. Spatial queries
10. Ragdolls, destruction, debris
11. Sources

## 1. Measure physics load

| Signal | Where | Label |
|---|---|---|
| `Stats.PhysicsStepTime` (seconds; `PhysicsStepTimeMs` is deprecated) | Script | measured |
| `Stats.ContactsCount`, `PrimitivesCount`, `MovingPrimitivesCount` | Script | measured |
| `Workspace:GetNumAwakeParts()`, `GetPhysicsThrottling()` (0-100 %), `GetRealPhysicsFPS()` | Script (Security None) | measured |
| `Stats.PhysicsReceiveKbps`, `PhysicsSendKbps` | Script | measured |
| MicroProfiler tags: `Simulation/physicsSteppedTotal/physicsStepped`, `SpatialFilter/filterStep`, `worldStep/stepContacts`, `stepWorld` or `stepWorldThrottled`, `interpolateNetworkedAssemblies`, `Simulation/assemble`, `Simulation/handleFallenParts`, `Distributed Physics Ownership`, `notifyMovingAssemblies`, `SolveBatch` | MicroProfiler | measured |
| Developer Console Memory: `PhysicsCollision`, `PhysicsParts` (docs enum name `BaseParts`) | Console | measured |

PerfKit command: `physics` (run in Studio) reads these for one scenario. Use `stress` to generate a repeatable load. If `GetPhysicsThrottling()` is below 100, the engine is already shedding physics work to keep up; that is direct evidence of overload.

Source: [Stats](https://create.roblox.com/docs/reference/engine/classes/Stats), [Workspace](https://create.roblox.com/docs/reference/engine/classes/Workspace), [tag table](https://create.roblox.com/docs/performance-optimization/microprofiler/tag-table).

## 2. Anchoring, assemblies, sleeping

| Practice | Why | Confirm |
|---|---|---|
| Anchor everything that never moves (map, props, decorations) | Anchored parts are not simulated, and the server always owns them | `PrimitivesCount` and `MovingPrimitivesCount` drop |
| Weld or constrain parts that move together into one assembly | Fewer independent bodies and contacts | `ContactsCount` drops |
| Anchor decorative parts of moving models if they can be animated by CFrame instead | Moves cost less than simulating | `stepWorld` time drops |
| Let parts sleep: remove constant tiny forces, avoid scripts that nudge resting parts every frame | A part with a constant force never sleeps | `GetNumAwakeParts()` drops at rest |
| Set `Massless = true` on non-structural accessory parts welded to a body | Less mass to solve, avoids odd dynamics | `PhysicsStepTime`; verify the model still behaves |
| Avoid large numbers of unanchored loose parts (debris piles, ammo casings) | Each awake part costs contact work | `GetNumAwakeParts()`, `ContactsCount` |

Do not anchor a part that gameplay needs to move by physics (vehicles, pushable objects, ragdolls). If you anchor something and later unanchor it, re-check network ownership.

## 3. Collision fidelity and shape cost

`TriangleMeshPart.CollisionFidelity` options: Default, Hull, Box, PreciseConvexDecomposition, Tunable. Per docs it cannot be read or manipulated by scripts at runtime; change it in Studio on the asset ([CollisionFidelity](https://create.roblox.com/docs/reference/engine/enums/CollisionFidelity), [TriangleMeshPart](https://create.roblox.com/docs/reference/engine/classes/TriangleMeshPart)).

| Fidelity | Cost and use |
|---|---|
| Box | Cheapest; use for props, small objects, and anything the player does not need to hug precisely |
| Hull | Convex hull; cheap, good default for most moving mesh parts |
| Default | Engine-chosen; check what it picks for complex meshes |
| PreciseConvexDecomposition | Most accurate and most expensive in memory and build time; use for static architecture where precise collision matters |
| Tunable | Newer option; check its reference before use |

Collision shape memory shows under `PhysicsCollision`. Report which MeshParts use PreciseConvexDecomposition from a place-file audit (`audit`, `instances`) as `config`; a runtime script cannot read it, so a script-based audit must say `unavailable` for this property.

`MeshPart.RenderFidelity` is a rendering setting, unrelated to collision. `CastShadow` is also not physics.

## 4. CanCollide, CanTouch, CanQuery

All are `BasePart` properties, readable and writable from scripts.

| Property | What turning it off does | When to use |
|---|---|---|
| `CanCollide = false` | Part does not collide physically | Pure visuals, triggers, effects |
| `CanTouch = false` | `Touched`/`TouchEnded` events are not fired for the part | Parts that never need touch events. Touch events on many moving parts are a known cost; this removes it. |
| `CanQuery = false` | Raycasts, shapecasts and overlap queries ignore the part (per docs, `CanCollide` must be false for `CanQuery` to matter) | Decorative non-colliding parts that should never be hit by queries |
| `Anchored = true` | Not simulated | Static parts |

`Workspace.TouchesUseCollisionGroups` makes touch events respect collision groups.

Typical fix: a map with thousands of decorative parts left at defaults. Set `CanTouch = false` and `CanQuery = false` on the ones where it is safe. Confirm with `filterStep` and `stepContacts` tags and with query timing (`benchmark`). Verify gameplay: some systems use `Touched` or raycast against decor on purpose.

## 5. Collision groups

Source: [collisions](https://create.roblox.com/docs/workspace/collisions), [PhysicsService](https://create.roblox.com/docs/reference/engine/classes/PhysicsService).

- Maximum 32 groups (`GetMaxCollisionGroups()`).
- Register and configure on the server, in a Script: `PhysicsService:RegisterCollisionGroup(name)`, `CollisionGroupSetCollidable(a, b, false)`. The same methods also exist on `WorldRoot`. Assign with `part.CollisionGroup = "Name"`.
- Deprecated: `CreateCollisionGroup`, `SetPartCollisionGroup`, `GetCollisionGroupId`, `GetCollisionGroups`, `RemoveCollisionGroup`, `CollisionGroupContainsPart`, `BasePart.CollisionGroupId`. Replace them if found.
- Use groups so that things that should never interact skip contact generation: players vs players, debris vs debris, NPCs vs NPCs.

```lua
local PhysicsService = game:GetService("PhysicsService")
PhysicsService:RegisterCollisionGroup("Debris")
PhysicsService:CollisionGroupSetCollidable("Debris", "Debris", false)
PhysicsService:CollisionGroupSetCollidable("Debris", "Players", false)

local function tagDebris(part) part.CollisionGroup = "Debris" end
```

Gameplay check: disabling collision between groups changes what players can do (standing on debris, blocking each other). Confirm intent with the game design. Use `CollisionGroup` in `RaycastParams` and `OverlapParams` to make queries respect groups. Measure `ContactsCount` and `stepContacts`.

## 6. Constraints

- Each constraint (HingeConstraint, SpringConstraint, RopeConstraint, etc.) is solved every step while its parts are awake. Large ragdoll or rope systems cost real time.
- Remove or disable constraints on things nobody can see or touch (`Enabled = false`, or destroy). Destroy constraints and welds on debris when it comes to rest.
- Prefer one assembly welded together over many loosely constrained parts when no joint movement is needed.
- Avoid constraints between two parts that are both owned by different players or by the server and a client; ownership splits across a joint can produce visible jitter. Check this in the network ownership view.
- Confirm with `stepWorld` time, `SolveBatch`, and `ContactsCount` before and after.

## 7. Adaptive timestepping

Source: [adaptive timestepping](https://create.roblox.com/docs/physics/adaptive-timestepping).

- `Workspace.PhysicsSteppingMethod`: Default (= Adaptive), Fixed (240 Hz), Adaptive (islands at 240, 120 or 60 Hz). The docs say it cannot be set through developer-facing Luau; it is a Studio property. Docs state adaptive can improve physics performance by up to 2.5 times (their figure, for their scenarios; not a promise for your game).
- If a place sets Fixed, check why. Reverting to Adaptive is a Studio edit and changes simulation fidelity for fast or thin objects. Ask the owner; test thin-wall tunnelling and vehicle feel before and after.
- MicroProfiler shows `worldStep - Adaptive`; hover `LDLPGSSolver::solve` for island counts.
- Report the stepping method as `config`. Report speed-up only from a measured before/after of `PhysicsStepTime`.

## 8. Network ownership

Network ownership decides which machine simulates an assembly (see `network-optimization.md` section 6). The server always owns anchored parts.

- `SetNetworkOwner(nil)` keeps simulation on the server: more server cost, full authority, no client-side physics exploit.
- `SetNetworkOwner(player)` shifts simulation cost to that client, but the client then controls that part's physics state and can cheat with it.
- Changing ownership is a gameplay and security decision. Do not change it as a "performance fix" for anything that affects outcomes. Cosmetic-only physics objects are the only low-risk candidates, and they are better moved to client-only parts entirely.
- Ownership changes produce a brief hitch as the assembly hands over; test for visible pops.
- Verify with Studio's Network owners visualization, `Distributed Physics Ownership` and `interpolateNetworkedAssemblies` tags, and `PhysicsSendKbps`.

## 9. Spatial queries

All on `WorldRoot` (`workspace`), Security None.

| Query | Notes |
|---|---|
| `Raycast`, `Blockcast`, `Spherecast` | Thread-safe (Safe) in Parallel Luau. Cheap when filtered. |
| `Shapecast` | Unsafe in Parallel Luau. |
| `GetPartBoundsInBox`, `GetPartBoundsInRadius`, `GetPartsInPart` | Safe in Parallel Luau. Cost grows with the number of parts overlapped. |
| `FindPartOnRay*`, `FindPartsInRegion3*`, `IsRegion3Empty*` | Deprecated. Replace. |

Cost controls:
- `RaycastParams`: set `FilterType` and `FilterDescendantsInstances` (or `IncludeInstances` / `ExcludeInstances` where available), `CollisionGroup`, `RespectCanCollide`. `AddToFilter` is available.
- `OverlapParams`: `MaxParts` caps the work; `CollisionGroup`, `RespectCanCollide` and filter lists narrow it. `BruteForceAllSlow` should not be used in live experiences.
- Reuse the params object across calls; build it once.
- Prefer the smallest query shape: a short ray over a large box; a small radius over a map-wide one.
- Do not query every frame for every entity. Cache results, stagger (`assets/runtime/update_scheduler.luau`), or use a spatial hash (`assets/runtime/spatial_hash.luau`) for "nearby entity" questions; replace `GetPartBoundsInRadius`-in-a-loop where only your own entities matter.
- Parallel Luau fits raycast-heavy NPC sensing (Actor + `task.desynchronize`; see `luau-optimization.md`).
- Pathfinding: `ComputeAsync` is expensive (`rasterizeTile`, `computePath`, `preprocess/getPrimitivesOverlapping`). Limits: 3,000 studs start-to-finish, 20,000 nodes. Reduce call count and extent, reuse paths for similar start/end, avoid calling it in loops (`pathfinding-in-loop`). For NPC cost see PerfKit `npc`.

Confirm: time the call with `os.clock()` or `debug.profilebegin` around the batch; `scopes`; `benchmark` with fixed seeds. Label `estimate` if you extrapolate per-call time to a count of calls.

## 10. Ragdolls, destruction, debris

| Pattern | Problem | Fix |
|---|---|---|
| Server spawns debris parts for every hit | Each part is simulated on the server and replicated to every client | Server sends one event; clients spawn debris locally (`server-side-cosmetics` rule). Debris is cosmetic and does not need to match across clients. |
| Debris never removed | Parts accumulate; physics, memory and instance count grow | Short lifetime: `Debris:AddItem(part, seconds)` or an owned timer; destroy constraints with it |
| Debris collides with everything | Needless contacts | Debris collision group that collides with the map only, or `CanCollide = false` after landing |
| Anchor after rest | Settled debris still costs awake-part work | After a short time anchor it, set `CanTouch = false` and `CanQuery = false`, then let it expire |
| Cloning new parts per effect | Allocation spikes and GC | Pool (`assets/runtime/object_pool.luau`); cap the active count and recycle the oldest |
| Ragdoll on every NPC death | Constraint and part cost per death | Cap simultaneous ragdolls; convert to anchored poses after a short settle; client-only ragdoll for cosmetic deaths if the server does not need the body |
| Mass destruction simulated on the server | Hundreds of unanchored parts at once | Keep the authoritative result (what is destroyed) on the server; run the visual breakup on clients |

Server authority note: what gets destroyed, damaged or killed stays on the server. Only the visual aftermath moves to clients.

Confirm: `GetNumAwakeParts()` peak during the effect, `Stats.InstanceCount` return to baseline, `PhysicsStepTime` P95/P99 during the effect (`stress`, `benchmark`).

## Sources

- https://create.roblox.com/docs/reference/engine/classes/Stats
- https://create.roblox.com/docs/reference/engine/classes/Workspace
- https://create.roblox.com/docs/reference/engine/classes/WorldRoot
- https://create.roblox.com/docs/reference/engine/classes/BasePart
- https://create.roblox.com/docs/reference/engine/classes/PhysicsService
- https://create.roblox.com/docs/reference/engine/classes/TriangleMeshPart
- https://create.roblox.com/docs/reference/engine/enums/CollisionFidelity
- https://create.roblox.com/docs/reference/engine/enums/PhysicsSteppingMethod
- https://create.roblox.com/docs/reference/engine/datatypes/OverlapParams
- https://create.roblox.com/docs/reference/engine/datatypes/RaycastParams
- https://create.roblox.com/docs/workspace/collisions
- https://create.roblox.com/docs/physics/adaptive-timestepping
- https://create.roblox.com/docs/physics/network-ownership
- https://create.roblox.com/docs/characters/pathfinding
- https://create.roblox.com/docs/performance-optimization/microprofiler/tag-table
