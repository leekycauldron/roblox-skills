# roblox-ui-design

An agent skill that makes a coding agent work like a Roblox UI/UX designer and UI engineer: research references, set a visual direction, define design tokens, build mobile-first interfaces, then **look at and measure the rendered result** on real device sizes and iterate.

It is a toolkit, not a style guide. It ships:

| | |
|---|---|
| **Inspector + 9 audits** (Luau, run in Studio) | live GUI hierarchy -> machine-readable snapshot -> layout, overlap/layering, safe areas, touch, typography, contrast, consistency, composition, performance findings with exact instance paths and measurements |
| **Device matrix** | the audits across phones, tablet, 720p/1080p and ultrawide through `StudioDeviceSimulatorService`, merged per finding |
| **Annotation** | findings drawn on the live UI (in-engine) or on a screenshot file (Python), before/after comparison, device contact sheets |
| **State + interaction probes** | per-state capture and diff, press-feedback probe, rapid-input checks |
| **Design-system framework** | JSON tokens -> validated -> contrast-checked -> generated Luau theme; three presets (simulator, competitive, RPG) |
| **25 token-driven components** | buttons, toggles, sliders, tabs, dropdowns, panels, dialogs, tooltips, settings, loading and result screens, currency, progress/health, cooldowns, quests, leaderboard, voting, mobile ability controls, item cards, virtualised inventory, shop cards + purchase flow, toasts, reward popups, feedback effects |
| **Scored reports** | 12-category rubric with per-genre weights; every number labelled measured / sampled / estimated / heuristic / reviewer judgment |
| **Static scanner** | UI code smells from source alone, for when Studio is not available |
| **Reference library** | 17 focused documents loaded on demand |

Start with [SKILL.md](SKILL.md). Tooling recipes are in [references/tooling.md](references/tooling.md).

## Install

The skill is one folder. The folder name must stay `roblox-ui-design`.

### Claude Code

Personal (all projects):

```powershell
Copy-Item -Recurse . "$env:USERPROFILE\.claude\skills\roblox-ui-design"
```

Per project: copy to `<project>/.claude/skills/roblox-ui-design/`. A symlink/junction to this repo works too and keeps it up to date:

```powershell
New-Item -ItemType Junction -Path "$env:USERPROFILE\.claude\skills\roblox-ui-design" -Target (Get-Location)
```

Claude Code picks it up from the description, or invoke it with `/roblox-ui-design`.

### Codex

Codex reads skills from `~/.agents/skills/` (user) and `.agents/skills/` in a repository:

```powershell
New-Item -ItemType Directory -Force "$env:USERPROFILE\.agents\skills" | Out-Null
Copy-Item -Recurse . "$env:USERPROFILE\.agents\skills\roblox-ui-design"
```

Invoke with `$roblox-ui-design` or let it trigger from the description. `agents/openai.yaml` carries the display metadata and declares the Studio MCP dependency. The frontmatter uses only the cross-agent fields (name, description, license, compatibility, metadata).

macOS/Linux: the same folders under `~/.claude/skills/` and `~/.agents/skills/` (`cp -R` or `ln -s`).

### Requirements

- Python 3.10+ (stdlib only). `pip install pillow` for screenshot annotation, comparison and measured contrast.
- Roblox Studio with the built-in MCP server for anything rendered. Without Studio the skill still does static source analysis and says what it could not check.

## Roblox Studio MCP

1. In Studio: Assistant panel -> `…` -> Manage MCP Servers -> enable **Studio as MCP server**.
2. Register the server with your agent. Windows launcher: `cmd.exe /c %LOCALAPPDATA%\Roblox\mcp.bat`; macOS: `/Applications/RobloxStudio.app/Contents/MacOS/StudioMCP`.
   - Claude Code: `claude mcp add roblox-studio -- cmd.exe /c %LOCALAPPDATA%\Roblox\mcp.bat`
   - Codex: add the same command under `[mcp_servers.roblox-studio]` in `~/.codex/config.toml`.
3. For the device matrix, enable the **New Device Simulator** beta feature in Studio (File -> Beta Features) and restart.
4. Start the local bridge from the folder where you want output, then follow `references/tooling.md`:

```powershell
python "$env:USERPROFILE\.claude\skills\roblox-ui-design\scripts\bridge.py"
```

