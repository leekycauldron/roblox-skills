# Combat optimization

Purpose: performance rules for multiplayer combat (hero shooters, battlegrounds, competitive arenas). Read before changing hit detection, projectiles, abilities, status effects, knockback, ragdolls, respawn or combat VFX. The governing rule: make the simulation cheaper without changing its outcome, and make the presentation cheaper freely. Every change here must be re-tested against "Optimizations that break combat".

Contents: Separate simulation from presentation / Hitscan / Projectiles / Hitbox queries / Area of effect / Many abilities, effects and cooldowns / Damage / Movement, knockback, ragdolls, respawn / Destructibles / Combat VFX / What must stay server-authoritative / Optimizations that break combat / Stress scenarios / Sources

## Separate simulation from presentation

| Layer | Owns | May be reduced under load? |
|---|---|---|
| Simulation | hit results, damage, cooldowns, ammo, effect durations, kills | No. Make cheaper by algorithm only (fewer queries, better filters, staggering). |
| Presentation | tracers, impact particles, sounds, trails, decals, screen shake, ragdoll visuals | Yes. Distance, count and quality scaling are allowed. |

- Server decides; clients display. The server sends one small event ("ability X hit at P"); each client builds its own visuals.
- Never let presentation objects be the source of truth. A cosmetic projectile must not deal damage; a particle count must not gate a hit.
- Tag cosmetic instances `PerfCosmetic*` so `assets/runtime/quality_manager.luau` can scale them. Tag anything that affects fairness `PerfGameplayCritical`; the quality manager never touches those.

## Hitscan

