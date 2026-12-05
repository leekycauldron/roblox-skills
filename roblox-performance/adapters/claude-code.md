# Claude Code adapter

## Install the skill

Copy the `roblox-performance/` directory to `~/.claude/skills/roblox-performance/` (all projects) or `<project>/.claude/skills/roblox-performance/` (one project). Claude Code loads it from its `description`; no restart is needed for a new session.

The frontmatter uses only fields from the open Agent Skills spec (`name`, `description`, `license`, `compatibility`, `metadata`), so it also validates on claude.ai and the Skills API.

## Connect Roblox Studio

1. In Studio: Assistant > ... > Manage MCP Servers > enable "Enable Studio as MCP server".
2. Assistant Settings > MCP Servers > Quick connect > Claude Code.

Manual equivalent if Quick connect is unavailable (derived from the generic command Roblox documents; not published by Roblox for Claude Code specifically):

```powershell
claude mcp add --transport stdio Roblox_Studio -- cmd.exe /c "%LOCALAPPDATA%\Roblox\mcp.bat"
```

macOS command: `/Applications/RobloxStudio.app/Contents/MacOS/StudioMCP`.

The server is named `Roblox_Studio`; its tools appear as `mcp__Roblox_Studio__execute_luau`, `..._start_stop_play`, and so on. Every call needs a `studio_id` from `list_roblox_studios`.

## Permissions worth pre-approving

Read-only tools (`list_roblox_studios`, `get_studio_state`, `search_game_tree`, `inspect_instance`, `script_read`, `script_grep`, `get_console_output`) are safe to allow. Keep `execute_luau`, `multi_edit` and `start_stop_play` on ask unless you trust the session: `execute_luau` can modify the place.

The Python tools run through the shell; the bridge is a long-running command, so start it in the background.

## Notes

- The Studio MCP server ships its own skills (`list_roblox_skills`). This skill expects the agent to load `rbx-perf-profiling`, `rbx-scene-analysis`, `rbx-network-simulator` and `rbx-device-simulator-lua` when those areas come up.
- If several Claude Code sessions share one Studio, see "Shared Studio etiquette" in `references/profiling-workflow.md`.