The bridge listens on 127.0.0.1 only, serves `.luau`/`.json` files from the skill folder and writes results under `./.nrui-out/`. It exists so the toolkit can be loaded into Studio with a two-line snippet instead of pasting 150 KB of Luau, and so Edit-mode results land on disk. If several agents share one machine, give each its own Studio instance: two sessions driving the same Studio will stop each other's play sessions.

The skill uses `execute_luau`, `screen_capture`, `start_stop_play`, `get_studio_state`, `user_mouse_input`, `get_console_output` and, when editing is authorised, `multi_edit`. It checks which tools exist before using them.

## Layout

```
SKILL.md                 entry point: rules, modes, the 15-step workflow, what to load when
references/              17 documents (fundamentals, mobile, HUD, genres, shop, onboarding, motion,
                         accessibility, tooling, audit rules, scoring rubric, components, sources)
scripts/
  nrui_core.luau         thresholds, geometry, finding collector
  ui_inspector.luau      runtime GUI hierarchy -> snapshot (schema roblox.ui_snapshot/1)
  layout_audit.luau  overlap_audit.luau  safe_area_audit.luau  touch_target_audit.luau
  typography_audit.luau  contrast_audit.luau  consistency_audit.luau  composition_audit.luau
  performance_audit.luau state_audit.luau  annotate.luau  device_matrix.luau  run_audit.luau
  bridge.py  make_bundle.py                 load the toolkit into Studio / build the paste bundle
  contrast_audit.py  screenshot_comparison.py  generate_report.py  static_scan.py  design_system.py
components/              core (Tokens, Motion, Sound, Util), 25 components in 8 folders, generated themes
assets/themes/           simulator / competitive / rpg design systems (JSON, source of the Luau themes)
schemas/                 design_system, game_ui_profile, audit_results, scoring
examples/                flawed "before" HUD, simulator / competitive / RPG examples
tests/                   fixtures with planted defects, Studio test runners, Python tests
agents/openai.yaml       Codex metadata
```

## Tests

See [tests/README.md](tests/README.md) for the offline suite and Studio test runners.

## Known limitations

- **Edit-mode audits are a first pass.** They see only StarterGui, have no top-bar inset and model Roblox's controls. Runtime-built UI and final vertical fit need the Play-mode client audit.
- **Device simulation is not a device**, and performance numbers are Studio samples. Neither replaces a pass on real phones.
- **Aesthetics are judged, not measured.** Hierarchy, genre fit and icon consistency come from the agent (or a person) looking at rendered screenshots against agreed references. The audits only point at structural symptoms.
- **Contrast** is exact for solid text on solid fills, a worst-case estimate with gradients or translucency, and a single-frame measurement for text over the 3D world.
- **Accessibility**: the checks do not establish compliance with any standard. Screen readers, localisation expansion and gamepad navigation order are not automated.
- **Overlap intent is inferred** from structure; unusual compositions need `NRUIAllowOverlap` / `NRUIModal` attributes.
- **Game states** are captured and diffed, but reaching them is specific to each game.
- **Components**: 25 modules construct cleanly and the main ones were rendered and audited, but several interaction paths (slider drag on touch, dropdown/tooltip edge cases, purchase calls with real product ids, sound) were not exercised; `references/components.md` lists them. No art or audio assets are included: icons fall back to letters and sound roles are silent until a theme supplies ids.
- **Screenshots on disk** depend on the agent harness. Claude Code saves `screen_capture` results to a file; where that is not available the in-engine overlay still works, the Python annotator does not.
- **BillboardGui / SurfaceGui** are counted, not audited.
- **Sibling skills** (`roblox-game-feel`, `roblox-economy`, …) are referenced but none was available to test integration against.

## Future improvements

- Export Play-mode results to disk without returning them through the tool call (a server-side relay is blocked by Studio's HTTP permissions today).
- Pixel-accurate capture mode and per-element screenshot crops in reports.
- World-space UI (BillboardGui / SurfaceGui) audits and gamepad focus-graph checks.
- A Roblox StyleSheet/token export from the same design-system JSON.
- Localisation stress test (pseudo-localised strings at +40%) and `PreferredTextSize` simulation.
- A native-image-size lookup for true aspect and memory checks.
- A `luau`-CLI runner for the pure audit functions against saved snapshots, so the audit logic can be regression-tested without Studio.

## Licence and third-party material

Proprietary. Internal use only. No third-party code, art or audio is bundled; the design references cite their sources in `references/sources.md`, and library licences are noted in `references/components.md` so a project can check them before adding a dependency.