- One `workspace:Raycast` per shot on the server. Cost is dominated by filter setup and by how many shots arrive per frame, not by a single ray.
- Reuse one `RaycastParams` per weapon or per team; do not construct it per shot. Update `FilterDescendantsInstances` only when it changes (`AddToFilter` exists on `RaycastParams`).
- Use `CollisionGroup` and `RespectCanCollide` to cut candidates; keep non-hittable decor on `CanQuery = false` (https://create.roblox.com/docs/reference/engine/datatypes/RaycastParams).
- `BruteForceAllSlow` is documented as not for live experiences. Never enable it.
- Raycast, Blockcast, Spherecast and the Bounds/GetPartsInPart queries are Parallel-Luau Safe; `Shapecast` is Unsafe (https://create.roblox.com/docs/scripting/multithreading). Parallel validation is an option for large batches; measure to confirm it beats serial (compare `Heartbeat/RunService.Heartbeat` time in the MicroProfiler).
- Client may cast its own ray for instant feedback and send the claimed hit. The server re-casts or sanity-checks (range, line of sight, rate of fire); see the authoritative section.

## Projectiles

| Approach | Use when | Cost notes |
|---|---|---|
| Hitscan | instant weapons | cheapest |
| Raycast-stepped (script moves a data record, casts a ray per step) | most projectiles | cost scales with live projectile count x step rate; no physics bodies |
| Physical Part with velocity | slow, bouncing, rolling, or stacking physics matters | adds physics bodies, contacts and network ownership traffic; see `physics-optimization.md` |

Rules:
- Default to raycast-stepped projectiles as data records (position, velocity, owner, lifetime) in one array, advanced by one loop on Heartbeat. One loop for all projectiles, not one thread per projectile.
- Cast from previous position to new position each step so fast projectiles do not tunnel. Use `Blockcast`/`Spherecast` only when the projectile has real width.
- Server-authoritative simulation: the server steps the record and owns hits. Clients render a cosmetic copy (a pooled Part or a particle) interpolated from the spawn event (origin, direction, speed, start time from `workspace:GetServerTimeNow()`). Clients do not need per-step replication.
- Client-side cosmetic-only projectiles are correct for filler (shell casings, secondary sparks). They are wrong for anything that can hit.
- If physical parts are required: set network ownership deliberately (`SetNetworkOwner(nil)` for server-owned) and set `CanTouch`/`CanQuery`/`CanCollide` to the minimum; destroy or return to a pool at end of life (https://create.roblox.com/docs/physics/network-ownership).
- Hard cap live projectiles per player and globally; define what happens at the cap (oldest despawns, new shot is refused) and test it.
- Pool visuals with `assets/runtime/object_pool.luau`. Never `Destroy` and `Instance.new` per shot in a sustained-fire loop (measure to confirm with `memory.cycles` or the `Instances` memory tag).

```lua
-- one loop for every projectile record
RunService.Heartbeat:Connect(function(dt)
	for i = #live, 1, -1 do
		local p = live[i]
		local nextPos = p.pos + p.vel * dt
		local hit = workspace:Raycast(p.pos, nextPos - p.pos, p.params)
		if hit or p.expire < os.clock() then
			if hit then resolveHit(p, hit) end
			live[i] = live[#live]; live[#live] = nil
		else
			p.pos = nextPos
		end
	end
end)
```

## Hitbox queries

| Need | Prefer | Avoid |
|---|---|---|
| Line of fire | `Raycast` | zero-thickness queries for fat shapes |
| Thick beam / melee swing | `Blockcast`, `Spherecast` | many rays hand-spread |
| Overlap a volume | `GetPartBoundsInBox`, `GetPartBoundsInRadius` | `GetPartsInPart` with a complex mesh (use a simple Part) |
| "Who is near" for AoE | character-root lookup via spatial hash (`assets/runtime/spatial_hash.luau`) then exact test | scanning `workspace:GetDescendants()` or all players per hit |

- Always pass `OverlapParams`: set `FilterType`, `FilterDescendantsInstances`, `CollisionGroup`, and `MaxParts` where a cap is acceptable (https://create.roblox.com/docs/reference/engine/datatypes/OverlapParams).
- Put hittable character parts in one collision group and hit queries in that group so map geometry is never a candidate. Max 32 collision groups (https://create.roblox.com/docs/reference/engine/classes/PhysicsService).
- `CanQuery` only matters on parts with `CanCollide = false`; set it explicitly on hitbox helpers (https://create.roblox.com/docs/workspace/collisions).

## Area of effect

- One query per AoE, at the moment of detonation, not per tick per target. For lingering zones, query at a fixed interval (for example 4 Hz) and diff against the previous set to apply enter/exit.
- Filter to character roots (spatial hash or a Humanoid-root collision group) before any per-target work.
- When 16 ultimates fire in one frame, spread resolution over a few frames with `assets/runtime/update_scheduler.luau` only if the delay is below your design tolerance; otherwise keep it in one frame and reduce per-target cost instead. Measure to confirm: `debug.profilebegin("aoe")` around the resolver and read the MicroProfiler.

## Many abilities, effects and cooldowns

- One centralized scheduler. Do not create a `task.delay`, `task.spawn` loop or `while true` per effect, per target or per cooldown.
- Store effects as data: `effects[target] = { {id, expireAt, tickAt, stacks} ... }`. One scheduler (`assets/runtime/update_scheduler.luau`, time-budgeted and staggered) walks due entries and applies ticks and expiry.
- Cooldowns are timestamps (`readyAt = os.clock() + cd`), checked on use. A cooldown needs no running timer. UI countdowns are client presentation derived from the timestamp.
- Damage-over-time ticks: one shared tick (for example every 0.5 s) over due entries, batching all damage for a target into one `Humanoid:TakeDamage` or health write per tick.
- Clean up on death, respawn, leave and round end: remove the target's entries in one place.

## Damage

- Cosmetic damage numbers may use `UnreliableRemoteEvent` (payload over 1,000 bytes is dropped); authoritative state never.
- Compute damage in one function from data (base, multipliers, resistances, crit). Pure arithmetic is cheap; the cost is in how often and where it is called.
- Apply one health write per target per frame when several sources hit in the same frame: accumulate in a table, flush once at the end of the frame (still on the server).

## Movement, knockback, ragdolls, respawn

- Character movement is replicated by the engine; do not mirror it with remotes. Watch `Stats.PhysicsSendKbps`/`PhysicsReceiveKbps` to see physics replication cost (https://create.roblox.com/docs/reference/engine/classes/Stats).
- Knockback: one impulse or velocity set per hit on the physics owner, removed by timestamp via the scheduler; no per-frame force loop. Ragdoll: enable only on death or specific stuns; cap simultaneous active ragdolls, and turn simulation visuals off for distant ones. Clean up constraints on respawn. Check `Stats.ContactsCount` and `Workspace:GetNumAwakeParts()` during mass deaths (https://create.roblox.com/docs/reference/engine/classes/Workspace).
- Respawn: avoid rebuilding the whole character setup per spawn; reuse cached accessories/loadout data, and do not rebuild full UI per spawn (see `ui-performance.md`). Rate-limit server work on a mass respawn wave (many players in one frame) by staggering non-critical setup. The `respawn` stress stage measures this.

## Destructibles

- Bounded piece count, fixed lifetime, `CanQuery = false`, `CanTouch = false`; cap live debris globally and recycle the oldest. Prefer client-only debris plus a server-side intact/broken flag.

## Combat VFX

- Fire one event per effect: `Remote:FireAllClients(effectId, position, params)`. Each client plays it locally. Do not replicate particle or Part instances created on the server.
- Distance-based quality: full effect inside a near radius, reduced emitter `Rate` / fewer emitters in a mid radius, nothing (or a single sprite) beyond it. `ParticleEmitter.Rate`, `.Lifetime`, `.Enabled` are script-writable (https://create.roblox.com/docs/reference/engine/classes/ParticleEmitter). Prefer scaling through `quality_manager.luau`.
- Do not scale down effects that carry information (telegraphs of enemy attacks, danger zones, team indicators). Those are gameplay-critical visibility; see below.

## What must stay server-authoritative

| Item | Rule |
|---|---|
| Damage and healing | Computed and applied on the server only. |
| Hit validation | Server re-casts or validates client claims (origin near character, within range, line of sight, rate of fire, target alive, allowed target). |
| Cooldowns | Enforced on the server by timestamp. The client UI display is cosmetic. |
| Ammo and resources | Server-held counters. Client prediction is display only. |
| Competitive outcomes | Kills, scores, objectives, round results, rewards. |
| Movement sanity | Server checks speed, teleport distance and airtime plausibility for player characters; do not trust client-reported positions beyond tolerance. |
| Effect application | Status effects that change gameplay (stun, slow, invulnerability) are server state. |

- Never move any item above to the client to save server time. If server cost is the issue, reduce query count, filter harder, batch, or stagger.
- Client-side prediction is allowed for presentation only, and must reconcile with the server result without rewarding or punishing the player for the difference.
- Client to server remotes are throttled at roughly 500 requests per second per client per remote type (https://create.roblox.com/docs/scripting/events/remote); rate-limit and validate server side anyway.

## Optimizations that break combat

Test every one of these after each optimization. A cheaper frame that fails any item is a regression.

| Failure mode | Typical cause | Test |
|---|---|---|
| Inconsistent hits (same shot hits sometimes) | filter changed, `MaxParts` cap too low, raycast step too large, staggering delays detection | fire fixed scripted shots at fixed targets; require identical result across runs |
| Duplicated damage | batching or pooling re-fires a handler; a pooled hitbox keeps old state; two loops handle one effect | one hit = one damage; check pooled object resets |
| Delayed inputs | throttled or staggered processing of player actions, scheduler budget too small | measure input-to-result time with `os.clock()` at high load |
| Broken ability interactions | effect order changed by scheduler, stacking rules lost, cleanup removing the wrong entries | scripted pairs: stun+dash, shield+DOT, cleanse during tick |
| Unfair visibility at low quality | telegraphs, projectiles or hit confirms culled at low quality for some players | compare two clients at lowest quality: both must see all gameplay-critical cues |

## Stress scenarios

Use the skill's `benchmark` command with stages. Stage types and parameters:

| Stage type | Params | What it exercises |
|---|---|---|
| `projectiles` | `perSecond`, `lifetime`, `mode = "raycast"` or `"physical"` | projectile loop vs physical parts |
| `aoe_queries` | `perSecond`, `radius` | overlap query cost with your filters |
| `particles` | `emitters`, `rate`, `lifetime` | emitter and render cost |
| `remote_spam` | `perSecond`, `payloadBytes`, `unreliable` | remote handling and throttling |
| `respawn` | `interval` (real `LoadCharacter` cycles) | mass respawn setup cost |
| `custom` | `module`, `fn`, `perSecond` | calls a function in the game's own code |

The `custom` stage is how to exercise the game's real abilities, for example "all 16 players cast ultimates at once":

```lua
{ type = "custom", module = "ServerScriptService.Combat", fn = "debugCastAll", perSecond = 1 }
```

Expose `debugCastAll` from the combat module (guarded to Studio or a test flag so it cannot ship active). It should loop over test actors and call the same code path a real cast uses, including validation, cooldown and damage, not a shortcut.

- Synthetic stages are not real players. They do not exercise client rendering, real network latency, ownership transfer or real input timing. A real multi-client test (several actual clients, ideally including a low-end mobile device) is still required before accepting a combat optimization.
- After the benchmark, re-run the "Optimizations that break combat" checks on the same build.

## Sources

- Physics queries, OverlapParams, RaycastParams, collision groups: https://create.roblox.com/docs/reference/engine/datatypes/OverlapParams , https://create.roblox.com/docs/reference/engine/datatypes/RaycastParams , https://create.roblox.com/docs/reference/engine/classes/PhysicsService , https://create.roblox.com/docs/workspace/collisions
- Parallel Luau thread safety: https://create.roblox.com/docs/scripting/multithreading
- Remotes and throttling: https://create.roblox.com/docs/scripting/events/remote , https://create.roblox.com/docs/reference/engine/classes/UnreliableRemoteEvent
- Network ownership: https://create.roblox.com/docs/physics/network-ownership
- Stats counters and Workspace physics members: https://create.roblox.com/docs/reference/engine/classes/Stats , https://create.roblox.com/docs/reference/engine/classes/Workspace
- MicroProfiler tags: https://create.roblox.com/docs/performance-optimization/microprofiler/tag-table
- ParticleEmitter: https://create.roblox.com/docs/reference/engine/classes/ParticleEmitter
