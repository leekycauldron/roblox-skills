# Network Optimization

Purpose: reduce replication and remote traffic without weakening server authority. Network cost shows up as server heartbeat time (`Replicator` and `Dispatch` tags), bandwidth (`Stats.DataSendKbps`), latency and rubber-banding, not as a single obvious number. Roblox exposes no per-remote byte API, so most per-feature numbers here are application-level estimates; the official inspection route is the MicroProfiler network view. Read the authority section before moving any logic to the client.

## Contents
1. What replicates and what you can measure
2. Remote types and limits
3. Reducing traffic
4. Buffer serialization
5. Update rates and interest management
6. Network ownership
7. Server authority (firm rules)
8. Network simulation
9. Sources

## 1. What replicates and what you can measure

Server-side changes to instances in replicated containers (Workspace, ReplicatedStorage, etc.) and physics state of simulated parts replicate to clients. Client changes do not replicate to the server. Remotes carry explicit messages.

| Measurement | Source | Label |
|---|---|---|
| Aggregate send/receive | `Stats.DataSendKbps`, `DataReceiveKbps` (server: all clients; client: from server) | measured |
| Physics traffic | `Stats.PhysicsSendKbps`, `PhysicsReceiveKbps` | measured |
| Latency | `Player:GetNetworkPing()` (seconds, round trip; client may call on LocalPlayer only) | measured |
| Per-remote bytes | No API | unavailable |
| Per-remote message counts | Count in your own wrapper | estimate / measured (app-level) |
| Individual packet items | MicroProfiler dump, Network menu High, X-Ray -> Network (physics blue, data green, assets red; right-click for "Network events") | measured |
| Data ping | Shift+F3 overlay or Developer Console Server Stats; no script API | measured (manual) |
| Remote traffic in Developer Console Network tab | Not available: that tab shows HTTP/web calls only | unavailable |

`StatsItem:GetValue()` (for example `Stats.Network.ServerStatsItem["Data Ping"]`) is PluginSecurity; game scripts cannot call it.

