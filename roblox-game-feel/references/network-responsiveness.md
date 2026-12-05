# Network responsiveness

Measure with `scripts/network_audit.luau` (static, traffic, echo) and `input_latency_audit.luau`. Read this before recommending any change that touches remotes.

## First, identify the architecture

| Model | How to recognise it | Where latency shows |
|---|---|---|
| Default Roblox: client-owned characters, server-validated actions | `Workspace.AuthorityMode` Automatic; movement is instant locally | actions that wait for a server reply; other players' positions |
| Custom client prediction | code mentions predict, reconcile, rollback, snapshots | mispredictions and corrections |
| Roblox Server Authority | `Workspace.AuthorityMode = Server`; code uses `RunService:BindToSimulation`, InputActions | engine predicts and rolls back; `RunService.Misprediction` and `Rollback` events |
| Server-driven everything | server moves characters and plays effects | every action, by the full ping |

`inspect_gameplay` reports `authority_mode` and the `net_prediction` code signal. State the model in the game profile.

## Where the time goes

For a server-validated action the player waits: input, client frame, uplink, server frame (up to 1/60 s), validation, downlink, client frame. With 100 ms ping that is roughly 120 to 150 ms before anything authoritative returns. The fix is never to remove validation; it is to stop making the player wait for it before seeing a response.

## The standard pattern

1. **On input, locally and immediately:** animation, sound, UI press state, muzzle flash, predicted projectile visual. Cosmetic only.
2. **Send intent,** not results: which action, aim direction, target id, the client's timestamp. Never damage or "I hit".
3. **Server validates** from its own state: cooldown, resources, range, line of sight, plausibility of the claimed timing. Rejects quietly.
4. **Server applies** the gameplay effect and tells clients what happened (one event).
5. **Clients present** the confirmed result: hit feedback for the attacker, reaction on the target, world effects for everyone.
6. **On rejection,** the attacker's client simply shows no confirmation; if state was predicted (ammo count, cooldown), correct it.

`input_latency_audit` flags the anti-pattern directly: FEEDBACK_WAITS_FOR_SERVER (most inputs get their first feedback only after a remote arrives).

## What may be predicted

| Safe to predict on the client | Never predict |
|---|---|
| own animations, sounds, UI state | damage dealt, health, eliminations |
| own projectile visuals | currency, inventory, drops |
| cooldown display (start the timer locally) | whether a cooldown was actually ready |
| own movement (already the default) | other players' state |

## Lag compensation

For hitscan and fast projectiles, what the shooter saw is in the server's past. Options, from simplest:

- **Generous server-side tolerance:** accept a hit if the target was within a margin of the claimed position recently. Simple and good enough for most Roblox games.
- **Rewind:** the server keeps a short history of character positions and validates the shot against where the target was at the shooter's timestamp (`Workspace:GetServerTimeNow()` gives a shared clock), capped at about 200 to 300 ms so high-ping players cannot hit far into the past.
- **Server Authority mode** provides prediction and rollback in the engine; do not hand-roll both.

Favouring the shooter feels responsive but lets the victim be hit after reaching cover. State the choice and the cap in the design.

## Remote hygiene

- **Rate:** continuous state (aim, held position) at a fixed 10 to 20 Hz with an accumulator, only when changed. Firing a remote every frame is the commonest networking fault (REMOTE_SPAM, REMOTE_FIRED_EVERY_FRAME). Rate limits are around 500 requests per second per client; do not live near them.
- **Channel:** `UnreliableRemoteEvent` for continuous, replaceable state; reliable `RemoteEvent` for things that must arrive. Unreliable payloads over about 1,000 bytes are dropped (UNRELIABLE_PAYLOAD_TOO_LARGE).
- **Payload:** send ids and small numbers, not instances' full state or large tables. Quantise where it does not matter.
- **Batch:** one event per action describing the outcome, not one per effect.
- **RemoteFunction:** `InvokeServer` blocks the caller for a round trip. Fine for fetching data; wrong for gameplay actions.
- **Server broadcast:** `FireAllClients` for every small thing scales with players squared. Send to nearby players or batch per frame (SERVER_BROADCAST_SPAM).
- **Server-side rate limiting** per player per remote is part of validation.

## Remote players

Other players' characters are shown from replicated state and are always slightly in the past. Roblox interpolates default characters. For custom-replicated objects, buffer a little (about 100 ms) and interpolate between snapshots; never snap to each update. Ability and projectile visuals for other players should start from the server event, with projectiles fast-forwarded by the event's age so they line up with the server's version.

## World machines: one event, a shared impact time

A press that crushes what a player drops in, a crane, a gate, a launcher: the result is the server's (payout, the item removed), but the motion must be smooth and everyone nearby should see the impact at the same moment the result lands.

1. The server validates the request, then fires **one** event to all clients at the start of the wind-up, carrying what they need to draw it (which machine, who triggered it, the amount).
2. The server waits a fixed impact delay, then applies the result: removes the item, pays, fires the personal reward event to the triggering player.
3. Each client animates locally from the event: wind-up (anticipation, about 0.25 s), drop (about 0.2 s), then the impact burst, sound and shake.

The server's impact delay must equal the client's wind-up plus drop. Make it a named constant in both files, each with a comment naming the other file, because nothing else ties them together: change the animation alone and the payout lands before or after the hit. Do not tween the machine on the server (stepped motion, SERVER_DRIVEN_COSMETICS) and do not send separate "start", "impact" and "done" events (three chances to arrive out of step with the animation). The delay is short enough (under about half a second) that ping differences between clients do not need compensating; for long sequences send the impact time as a `Workspace:GetServerTimeNow()` timestamp instead. A client that receives a second event while still animating should finish the current slam and still play the impact effects for the new one.

## Measuring honestly

- Clocks differ between machines. Time round trips on one clock (the echo modes do this). For cross-machine ordering use `Workspace:GetServerTimeNow()`, never `os.clock()` or `tick()` from two machines.
- Studio's local server has near-zero latency and no loss. To see realistic behaviour, enable network simulation (the Studio MCP's network simulator skill, or the Network control in the device simulator: latency, jitter and loss per direction) and repeat `input_latency_audit`, `combat_audit` and the echo measurement. Record the exact simulated conditions in the report.
- Report only conditions that were actually applied. "Not tested above 0 ms latency" is a valid and useful limitation.
- One Studio client cannot show what a second player sees. Remote-player presentation needs a two-client local test or a live test; say when it was not done.
- Test traffic with a realistic player count where possible; per-player numbers from `network_audit` let you extrapolate, and the report should say that it is an extrapolation.
