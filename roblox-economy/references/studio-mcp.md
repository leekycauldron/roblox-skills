# Working through Roblox Studio MCP

How to discover and inspect an economy in a live Studio session. Read this when the game is open in Studio rather than (or as well as) on disk.

## Setup (as of 2026-11-30, re-verify)

Roblox Studio has a built-in MCP server: Assistant > ... > Manage MCP Servers > "Enable Studio as MCP server", with quick-connect toggles for Claude Code and Codex CLI. Manual stdio command: Windows `cmd.exe /c %LOCALAPPDATA%\Roblox\mcp.bat`, macOS `/Applications/RobloxStudio.app/Contents/MacOS/StudioMCP`. Source: https://create.roblox.com/docs/studio/mcp

The older open-source `Roblox/studio-rust-mcp-server` was archived in April 2026 and points to the built-in server. Its tools had different names (`run_code` rather than `execute_luau`).

## Discover what you have first

Tool sets differ between Studio versions and between the two servers. Do not assume a tool exists.

1. List the connected Studio instances. Several can be open; every call takes a `studio_id`. Pick by place name or file and confirm with the user before working in a place you did not open.
2. Note each instance's mode (Edit or Play). Economy discovery wants **Edit** mode.
3. List the available tools and map them to the jobs below. If a job has no tool, say so and fall back to source on disk or ask the user to paste the code.

| Job | Built-in server tool (names seen 2026-11) | If absent |
|---|---|---|
| Run read-only Luau | `execute_luau` (datamodel Edit) | paste `economy_inspector.luau` into the command bar and copy the output |
| Find scripts by text | `script_grep`, `script_search` | inspector "summary" mode |
| Read one script | `script_read` | inspector "sources" mode |
| Browse instances | `search_game_tree`, `inspect_instance` | inspector "values" mode |
| Playtest and console | `start_stop_play`, `get_console_output` | ask the user to run it |
| Products and passes via Open Cloud | `open_cloud_invoke` (when present) | ask the user for the Creator Hub product list |

## Shared sessions

A Studio instance may be shared with other agents or people. Do not stop a playtest you did not start. If Studio is not in Edit mode, wait and retry, or ask. Leave instances you did not create alone, including ones that look like test fixtures.

## Running the inspector

`scripts/economy_inspector.luau` is read-only: it reads script sources, value objects, attributes and remote names, and returns one JSON string. It creates and changes nothing.

1. Open the file, set `CONFIG.mode`, and send the whole text to the Luau execution tool against the **Edit** datamodel.
2. `summary` first. It lists the scripts that carry economy keywords with the matching lines, remotes, `leaderstats` templates, DataStore names and candidate product ids. Use it to decide what to read.
3. `sources` when you want the analyzers to see the code. Output is chunked by `CONFIG.maxChars` (default 180,000 characters). Save each chunk; if `nextIndex` is not null, run again with `CONFIG.startIndex = nextIndex`. Merge the `scripts` arrays into one JSON file, then:

```
python scripts/economy_inspector.py --code dump.json --out discovery.json --draft-profile draft.json
python scripts/exploit_analyzer.py --code dump.json --out exploits.json
```

4. `values` when prices live in `IntValue` / `NumberValue` objects or attributes rather than in code.
5. `CONFIG.listDeveloperProducts = true` makes one MarketplaceService web call to list developer products with their current prices. It only works in a published place and is off by default.
6. `CONFIG.pathFilter` (for example `"ServerScriptService.Economy"`) narrows the scan in large places.

Large results can exceed what a tool call returns. Narrow with `pathFilter`, lower `maxChars`, or read individual scripts with the script-reading tool instead.

Limits worth stating in a report: `leaderstats` are usually created at runtime, so an empty list in Edit mode proves nothing; candidate product ids are every long number in purchase-related scripts and must be confirmed; packages and scripts with restricted source return no text.

## Things only a playtest shows

Static reading covers most of the economy. A short playtest (only with the user's agreement, in a development place) answers: what the starting balance really is, how fast the core loop pays in practice (use this to set `rate` values instead of guessing clicks per second), whether displayed prices match what the server charges, and what offline income is granted on rejoin. Read values from the server datamodel, not the client's UI.

## What not to do through MCP without explicit authorization

Editing scripts or config, inserting instances, writing DataStores, changing product prices or settings through Open Cloud, saving or publishing the place, and firing remotes to test an exploit in anything but a development place the user controls. Propose the change, wait for a yes that names it, then act.

## When there is no MCP

Work from the Rojo project or exported `.luau` files with `economy_inspector.py --code <dir>`. If the user has neither, ask them to run `economy_inspector.luau` in the Studio command bar and paste the output.
