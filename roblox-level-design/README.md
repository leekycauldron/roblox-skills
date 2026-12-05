# roblox-level-design

An agent skill that designs, builds, audits, polishes and optimizes Roblox maps - with executable tools, not just
advice. It works with Claude Code and OpenAI Codex, drives Roblox Studio through the Studio MCP server, and falls
back to offline analysis when Studio is not available.

- **Design**: game profile -> derived dimensions -> several generated candidates -> audited, ranked, documented.
- **Build**: batched, undoable greybox construction in Studio from a layout file; modular kit; round-trip check.
- **Audit**: sightlines, exposure, spawn safety, per-archetype travel times, cover, chokepoints, dead ends,
  accessibility, traps, racing jumps / checkpoints / shortcuts, obby jump envelopes, static performance census.
- **Polish**: theme, trims, landmark lights and lighting presets that provably leave collision untouched;
  screenshot readability proxies.
- **Optimize**: opt-in playtest telemetry, heatmaps, "why is this area avoided", before/after comparison with a
  fairness verdict and regression list.

Every number is labelled with how it was obtained, every finding has coordinates, evidence, a fix and a
false-positive check, and no score is shown without enough evidence behind it.

## Install

The skill is this folder. The folder name must stay `roblox-level-design` (it must match `name` in `SKILL.md`).

### Claude Code

Personal (all projects):

```powershell
Copy-Item -Recurse . "$HOME\.claude\skills\roblox-level-design"
```

```bash
cp -r . ~/.claude/skills/roblox-level-design
```

Per project: copy to `<project>/.claude/skills/roblox-level-design/` instead. Start a new session; the skill is
picked up automatically from its description, or invoke it with `/roblox-level-design`.

### OpenAI Codex

Per user:

```bash
mkdir -p ~/.agents/skills && cp -r . ~/.agents/skills/roblox-level-design
```

Per repository: `<repo>/.agents/skills/roblox-level-design/`. Invoke with `$roblox-level-design` or let Codex pick
it implicitly (policy in `agents/openai.yaml`). Older Codex builds also scan `~/.codex/skills/`.

Skip the development-only folders when copying if you want a smaller install: `.git`, `.rld-out`, `.claude`,
`tests/__pycache__`. Nothing needs to be compiled or installed: the tools use the Python 3.9+ standard library.
`rld.py contrast` additionally needs Pillow (`pip install pillow`); the skill never installs it for you.

### Check the install

```bash
python scripts/rld.py selftest          # 49 tests, about two minutes
python scripts/rld.py luau --list       # the Studio tools and their READ-ONLY / WRITES labels
```

## Roblox Studio MCP