Network capture exists only in dumps from the desktop client or Studio; mobile uses the Low verbosity default ([network](https://create.roblox.com/docs/performance-optimization/microprofiler/network)). Relevant MicroProfiler tags: `Net PacketReceive`, `Replicator/ProcessPackets`, `deserializePacket`, `Dispatch Data Senders`, `Dispatch Physics Senders and TouchSenders`, `Replicator SendCluster`.

PerfKit commands for this area (run in Studio): `network.census` and `network.tap`. Because Roblox has no per-remote byte API, treat any byte figure they print as an application-level `estimate`, not wire bytes; call counts are `measured` only for the run you executed.

## 2. Remote types and limits

Source: [remote events](https://create.roblox.com/docs/scripting/events/remote), [RemoteEvent](https://create.roblox.com/docs/reference/engine/classes/RemoteEvent), [UnreliableRemoteEvent](https://create.roblox.com/docs/reference/engine/classes/UnreliableRemoteEvent).

| Type | Delivery | Use for | Limits and behavior |
|---|---|---|---|
| RemoteEvent | Reliable, ordered (also across different RemoteEvents) | Gameplay events that must arrive: purchases, damage requests, state changes | No documented payload size limit; docs advise against sending large amounts at once. With no handler connected, messages queue (limited by count and memory), then are discarded with a `Remote event invocation` error. |
| UnreliableRemoteEvent | Unordered, not resent | High-frequency, replaceable data: cosmetic positions, aim direction, VFX triggers | Payloads over 1,000 bytes are dropped (Studio logs how many bytes over). Dropped if no listener (no queue). Dropped when throttled. Exact size is hard to predict because arguments are encoded and compressed. |
| RemoteFunction | Request/response; yields the caller | Rare client-to-server queries that need a reply | Client invoking the server can hang or error if the handler errors or yields forever. Never invoke a client from the server: a client can withhold the reply and stall the server thread. |

Client-to-server throttle: about 500 requests per second per client for RemoteEvents and the same for UnreliableRemoteEvents, each shared across all remotes of that type. Excess RemoteEvent calls are delayed in order; excess unreliable calls are dropped.

Decision rules:

| Data | Choose |
|---|---|
| Must arrive, must be ordered | RemoteEvent |
| Latest value wins, loss is acceptable, under 1,000 bytes | UnreliableRemoteEvent |
| Needs a return value and is rare | RemoteFunction (client calls server only) |
| Every frame, every player, cosmetic | Compute it on the client from replicated state instead of sending it |

Confirm: remote call counts per second (`network.tap`), `Stats.DataSendKbps` before and after, `Replicator`/`Dispatch` tags in the server MicroProfiler. `script_audit.py` rule `remote-in-hot-path` flags `FireServer`/`FireClient` inside per-frame callbacks.

## 3. Reducing traffic

| Technique | How | Watch out |
|---|---|---|
| Batch | Collect changes for a tick, send one message with an array | Batching adds up to one tick of latency; do not batch inputs that need immediate response |
| Delta replication | Send only fields that changed since the last acknowledged state | Needs a full-state resync on join and after loss (reliable remote for resync) |
| Coalesce | Keep the latest value per key, drop older queued ones | Fine for positions; wrong for events (damage hits must not be coalesced) |
| Lower rate | Fire at 10-20 Hz and interpolate on the client | Interpolation hides gaps for cosmetics; never for authoritative checks |
| Attributes/values for slow state | Use instance attributes or ValueObjects for state that changes rarely | Many changing attributes still cost; measure |
| Client-side cosmetics | The server sends one event ("explosion at P"); the client spawns debris, sounds and particles locally | Server-only visuals (`server-side-cosmetics` rule) replicate every part; see `physics-optimization.md` |
| Cut send-per-entity | One remote with an entity id instead of one RemoteEvent per entity | Fewer instances, same payload |
| Send ids, not data | Send an id into a shared lookup table in ReplicatedStorage instead of full config | Table must match on both sides |

Example batched sender:

```lua
-- server
local pending = {}
local lastSend = 0
local function queue(id, pos) pending[id] = pos end  -- latest wins per id

RunService.Heartbeat:Connect(function()
    -- throttle to ~10 Hz
    if os.clock() - lastSend < 0.1 then return end
    lastSend = os.clock()
    if next(pending) == nil then return end
    cosmeticRemote:FireAllClients(pending)
    pending = {}
end)
```

Use an UnreliableRemoteEvent here only if the message stays well under 1,000 bytes; cap entries per message otherwise.

## 4. Buffer serialization

The `buffer` library can be passed through remotes and is compressed in transit ([buffer](https://create.roblox.com/docs/reference/engine/libraries/buffer)). It is smaller than tables of Lua values when fields have fixed ranges (booleans, small ints, quantized floats).

```lua
-- pack id (u16) and position (3 x f32)
local b = buffer.create(2 + 12)
buffer.writeu16(b, 0, id)
buffer.writef32(b, 2, pos.X)
buffer.writef32(b, 6, pos.Y)
buffer.writef32(b, 10, pos.Z)
remote:FireServer(b)  -- server must validate every field
```

Rules:
- Quantize only if the precision loss does not change gameplay (for example 0.05 stud for cosmetic position is fine; for hit validation it is not).
- The receiver must range-check every value read from a buffer sent by a client; buffers are untrusted input.
- Community libraries (Zap, ByteNet) generate buffer serializers. They exist; check their activity and licence before adopting. Do not claim a size win without measuring `network.tap` estimates and `Stats.DataSendKbps`.
- Buffers add code complexity. Use them where the remote is high-frequency or large; leave rare remotes alone.

## 5. Update rates and interest management

| Technique | Detail |
|---|---|
| Per-entity rates | Near or important entities at higher rates; far or unimportant at lower. Decide by distance to the receiving player, not by global rate. |
| Interest management | Send updates for an entity only to players who can see it (within a radius, in the same zone/room). Use `FireClient` per player instead of `FireAllClients`. Spatial hash (`assets/runtime/spatial_hash.luau`) finds nearby players cheaply. |
| StreamingEnabled | Engine-level interest management for instances: clients receive only nearby parts. Settings are edit-time on Workspace (`StreamingMinRadius` default 64, `StreamingTargetRadius` default 1024). `Player:RequestStreamAroundAsync` and `ReplicationFocus` are scriptable. Each extra replication focus costs about one extra player's worth of streaming work. |
| Stagger | Spread periodic sends across frames (`assets/runtime/update_scheduler.luau`) to avoid bursty packets. |

Source: [streaming](https://create.roblox.com/docs/workspace/streaming). Confirm: `Dispatch StreamJob`, `Replicator SendCluster` and `ModelCompleteness Mega Job` tags; `Stats.DataSendKbps`.

## 6. Network ownership

Source: [network ownership](https://create.roblox.com/docs/physics/network-ownership).

- `BasePart:SetNetworkOwner(player or nil)` (server-side call; nil gives ownership to the server), `GetNetworkOwner()`, `SetNetworkOwnershipAuto()`, `GetNetworkOwnershipAuto()`, `CanSetNetworkOwnership()`. The server always owns anchored parts.
- Client ownership gives the owner smooth local physics and lowers server physics cost, but the owner client decides the part's position. A cheater who owns a part can move it anywhere.
- Changing ownership is a gameplay and security decision, not a free optimization. Do not set ownership to a player for anything that decides outcomes (weapons, objective items, currency pickups, competitive vehicles) just to save server time.
- Reasonable client ownership: purely cosmetic or personal physics (a player's own ragdoll visual, a pet that affects nothing). Confirm with the owner of the game before changing it.
- Visualize in Studio: Visualization Options, Network owners. Check Developer Console or MicroProfiler `Distributed Physics Ownership`, `interpolateNetworkedAssemblies`.

## 7. Server authority (firm rules)

Server-side, always: damage and healing, purchases and Robux/product grants, currency and inventory changes, progression (levels, XP, unlocks), competitive outcomes (scores, wins, rankings), item and ability cooldowns, spawn rights, and movement validation (speed, teleport distance, flight checks).

| Do | Do not |
|---|---|
| Client sends intent ("I fired at direction D") | Client sends outcome ("I dealt 50 damage to X") |
| Server validates: range, cooldown, line of sight, state, rate | Trust a client-sent position, distance, timestamp or hit result without checks |
| Client predicts and shows cosmetics immediately; server confirms or corrects | Move the check to the client because it saves server CPU |
| Rate-limit remotes per player on the server | Assume the 500 req/s throttle protects you; it is a transport limit, not validation |
| Validate argument types, ranges and existence of every remote argument | Use client-supplied instance references without checking they are legitimate |

Allowed cost cuts that keep authority: cheaper validation (a distance check before a raycast, cached results), lower validation frequency for non-critical state, server-side batching, parallel Luau for raycast validation (`Raycast` is Safe), client-side prediction of cosmetics only.

If a proposed fix removes server validation to reduce load, reject it and report the trade-off. `script_audit.py` rule `client-trusted-value` flags client-sent values used directly. Never trade exploit resistance for server load.

## 8. Network simulation

Testing under latency and loss is covered by Studio's built-in `rbx-network-simulator` skill (it drives the `settings().Network` knobs; packet loss is capped at 0.5%). Do not duplicate it here. Studio's network simulation is also in the testing modes menu (`Alt+S`, [testing modes](https://create.roblox.com/docs/studio/testing-modes)). Use it to check that interpolation and resync survive latency, then label results `measured` with the simulated settings.

Confirm any network fix with: aggregate Kbps before/after, `network.tap` call rates, server MicroProfiler `Replicator` tags, and a latency run under simulation.

## Sources

- https://create.roblox.com/docs/scripting/events/remote
- https://create.roblox.com/docs/reference/engine/classes/RemoteEvent
- https://create.roblox.com/docs/reference/engine/classes/UnreliableRemoteEvent
- https://create.roblox.com/docs/reference/engine/classes/Stats
- https://create.roblox.com/docs/reference/engine/classes/Player
- https://create.roblox.com/docs/reference/engine/libraries/buffer
- https://create.roblox.com/docs/physics/network-ownership
- https://create.roblox.com/docs/reference/engine/classes/BasePart
- https://create.roblox.com/docs/performance-optimization/microprofiler/network
- https://create.roblox.com/docs/performance-optimization/microprofiler/tag-table
- https://create.roblox.com/docs/performance-optimization/improve
- https://create.roblox.com/docs/workspace/streaming
- https://create.roblox.com/docs/studio/testing-modes
- https://github.com/red-blox/zap
- https://github.com/ffrostfall/ByteNet
