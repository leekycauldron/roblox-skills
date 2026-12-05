# Physics interactions

Measure with `scripts/physics_audit.luau` (Server datamodel for network ownership). Frame-rate dependence is checked from code by `source_scan`.

## Goal: satisfying and predictable, not realistic

Players want objects to respond to them, consistently. Unless realism is a stated design pillar, choose the approach that gives the same pleasing result every time over the one that is physically correct.

| Need | Prefer |
|---|---|
| Purely visual motion (door swing, pickup bob, debris arc that cannot hurt) | tween or scripted curve on each client |
| Predictable gameplay motion (thrown grenade, knockback, launch pad) | deterministic: computed trajectory or a fixed impulse on a known mass |
| Emergent interaction (stacking, vehicles, ragdolls players push around) | real simulation, with limits |

Full simulation is the most expensive and least predictable option. Use it where emergence is the fun.

## Common interactions

- **Collecting and magnetism:** move pickups toward the player with scripted easing on the client once inside a radius (accelerating, ending in a small scale-down and a sound), not with forces. Grant on the server by distance check. Generous radius; nobody enjoys missing a coin by a stud.
- **Throwing and launching:** compute the launch velocity from the wanted range and arc; apply once with `ApplyImpulse` or by setting `AssemblyLinearVelocity`. Give the thrower network ownership for the flight so it leaves the hand immediately, and validate the result on the server.
- **Knockback:** a fixed velocity along a direction with a slight upward component, for a fixed duration, with air control reduced. Apply on the owner of the character (its client) from a server event. Consistent distance for the same attack is what makes it feel fair. Clamp the total so stacked hits cannot fling.
- **Ragdolls:** switch to constraints on the owning client, cap the duration, and blend back with a get-up animation. Long uncontrolled ragdoll is a control lock (see `gameplay_telemetry.control_locked_pct`).
- **Destruction:** swap to pre-fractured pieces from a pool, give them a short scripted burst, then anchor or remove within a couple of seconds. Do it per client for anything decorative.
- **Pulling and carrying:** `AlignPosition` and `AlignOrientation` with capped force toward a hold point, the carried object's collisions with the carrier disabled by collision group, and ownership set to the carrier.
- **Vehicles:** set network ownership to the driver; tune for stability first (low centre of mass, damped suspension) and add feel through camera, sound and effects.

## Stability problems and causes

| Finding | Typical causes | Fixes |
|---|---|---|
| PHYSICS_FLING | parts spawned or CFramed inside others; character colliding with what it holds or sits in; tiny mass against huge mass; conflicting constraints | spawn clear; collision groups; mass ratios within about 1:10 via `CustomPhysicalProperties`; clamp velocities; never CFrame unanchored parts into geometry |
| PHYSICS_JITTER | over-constrained assemblies; stacks of small parts; scripts writing velocity every frame; springs with too little damping | weld what need not move; raise damping; remove redundant constraints; stop per-frame writes at rest |
| NETWORK_OWNERSHIP_FLAPPING | automatic ownership handoff between nearby players | explicit `SetNetworkOwner`: the interacting player while interacting, the server for contested or gameplay-critical objects |
| PHYSICS_LOAD_HIGH | debris left simulating; decorative physics | anchor after settling; despawn; replace with client effects |
| THIN_SIMULATED_PARTS | thin colliders tunnelling at speed | thicker invisible collider welded to the thin visual |

Unintended flinging of characters is the single most trust-destroying physics bug. Treat any `character_fling_events` above zero as major.

## Network ownership

- Unanchored parts are simulated by one machine: a nearby client, or the server. Whoever owns it sees it respond instantly; everyone else sees it after replication.
- Give ownership to the player who is directly manipulating the object. Take it back to the server (`part:SetNetworkOwner(nil)`) for anything that decides gameplay outcomes or that several players contest, and validate client-owned results (position, speed) on the server.
- Ownership is set from the server only, and only on unanchored assemblies.
- Under `Workspace.AuthorityMode = Server` the model is different: the server is authoritative and clients predict. Read `network-responsiveness.md` first.

## Frame-rate and timestep

- Physics runs at 240 Hz by default (adaptive stepping may run some assemblies at 120 or 60 Hz). Scripts run once per frame. Any script that moves or accelerates something per frame without multiplying by dt runs faster at high frame rates (FRAME_DEP_MOTION).
- Apply continuous forces through constraints and mover instances (`VectorForce`, `LinearVelocity`, `AlignPosition`), which the solver integrates correctly, not through per-frame velocity edits.
- For custom integration, use the `dt` passed to `PreSimulation` or `Heartbeat`, and clamp it (for example to 1/15 s) so a hitch does not launch things.

## Cost

Each awake assembly costs simulation time on its owner and bandwidth to everyone else. Keep the awake count low (`awake_assemblies_avg`), prefer anchored-until-touched for scenery, and test with a realistic number of players causing chaos, not an empty server.