1. In Studio: Assistant -> Manage MCP Servers -> enable "Studio as MCP server" (see Roblox's Studio MCP docs).
2. Connect your agent client to it (Claude Code: add the Studio MCP server in its MCP settings; Codex: add it to
   `~/.codex/config.toml`). The skill uses whatever tools the server exposes; it expects `execute_luau`,
   `list_roblox_studios`, `get_studio_state`, `search_game_tree`, `inspect_instance`, `script_grep`, `script_read`,
   `screen_capture`, `start_stop_play`, `character_navigation`, `get_console_output`.
3. First call in a session: run the read-only `probe` tool. It reports whether `loadstring`, localhost HTTP and
   pathfinding work in that session, and measures the game settings for the profile.
4. Getting tools into Studio and results out (details in `workflows/build.md`):
   - **Bridge** (verified, Edit mode): `python scripts/rld.py bridge --dir out/` serves the tools on a free
     localhost port and saves results as files. A four-line bootstrap in `execute_luau` loads any tool.
     Play-mode datamodels refused HTTP in testing ("Assistant HTTP permissions are not configured"): use bundles there.
   - **Bundle**: `python scripts/rld.py luau <tool> --set key=value --out tool.luau`, paste as `code`. Tools register
     themselves in `shared` (verified to persist between calls), so `--recall` re-runs them with a few lines.
   - **Pages**: large results return as numbered chunks; `python scripts/rld.py ingest` reassembles them.

Tools marked `WRITES` change the place and require the user's authorization for that place. Auditing uses only
`READ-ONLY` tools. Nothing publishes or saves a place.

## Quick start

```bash
R="python scripts/rld.py"
$R profile-init --genre hero_shooter --out run/profile.json     # then fill it from the probe tools
$R metrics --profile run/profile.json                           # dimensions derived from the game
$R candidates --profile run/profile.json --out run/candidates   # generate, audit, rank
$R analyze run/candidates/lanes_3_s2.layout.json --profile run/profile.json --out run/audit
$R luau build_layout --config run/candidates/lanes_3_s2.layout.json --set parent=Workspace.Map --out run/studio
# ... run the build scripts in Studio (with authorization), export the result, then:
$R compare run/audit/analysis.json run/audit_v2/analysis.json --out run/compare --rubric hero_shooter
```

Worked examples with real outputs are in `examples/` (see `examples/README.md`).

## Layout

```
SKILL.md                 entry point: stance, mode routing, tool map
workflows/               design, build, audit, polish, optimize - step by step
references/              knowledge base (17 files; load only what a task needs), sources.md = bibliography
scripts/rld.py           CLI for every offline tool
scripts/rldlib/          geometry kernel, nav grid, sight, spawns, traversal, spatial, racing, obby, perf,
                         telemetry, scoring, compare, layout generators, SVG, reports, Luau bundler/bridge
scripts/studio/          shared Luau helpers (inlined into every tool)
scripts/inspection/      probe, export, perf census                      (Luau, read-only)
scripts/analysis/        sightlines, verify, pathfinding, boundary, playtest probe (Luau)
scripts/generation/      build_layout, make_kit, polish_pass, cleanup    (Luau, WRITES)
scripts/telemetry/       Recorder module, installer, dump                (Luau, opt-in)
scripts/visualization/   debug_draw overlay                              (Luau, temporary)
scripts/reporting/       pointer: reports are produced by rld.py (rldlib/report.py)
schemas/                 layout, game profile, analysis, telemetry event, rubric (JSON Schema)
templates/               game profile, rubrics per genre, themes, map brief, audit report, art direction,
                         playtest plan, change proposal
examples/                profiles, generated layouts, audit / racing / obby / compare / telemetry reports
tests/                   fixtures with planted defects, unit tests, VALIDATION.md (generated)
agents/openai.yaml       Codex interface metadata
```

## Validation

`tests/VALIDATION.md` is generated by `python tests/run_validation.py` from an actual run and states what was and
was not executed. Summary of the checked-in run:

- 15 of 15 planted defects detected at the planted coordinates (12 walkable-map defects, 3 racing defects);
  3 of 3 healthy controls produce no critical or major findings; identical inputs reproduce identical results.
- These are synthetic box-geometry environments with one known problem each. They show the detectors do what they
  are specified to do. They are **not** accuracy figures for arbitrary real maps.
- Studio integration results (what ran in a real Studio session, and what did not) are in the last section of
  that file.

## Known limitations

- **Offline geometry is approximate.** Blocks and wedges are exact; cylinders, spheres, meshes, unions and terrain
  are bounding boxes or height columns. Confirm visibility findings with the engine `verify` / `sightlines` tools.
- **Travel time is a kinematic estimate** on a sampled grid: no acceleration, air control, coyote time or custom
  controllers. Flyers use a coarse 3D lattice; teleports and grapples are modelled as one use per route; dashes only
  as gap crossings. Calibrate with `playtest_probe`.
- **Defaults are Roblox defaults, not your game.** Auto step-up height and avatar size are not published and are
  assumed until measured. The built-in jump apex is 6.37 studs (JumpPower 50); a game using JumpHeight 7.2 must say so.
- **Sampling resolution.** Features smaller than the nav cell (2 studs by default, larger on big maps) can be
  missed; widths are accurate to about one cell.
- **Scripted mechanics are invisible** to geometry analysis (doors, elevators, spawn shields, moving platforms)
  unless added as markers.
- **Racing uses a point-mass model.** No suspension, drift physics, items or drafting.
- **Performance is a static census.** No frame times, memory or device claims. Mesh triangle counts and texture
  resolutions cannot be read from scripts and are estimated or left unmeasured. Budgets are placeholders.
- **Scores are heuristics**, withheld under 70% evidence coverage, and never predict retention, revenue or fun.
- **Automated bots are not players.** `simulate` exists to test the telemetry pipeline, not to predict behaviour.
- **Layout generators produce greybox starting points**, not finished designs; `open_world` and `sim_hub` are
  block-ins. Asymmetric and vertical-first maps should be hand-authored.
- **Visual quality needs a person.** Contrast and clutter numbers are proxies from single screenshots.
- **Studio tooling varies.** Bridge loading depends on `loadstring` and localhost HTTP being allowed in the MCP
  execution context (verified in Edit mode in one environment; refused in Play mode there).

## Future improvements

- Feed engine-sampled nav cells and fans into the offline pipeline so every metric can be engine-truth.
- Terrain export as a real heightfield; convex-hull approximation for meshes.
- State-augmented travel model for repeated ability use and cooldowns; ladders, trusses, swimming.
- Vehicle model calibration from recorded laps; drift and boost modelling; AI line following for lap validation.
- Multi-client automated playtests (movement scripts per client) and side-swap fairness statistics.
- Telemetry weighting of the dynamic-spawn simulation; kill-line (killer to victim) heatmaps.
- More generators (asymmetric attack/defend, tower, figure-8 circuit) and prefab-based architecture kits.
- Screenshot analysis with automatic character detection instead of hand-drawn boxes.

## License and attribution

MIT (see `LICENSE`, including third-party notices). Sources and their licenses: `references/sources.md`.
