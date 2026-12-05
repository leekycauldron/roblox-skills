# Working through the Roblox Studio MCP

How to discover what the connected Studio can do, run this skill's tools in it, and what to do when a capability is missing. Tool names vary between MCP versions: always go by the tool list your session actually has.

## Discover, do not assume

1. Look at the MCP tool list available to you. Match capabilities, not names:

| Capability | Typical tool name | Used for |
|---|---|---|
| list Studio instances | `list_roblox_studios` | choosing the target place; every call takes a `studio_id` |
| run Luau | `execute_luau` (older: `run_code`) | every measurement tool |
| play control | `start_stop_play`, `get_studio_state` | entering and leaving a playtest |
| read and search scripts | `script_read`, `script_grep`, `script_search` | understanding architecture; verifying heuristic findings |
| explore instances | `search_game_tree`, `inspect_instance` | finding systems, checking properties |
| edit scripts | `multi_edit` | IMPLEMENT and TUNE only |
| simulated input | `user_keyboard_input`, `user_mouse_input`, `character_navigation` | driving the game during recordings |
| capture | `screen_capture`, `video_capture` | visual checks no tool can make |
| console | `get_console_output` | errors; results printed with `print = true` |
| Studio's own skills | `list_roblox_skills` / `get_roblox_skill` (or `skill`) | device simulator, network simulator, profiler, debugger |

2. Call the instance list. No instance: use offline mode (below) and say so. Several: pick by name and confirm with the user before changing anything.
3. Check the state (Edit or playing) before each step. A tool run in the wrong datamodel returns `ok = false` with a message saying which one it needs.
4. Check whether the place is shared. If objects or a playtest appear that you did not create, someone else (a person or another agent session) is using this Studio. Stay read-only in Edit mode and ask before starting a playtest: play mode blocks Edit-mode work for everyone.

## Datamodels

`execute_luau` targets one of three:

- **Edit:** the place file. Static tools run here. Anything changed here changes the place.
- **Client** and **Server:** exist only during a playtest and are thrown away when it stops. Runtime tools run here; temporary objects they create (`__GameFeel...`) vanish with the playtest.

Start a playtest, wait for the character to spawn (the tools wait up to 10 s themselves), run the tool, stop the playtest.

## Running tools

How a tool runs depends on the datamodel. Verified in Studio (see `tests/VALIDATION.md`): from `execute_luau`, `loadstring` and HTTP requests to localhost work in the **Edit** datamodel only. In **Client** and **Server** both are refused (`loadstring() is not available`; HTTP is blocked on the client and gated by Assistant permissions on the server).

Start the bridge first in either case:

```
python scripts/bridge.py <run_dir>
```

It serves `scripts/`, `modules/` and `tests/studio/` on `http://127.0.0.1:47615` and writes posted results to `<run_dir>/raw/`. It binds to localhost only and refuses to start if the port is taken (`--port` to change). Run it in the background and stop it by its own process id when finished. Do not kill processes by matching the name `bridge.py`: other tools use the same file name.

### Edit datamodel: bridge loader

```lua
local H = game:GetService("HttpService")
local B = "http://127.0.0.1:47615"
local json = loadstring(H:GetAsync(B .. "/tool/vfx_audit", true))({})
return H:PostAsync(B .. "/result/vfx_audit", json)
```

- The table argument overrides `CONFIG` fields.
- The reply is a short summary (metrics and finding titles); the full JSON is on disk.
- `?as=<name>` on the result URL saves under another file name.

### Client and Server datamodels: install, call, collect

1. **Install (Edit, before the playtest).** This adds one folder of ModuleScripts, `ReplicatedStorage.__GameFeelTools`, to the place. It is the only time the skill's measurement side edits the place, so get the user's OK first:

   ```lua
   local H = game:GetService("HttpService")
   local B = "http://127.0.0.1:47615"
   return loadstring(H:GetAsync(B .. "/install", true))({ confirm = true })
   ```

   Pass `tools = { "movement_audit", ... }` to install fewer. Installed copies are snapshots: after editing a tool file, stop the playtest and install again.

