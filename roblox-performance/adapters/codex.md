# Codex CLI adapter

## Install the skill

Copy the `roblox-performance/` directory to `~/.agents/skills/roblox-performance/` (user-wide) or `<repo>/.agents/skills/roblox-performance/` (one repository). Invoke with `$roblox-performance`, pick it from `/skills`, or let Codex select it from the description.

`agents/openai.yaml` carries Codex-only metadata (display name, default prompt, MCP dependency). Other clients ignore it.

## Connect Roblox Studio

1. In Studio: Assistant > ... > Manage MCP Servers > enable "Enable Studio as MCP server".
2. Assistant Settings > MCP Servers > Quick connect > Codex.

Manual equivalent in `~/.codex/config.toml` (derived from the generic command Roblox documents; not published by Roblox for Codex specifically):

```toml
[mcp_servers.Roblox_Studio]
command = "cmd.exe"
args = ["/c", "%LOCALAPPDATA%\Roblox\mcp.bat"]
```

macOS: `command = "/Applications/RobloxStudio.app/Contents/MacOS/StudioMCP"`.

## Notes

- Tool names in the skill are written without a client prefix (`execute_luau`, `start_stop_play`); they are the `Roblox_Studio` server's tools.
- The bridge (`scripts/bridge.py`) must keep running while Studio installs PerfKit and saves Edit-mode results. If your sandbox blocks listening on localhost, use `python scripts/bundle.py chunks` and paste the install chunks through `execute_luau` instead; playtest results still come back through `collect_results.py` or as return values.
- `collect_results.py` reads the Roblox log folder outside the workspace; allow that read or pass `--logs` with a copy.
