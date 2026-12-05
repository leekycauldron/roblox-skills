# Studio MCP integration

Everything below was checked against the Studio MCP server on 2026-11-30. Call `list_roblox_studios` first, pass `studio_id` on every call, and confirm the target with the user when more than one Studio is open.

## Tools this skill uses

| MCP tool | Used for |
|---|---|
| `list_roblox_studios`, `get_studio_state` | Pick the Studio; check Edit vs Play before acting |
| `execute_luau` (Edit) | Load the kit, static audits, install and uninstall, launch runs, poll results |
| `execute_luau` (Server / Client) | Live inspection during a Play session for targeted debugging |
| `start_stop_play` | Single-client Play sessions for targeted debugging |
| `get_console_output` | Raw output (no level or client/server tag; the kit's monitor is more precise) |
| `script_read`, `script_grep`, `script_search`, `search_game_tree`, `inspect_instance` | Reading code and the tree while building the profile and confirming findings |
| `multi_edit` | Fixes and project test modules, only when modification is authorized |
| `screen_capture`, `user_mouse_input`, `user_keyboard_input`, `character_navigation` | Visual and input checks |
| `get_roblox_skill` | Roblox's own guides: `rbx-unit-test`, `rbx-debug`, `rbx-device-simulator-lua`, `rbx-network-simulator`, `rbx-perf-profiling`, `rbx-scene-analysis` |
| `save_place` | **Not used by QA.** Only when the user asks to save. It never publishes. |

## Loading the kit

Start the bridge on the machine running Studio (it serves the kit and saves results under `<project>/qa/out`):

```
python <skill>/scripts/qa_bridge.py --project <game project dir>
```

Then, `execute_luau` in Edit:

```lua
return loadstring(game:GetService("HttpService"):GetAsync("http://127.0.0.1:38917/bundle.luau", true))()("http://127.0.0.1:38917")
```

This works with `HttpService.HttpEnabled` off: Edit-mode `execute_luau` runs with plugin permissions. The kit is then at `shared.RobloxQA` for later calls. Reload with the same line after a Studio restart or a kit update.

**Without the bridge** (Studio on another machine, or localhost blocked): build the bundle once with `python scripts/qa_bridge.py --write-bundle bundle.luau`, read the file, and send it through `execute_luau` as `return (function() <bundle content> end)()(nil)`. The bundle is about 200 KB, so this costs a large amount of context once per Studio session. With no bridge, summaries are returned as text and nothing is saved to disk: fetch full data in pieces with `execute_luau` (each kit call returns the data table as its second value) and write the files yourself. This path was not exercised during validation.

## Kit API (Edit datamodel)

| Call | Does |
|---|---|
| `QA.inspect()` | Draft game profile -> `profile_draft.json` |
| `QA.static()` / `QA.remotes()` / `QA.ui(opts)` | Static audits -> `static_analysis.json`, `remote_audit.json`, `ui_audit.json` |
| `QA.exportSources()` | Every script source -> `qa/out/src` for selene and luau-lsp |
| `QA.ignore{ "_Debug" }` | Name prefixes to leave out of all audits |
| `QA.install{ instrument = true }` | Put the kit in the place; with `instrument`, redirect DataStore and Marketplace lookups to mocks |
| `QA.run{ players, suites, tests, exclude, seed, timeout, options, network }` | Launch a test session; returns immediately |
| `QA.wait(25)` | Poll; returns the summary when finished. Keep each wait under about 30 s. |
| `QA.manual(true)` | Next normal Play session records errors and uses mocks, runs no tests |
| `QA.uninstall()` | Restore instrumented sources and remove every kit instance |

Each returns a short text summary; the full data is in the saved JSON. Read the JSON with file tools rather than returning it through `execute_luau`.

## What the kit adds to the place, and when it acts

`ServerStorage.__RobloxQA`, `ReplicatedStorage.__RobloxQA_Client`, `ReplicatedStorage.__RobloxQA_Net`, `ServerScriptService.__RobloxQA_Driver`, `StarterPlayerScripts.__RobloxQA_ClientAgent`. All are inert unless the session was launched by `QA.run` (checked with a one-time token) or `QA.manual` is on. Instrumented scripts fall back to the real services when the kit is absent or inert. Uninstall before saving; never publish with the kit installed.

## Measured behaviour and limits

- `execute_luau` freezes Studio until the code yields; long work must `task.wait()`. Calls longer than about 30 s risk the MCP connection, so runs are launched asynchronously and polled.
- **Edit is reachable during a multi-client test** started by the kit, but **not during a `start_stop_play` session** ("Edit datamodel is not available in Play mode").
- Server datamodel: `loadstring` unavailable, HTTP unavailable, cannot create `Player`. DataStores error in an unpublished place.
- Multi-client tests: 1–8 clients, one test per Studio. `EditModeActive` stays true while one runs, so a session stopped from outside cannot be detected except by its time budget.
- **If a run is stopped from outside** (Stop button, another agent), the launch call never returns and the next launch fails with "a previous one is still in progress". Recover by starting and stopping one normal Play session (`start_stop_play` true, then false), then relaunch.
- **One agent per Studio.** Two agents driving the same Studio stop each other's sessions and see each other's test instances. Use a dedicated Studio instance and place file for QA runs.
- `settings().Network` (latency simulation) persists across Studio restarts; the kit restores the values it found.
- `StudioDeviceSimulatorService` setters fail while a server is running; set the device before Play.
- Not available through MCP: starting Team Test, publishing, reading Creator Hub configuration (device availability, product prices), real-device execution, more than 8 clients, more than one server.

## Targeted debugging in a Play session

```lua
-- Edit:    QA.install(); QA.manual(true)      then start_stop_play(true)
-- Server:
local L = require(game.ServerStorage.__RobloxQA.Loader)
return L.import("util").json(L.import("runtime_monitor").summary())          -- errors with traces and counts
-- Server:  L.import("state_probe").snapshot(game.Players:GetPlayers()[1])    -- observable state
-- Client:  execute_luau "Client" can read PlayerGui and call FireServer directly
```

For breakpoints and thread inspection, load Roblox's `rbx-debug` skill.
