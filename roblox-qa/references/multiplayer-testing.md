# Multiplayer testing

## Real clients, not simulation

`shared.RobloxQA.run{ players = n }` starts one server and n real client datamodels through `StudioTestService:ExecuteMultiplayerTestAsync` (limit 8 per session, one session per Studio). The server-side runner can add clients (`AddPlayers`) and each client can disconnect itself (`LeaveTest`). The result records `playersAtEnd` and a `verification` string.

A result from a 1-client run says nothing about multiplayer behaviour. Tests that need two clients report `blocked` when run with one; the release gate treats multiplayer as uncovered unless some run had at least two.

## The `multiplayer` suite

| Test | What happens | Reported |
|---|---|---|
| `simultaneous_join` | 2 extra clients join in one call | Errors, a joiner without a character, unbalanced auto-assigned teams (suspected) |
| `concurrent_same_action` | Two clients fire each `validArgs` remote in the same frame | Impossible values, errors, both winning an `exclusive` action |
| `simultaneous_leave` | 2 extra clients join, then leave in the same frame | Errors, wrong player count |
| `full_server` | Fills to `Players.MaxPlayers` | Blocked when MaxPlayers > 8; errors and missing characters otherwise |

Related tests elsewhere: `lifecycle.late_join`, `lifecycle.leave_cleanup`, `state.leave_during_active_state`, `economy.concurrent_spend`, `memory.join_leave_growth`, `purchases.concurrent_duplicate_receipt`.

## Scenarios to add as project tests

The generic suite cannot know the game's rules. Write project tests (see `regression-testing.md`) for:

- two players collecting the same pickup, opening the same chest, claiming the same plot
- a trade where one side leaves mid-confirmation
- a player joining during each round state, and the last player of a team leaving
- team balancing after uneven leaves; spawn allocation when all spawns are occupied
- a player being replaced mid-match by a new joiner (slots, scores and ownership reassigned)
- hits registered by two players on one target in the same frame

Pattern: start both actions with `task.spawn` so they land in the same frame, then assert a conservation rule (total items, total currency, exactly one winner).

## Latency, jitter and loss

`run{ network = { delayMs = 150, jitterMs = 40, lossPercent = 0.3 } }` sets `settings().Network` for the session and restores the previous values afterwards. Limits (from Roblox's `rbx-network-simulator` skill): delay and jitter up to 500 or 1000 ms depending on the Studio build; loss at most **0.5 percent**; no bandwidth cap; values persist across Studio restarts if not restored. Rerun the `multiplayer`, `remotes` and `state` suites under latency: race windows widen, and client code that assumes instant replies shows errors in the client log.

For measuring responsiveness and rubber-banding, use `rbx-network-simulator` directly; that is diagnosis, not pass/fail testing.

## Limits to state in every report

- At most 8 clients; a 30-player server is never exercised. Report `full_server` as blocked.
- One server only: cross-server behaviour (teleports, MessagingService, MemoryStore, session locks, matchmaking) is not testable in Studio.
- All clients run on one machine with the same hardware and, by default, no latency.
- Test clients have no real accounts: negative UserIds, no friends, no owned passes, default avatars, no age or policy variation.
- Clients cannot rejoin as the same user, so rejoin persistence is checked through the DataStore mock only.
- No human input: movement, aiming and timing-dependent combat need scripted positions (`ctx` helpers move characters on the server) or a human playtest.