2. **Call (during the playtest),** in the datamodel the tool needs:

   ```lua
   return require(game.ReplicatedStorage.__GameFeelTools.movement_audit)({ mode = "drive" })
   ```

   The call prints the result to Studio's output in numbered `GAMEFEEL_CHUNK` lines and returns a short summary with an 8-character id. A `start` action returns at once and prints nothing; the matching `stop` call prints the result. Several recorders can run over the same inputs (start `input_latency_audit`, `combat_audit` and `camera_audit`, press the attack key ten times, stop all three).

3. **Collect.** Studio writes its output to a log file; this reassembles the pieces from it:

   ```
   python scripts/collect_results.py <run_dir> <id> [<id>:<name> ...]
   ```

   `<id>:<name>` saves under another file name (for example `performance_audit` from the client and from the server). In the merged report a later file's metrics replace an earlier one's for the same tool, so keep variants in separate run folders when comparing. `--list` shows what the logs hold; `--log <file>` reads a specific log.

4. **Remove (Edit, after the playtest),** and before the place is saved or published:

   ```lua
   return loadstring(H:GetAsync(B .. "/install", true))({ action = "remove" })
   ```

**Do not route around the HTTP block** by having a game script post results on the tool's behalf. The block is a permission the user controls (Assistant Settings > MCP Permissions); if they want server-side HTTP, they can allow `127.0.0.1` there. That path has not been tested with this skill.

**If the place must not be edited at all,** or there is no Python: read the tool file, set `CONFIG` at its top, send the whole file as the `execute_luau` code, and save the returned string to `<run_dir>/raw/<tool>.json`. Every call then carries the whole tool file (14 to 27 KB) and its full result through your context; use it for one or two tools, not a full audit.

## Driving the game during a recording

Two ways:

- **Start, act, stop:** call the tool with `action = "start"`, send inputs with the keyboard and mouse tools (include `wait` steps: 600 ms or more between presses for latency tests, 1500 ms or more for single-attack timing), then call with `action = "stop"`.
- **Run with a person:** `action = "run"`, `duration = N`, and ask the user to play for N seconds. Best for pacing and anything needing real judgement.

Simulated input arrives through the normal input pipeline, so `UserInputService.InputBegan` fires as for a real key. `movement_audit` in `drive` mode needs no input at all.

Automated input proves the timing of responses. It does not prove the game is comfortable to control; that needs a person.

## Conditions the default session does not reproduce

| Condition | How to get it | If you cannot |
|---|---|---|
| Phone viewport and touch | Studio device emulator (Studio skill for the device simulator) | report mobile results as "desktop viewport only" |
| Latency, jitter, loss | Studio network simulator (its Studio skill; or the Network control in the device simulator) | report network timing as "0 ms simulated latency" |
| Several players | local server test with 2+ clients; or a live test place | report per-player numbers and say multiplayer was not exercised |
| Low-end performance | a real device with the Developer Console | report frame times as "development PC, best case" |
| Frame-rate dependence | change the frame cap in Studio settings and repeat the run | rely on `source_scan` and say it was not measured |

Restore any Studio setting you change (network simulation off, device emulation as you found it).

## Offline mode

With no Studio: `python scripts/static_scan.py <source_dir> --out <run>/raw/static_scan.json` applies the same code heuristics as `source_scan.luau`, and you can read the code for architecture. Not available offline: every runtime measurement, instance properties (particles, sounds, GUI layout, settings) unless they exist as files in the project (for example Rojo `*.model.json` or `default.project.json`). List these under limitations; the report labels the run static-only.

## Editing safely (IMPLEMENT and TUNE)

- Read the whole script before editing it. Make the smallest change that does the job.
- Keep the original values: put tunables in one config module and note the previous numbers in the run's `summary.md`, so rollback is one edit.
- After each change: stop the playtest, start it again (scripts are reloaded), re-measure.
- The place is not saved or published by anything in this skill. Do not save or publish unless the user asks.
- In a Rojo-synced project, edit the files on disk, not the Studio copy, or the next sync will overwrite the change. Check for a `default.project.json` before choosing where to edit.
