# Studio self-test

Checks that the Luau tools find deliberately planted problems and stay quiet on a healthy control. Needs a Studio instance with an **empty scratch place** that nobody else is using: the fixture adds objects and scripts, and the test starts and stops playtests.

Files here:

| File | Purpose |
|---|---|
| `module_tests.luau` | unit tests for `modules/` (Edit datamodel; creates only unparented instances, so it is safe in any place) |
| `build_fixture.luau` | builds the `broken` or `healthy` test game (modifies the place; needs `{ confirm = true }`) |
| `remove_fixture.luau` | removes everything the builder created and restores `Players.RespawnTime` |
| `expected.json` | what each tool must and must not report per variant |
| `../check_expected.py` | compares a run folder with `expected.json` |

## Procedure

Run once per variant, into separate run folders. `B` is the bridge address. Client and Server tools cannot use the bridge loader (no `loadstring` or HTTP there), so they are installed into the place first and their results are collected from Studio's log; see `references/studio-mcp.md`.

1. Start the bridge: `python scripts/bridge.py tests/_out/<variant>`.
2. Module tests (Edit): `return loadstring(H:GetAsync(B .. "/test/module_tests", true))({ bridge = B })`. Expect `failed = 0`.
3. Build (Edit): `return loadstring(H:GetAsync(B .. "/test/build_fixture", true))({ variant = "<variant>", confirm = true })`.
4. Static tools (Edit), each posted to `/result/<tool>`: `inspect_gameplay`, `source_scan`.
5. Install the runtime tools (Edit): `return loadstring(H:GetAsync(B .. "/install", true))({ confirm = true })`. Do this after step 4 so `source_scan` does not read the installed copies.
6. Start a playtest and wait for the character.
7. Client tools, each called as `require(game.ReplicatedStorage.__GameFeelTools.<tool>)(<config>)`:
   - `movement_audit` `{ mode = "drive" }`
   - start `input_latency_audit` `{ action = "start" }`, `combat_audit` `{ action = "start", attackInputs = { "F" }, duration = 40 }` and `camera_audit` `{ action = "start", duration = 40 }` together, press F ten times 1800 ms apart, then stop all three
   - `audio_audit` `{ action = "start" }`, hold W for 6 s, stop
   - `gameplay_telemetry` `{ action = "run", duration = 12 }`, `vfx_audit`, `mobile_audit`, `animation_audit` `{ action = "run", duration = 3 }`, `performance_audit` `{ duration = 4 }`
8. Server tools: `network_audit` `{ mode = "traffic", action = "run", duration = 6 }`, `physics_audit` `{ duration = 8 }`.
9. Save every result: `python scripts/collect_results.py tests/_out/<variant> <id> ...` with the ids the calls returned.
10. Stop the playtest.
11. Check: `python tests/check_expected.py tests/_out/<variant> --variant <variant>`.
12. Clean up (Edit): `/install` with `{ action = "remove" }`, then `return loadstring(H:GetAsync(B .. "/test/remove_fixture", true))()`; confirm it reports `remaining fixture objects: 0`.

Repeatability: run `movement_audit` twice on the healthy variant, save the second under another run folder and compare with `generate_report.py --baseline`.

Rollback: after step 12, no instance whose name contains `GameFeel` should remain, and `Players.RespawnTime` should equal its original value.

## Not covered by this fixture

- Unreadable combat effects: no tool measures readability.
- Physics jitter: the fixture plants a fling only, so `PHYSICS_JITTER` is checked only as absent on the healthy variant.
- Frame-rate-dependent movement at runtime: caught from code (`FRAME_DEP_MOTION`); measuring it needs two runs at different frame caps.
- Touch conflicts on a real device, simulated latency, and multiple clients.

Results of the last execution are recorded in `../VALIDATION.md`.
