# Roblox testing: what runs where

## The three execution contexts

| Context | Reached with | Can do | Cannot do |
|---|---|---|---|
| Edit datamodel | `execute_luau` `datamodel_type="Edit"` | Read and write script sources, `loadstring`, HTTP to localhost, `StudioTestService:Execute*`, `StudioDeviceSimulatorService`, `settings().Network` | See runtime state |
| Server datamodel (in a playtest) | `execute_luau` `"Server"` | `require` installed ModuleScripts, read and change live state, `StudioTestService:AddPlayers/EndTest` | `loadstring` (off by default), HTTP (not configured for the assistant), create `Player` objects, real DataStores in an unpublished place |
| Client datamodel (in a playtest) | `execute_luau` `"Client"` | `LocalPlayer`, `PlayerGui`, `FireServer`, `Stats.PerformanceStats.Ping` | Anything server-side |

These were measured against Studio through the MCP server on 2026-11-30; re-check them when a Studio release changes behaviour.

Consequences for the kit:

- Code must be **installed as ModuleScripts in Edit mode** before a session, because the server cannot load code from strings.
- Results leave the session as the **return value of `StudioTestService:EndTest`**, which the Edit-side launcher receives and posts to the bridge.
- `shared` persists between `execute_luau` calls in the same datamodel, so the kit lives at `shared.RobloxQA`.

## Session types

| Started by | Clients | Use |
|---|---|---|
| `shared.RobloxQA.run{ players = n }` (calls `ExecuteMultiplayerTestAsync`) | 1 to 8 simulated clients named Player1..N with negative UserIds | All automated suites. Clients can be added (`AddPlayers`) and can leave (`LeaveTest`) mid-session. |
| MCP `start_stop_play` | One client signed in as the Studio user | Targeted debugging with live `execute_luau` access. Turn on `QA.manual()` first to record errors and use mocks. Clients cannot be added or leave. |
| Open Cloud Luau Execution | None | Headless module tests in CI. Physics does not run, Scripts and LocalScripts do not auto-run, and DataStore calls hit live data. Not used by this skill. |

A Studio multi-client session shares one machine: client frame rate drops as clients are added, and all clients have near-zero latency unless network simulation is on (see `multiplayer-testing.md`).

## Unit tests vs the suites here

- **Unit tests** check one ModuleScript in isolation. Use the project's framework when it has one: Jest Roblox (`Roblox/jest-roblox`, MIT, maintained) or TestEZ (`Roblox/testez`, Apache-2.0, archived since 2024 but still common). With none, use the harness in Roblox's own `rbx-unit-test` Studio skill (`get_roblox_skill`). Never install packages into a project unasked.
- **The suites in this skill** are integration tests: they run the whole game in a session with real clients and check invariants from outside. They find bugs that unit tests cannot (lifecycle, replication, concurrency, client trust) and cannot replace unit tests for pure logic.

Project regression tests can be either kind. See `regression-testing.md`.

## Determinism

- Each run records its seed (default 1) so project suites can reproduce randomized gameplay scenarios.
- Tests still depend on engine timing (replication, physics, respawn). The harness waits for conditions rather than fixed delays where it can, and re-checks a state change before reporting it. A finding that appears once and not on rerun should be reported as intermittent, with both runs cited.
- A game that uses `math.random` or `os.time` for outcomes makes exact-value assertions unstable; assert invariants (never negative, changes at most once) rather than exact values.

## What "verified" means

Every test result carries `verification`, for example `executed in Studio with 2 real clients`. Static findings carry `static-only`. Report the two separately and never describe a static finding as tested.
