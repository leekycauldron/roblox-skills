# roblox-performance

An agent skill for Roblox performance engineering: profile, audit, optimize, stress-test, benchmark and guard, using real measurements from Roblox Studio wherever Studio exposes them. Works with Claude Code and Codex CLI. Agents read `SKILL.md`; this file is for the people installing it.

## Install

The skill is the `roblox-performance/` directory. The directory name must stay `roblox-performance` (it has to match the `name` in `SKILL.md`).

**Claude Code** (personal: every project; or per project):

```powershell
Copy-Item -Recurse roblox-performance "$env:USERPROFILE\.claude\skills\roblox-performance"
```

```bash
cp -r roblox-performance ~/.claude/skills/roblox-performance        # or <project>/.claude/skills/
```

**Codex CLI** (user-wide, or `.agents/skills/` inside a repo):

```powershell
Copy-Item -Recurse roblox-performance "$env:USERPROFILE\.agents\skills\roblox-performance"
```

```bash
cp -r roblox-performance ~/.agents/skills/roblox-performance
```

Then connect Roblox Studio's built-in MCP server (Studio: Assistant > ... > Manage MCP Servers > Enable Studio as MCP server, then Quick connect for your client). Details and manual config: `adapters/claude-code.md`, `adapters/codex.md`. Rojo projects: `adapters/rojo.md`.

The offline tools use Python 3.10 or later and its standard library. Studio compiles the Luau modules.

## Use

Ask in plain language, for example:

- "Audit the current Roblox game for low-end mobile performance, memory leaks, excessive network traffic, inefficient scripts and full-server combat scalability. Don't modify anything."
- "Optimize the game for 16 simultaneous players using superpowers. Benchmark before and after every major optimization."
- "Review this branch for performance regressions." (Guard mode)

In Claude Code the skill triggers from its description; in Codex use `$roblox-performance` or let it trigger implicitly.

## What is in the box

| Path | Contents |
|---|---|
| `SKILL.md` | Rules, modes, workflow, tool index |
| `references/` | One guide per area (workflow, principles, Luau, memory, network, combat, physics, rendering, NPC, streaming, UI, mobile, limitations) |
| `scripts/*.py` | Static analyzer, bridge, bundler, log collector, benchmark comparison, report generator |
| `scripts/*.luau` | PerfKit: profiler, audits, memory and network diagnostics, stress and benchmark runners, host scripts |
| `scripts/snippets/` | `execute_luau` snippets: MicroProfiler (LibMP) and Script Profiler capture, script export, uninstall |
| `assets/runtime/` | Reusable game-side libraries: adaptive quality manager, object pool, update scheduler, spatial hash |
| `assets/budgets/presets.json` | Performance budgets: base plus nine genre presets |
| `schemas/` | JSON Schemas for the performance profile, benchmark results and budget files |
| `tests/` | Python unit tests, paired bad/good Luau fixtures, and the in-Studio self-test suite |
| `agents/openai.yaml` | Codex display metadata and MCP dependency |

## Safety properties

- Read-only unless changes are authorized; never publishes; refuses to stress-test outside Studio without an explicit double opt-in.
- The bridge listens on 127.0.0.1 only, needs a token, accepts JSON only, and writes only inside its output folder.
- PerfKit instances are marked and removed by `scripts/snippets/uninstall.luau`.
- No player data is collected. The network tap records per-remote counts and, per sender, only a UserId-keyed count held in memory for the duration of the tap.

## Run the tests

```bash
cd roblox-performance
python -m unittest discover -s tests -p "test_*.py" -v
```

The in-Studio suite needs Studio: start `scripts/bridge.py`, install with `?runtime=1&tests=1`, start a playtest, then run `PK.invoke("Server", "run", "selftest", {})`. Limits: `references/known-limitations.md`.
