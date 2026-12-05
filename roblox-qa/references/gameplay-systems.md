# Gameplay systems: economy, combat, movement, racing, rounds, memory

Each section says what the kit checks generically, what needs profile data, and what needs a project test. Design questions go to the matching skill; QA checks that the implementation does what the design says.

## Economy and progression (`economy` suite)

Owner of balance and pricing: `roblox-economy`. QA owns correctness.

| Check | Needs |
|---|---|
| No NaN, infinite or negative balances in any player's state (`state_invariants`) | `currencies` in the profile improves detection beyond `leaderstats` |
| A transaction changes exactly its listed keys by exactly the listed amounts (`transactions`). Titles distinguish "payment without item" from "item without payment". | `transactions` with `given` and `expect` |
| Simultaneous purchases cannot overspend (`concurrent_spend`) | a transaction with a cost and a `given` balance that funds exactly one purchase |

Invariants to encode as project tests: conservation in trades (total currency and items before equals after, across both players); inventory never exceeds capacity; prerequisites enforced (level, previous upgrade, owned item); multipliers combine as designed (write the expected number from the design doc); level thresholds at the exact boundary XP; rebirth resets exactly the documented fields; daily and limited-time rewards keyed to server time (`os.time()`), never client time; no progression state from which the next step is unreachable.

Very large values: check what happens near 2^53 (doubles lose integer precision) and at any `IntValue` limit.

## Combat and movement

Owner of feel and responsiveness: `roblox-game-feel`. Owner of geometry and spatial fairness: `roblox-level-design`.

Generic: review server-side validation of damage handlers in source. `respawn.temporary_state_reset` covers buffs and status effects that must end at death (declare them in `temporaryState`); `physics.network_ownership` flags client-simulated parts under `serverAuthoritativePaths`.

Project tests to write, using two clients:
- damage formula against known inputs, including armour, crits (seeded) and immunity windows
- cooldowns enforced on the server: two activations inside the cooldown, one effect
- respawn protection: damage during the protection window is ignored
- friendly fire on and off; team change mid-fight
- simultaneous lethal hits on one target: one death, one kill credit
- death during an ability: its effects, connections and projectiles are cleaned up
- disconnect during combat: no error, kill credit resolved, no orphaned projectiles
- hit validation: a hit claimed from beyond weapon range is rejected (compare server positions)
- teleports and vehicles: seat ownership, exit position, no state left on the old seat

Positions: move characters on the server (`character:PivotTo`) to set up ranges. Characters are client-simulated, so allow a moment for the client to accept the new position, and report timing-sensitive results as approximate.

Not automatable here: hitbox feel, animation timing, latency compensation quality, exploits that depend on physics manipulation by a modified client.

## Racing (`physics.checkpoint_sequence`)

Declare `racing` in the profile: `start`, ordered `checkpoints`, `finish`, `lapKey`. The test moves a character onto the parts and reports a confirmed defect when a lap is counted after: the finish alone; a skipped checkpoint; the first checkpoint repeated; reverse order. It then checks one correct lap counts exactly once.

Add as project tests: placement with two racers (including a tie in the same frame: both get a consistent, documented result), reset to last checkpoint, out-of-bounds recovery, joining mid-race, finishing after the timer.

## Rounds and state machines (`state` suite)

Declare each machine in `stateMachines`: where the state lives, the states allowed to wait indefinitely (`restStates`), a maximum time per state, and allowed transitions.

- `progresses`: watches with the minimum player count; reports a softlock when a non-rest state outlives its limit, and any transition not in the allowed map.
- `leave_during_active_state`: waits for a non-rest state, makes a client leave, and reports a softlock if any state then outlives its limit before the machine returns to rest; then restores players and checks the machine moves again.

Add as project tests: no votes, tied votes, every player leaving, a join during each transition, duplicate start requests, a forced early end, all players dead, map load failure (make the map source unavailable), missing objectives. For each state, name its exit that does not depend on a player doing something. A state without one is a softlock waiting for the right disconnect.

## Memory and resource lifecycle (`memory` suite)

Owner of optimisation: `roblox-performance`. QA reports leaks as defects with evidence.

- `respawn_growth`: one warm-up respawn, then five measured. Instance counts per container are exact: a container that grows on every cycle is a **confirmed** leak, with the growing children named. Memory tags (LuaHeap, Signals, Instances) rising every cycle by 0.5 MB or more are **suspected** only.
- `join_leave_growth`: the same over four join and leave cycles.

What these cannot see: leaked connections that create no instances (covered statically by S005/S006 and, when the leak has an effect, by `respawn.handler_multiplicity`), Lua tables that grow without instances, and client-side leaks (run the cycles and read client memory with `rbx-perf-profiling`). Garbage collection is not forced, so short runs under-report Lua heap growth; raise `options.memoryCycles` for more signal.

Typical causes to look for when a leak is confirmed: a per-character object parented outside the character, a table keyed by player or character never cleared in `PlayerRemoving`, a connection whose closure holds the character, debris that is created faster than its lifetime.
