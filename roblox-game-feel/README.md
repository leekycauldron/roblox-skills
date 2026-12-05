# roblox-game-feel

An agent skill for Roblox projects. It lets a coding agent design, audit, measure, tune and validate how a Roblox game feels to play: movement, combat, camera, animation, effects, audio, physics, input latency, mobile controls, reward presentation, pacing and networked responsiveness.

It is built around measurement. Fourteen Luau tools run inside Roblox Studio through the Studio MCP and return numbers and findings; Python tools score them against a genre profile and write a report with charts; seven optional Luau modules implement the common fixes (including `VfxPresets`, a library of screenshot-verified particle effects). When Studio is not connected, the same code heuristics run offline over source files.

`SKILL.md` is the entry point an agent reads. This README is for the people installing and maintaining the skill.

## Install

The folder is the skill. Its name must stay `roblox-game-feel`.

**Claude Code** (personal, all projects):

```powershell
Copy-Item -Recurse . $env:USERPROFILE\.claude\skills\roblox-game-feel
```

For one project only, copy it to `<project>\.claude\skills\roblox-game-feel` instead.

**Codex CLI:**

```powershell
Copy-Item -Recurse . $env:USERPROFILE\.agents\skills\roblox-game-feel
```

or `<repo>\.agents\skills\roblox-game-feel` for one repository. `agents/openai.yaml` supplies Codex's display name and declares the Studio MCP dependency; Claude Code ignores it.

A directory junction (`New-Item -ItemType Junction`) in place of a copy keeps both installs pointing at this repository. Leave out `tests/` and `.git` if you want a smaller install; nothing at runtime needs them.

**Requirements**

- Roblox Studio with the built-in MCP server enabled (Assistant > Manage MCP Servers) and connected to the agent. Needed for runtime measurement only.
- Python 3.9 or newer. Standard library only; no packages to install.

## Using it

Ask for what you want. For example:

- "Audit this game's movement, combat responsiveness, camera, sound and mobile controls. Use real measurements. Do not change anything."
- "The sword attack feels weak. Baseline it, improve the feedback, and show me before and after."
- "Design the dash for our platformer: timings, feedback, and what to measure."

The agent profiles the game, runs the relevant tools, and writes `feel-audit/<run>/report.md` in the game's project folder. It stays read-only unless you ask for changes.

## What is in the box

| Path | Contents |
|---|---|
| `SKILL.md` | workflow and rules for the agent |
| `references/` | 16 guides: fundamentals, one per domain, Studio MCP usage, scoring rubric, integration, research notes |
| `genres/` | 8 genre guides: shooters, hero shooters, battlegrounds, racing, platformers, simulators, incremental games, survival |
| `scripts/*.luau` | 14 measurement tools for `execute_luau` (see the table in `SKILL.md`) |
| `scripts/bridge.py` | local server so Studio fetches tools and posts results to disk |
| `scripts/_install.luau`, `scripts/collect_results.py` | install the tools into the place for a playtest (Client and Server have no `loadstring` or HTTP) and save their results from Studio's log |
| `scripts/static_scan.py` | offline source scan (same rules as `source_scan.luau`) |
| `scripts/generate_report.py`, `generate_charts.py`, `feel_lib.py` | scoring, SVG charts, Markdown report, before/after comparison |
| `scripts/sync_embeds.py` | keeps the shared Luau helper blocks identical across tools |
| `modules/` | `FeedbackController`, `CameraFeedback`, `HitFeedback`, `InputBuffer`, `EffectPool`, `AudioVariation`, `VfxPresets` |
| `schemas/` | `game_profile.json`, `feel_profile.json`, `audit_results.json`, `genre_profiles.json` (weights and targets), `source_rules.json` (code heuristics) |
| `tests/` | Python test suite, source fixtures, Studio fixture builder and expectations, `VALIDATION.md` |

## Maintaining it

- **Shared Luau code** lives in `scripts/_prelude.luau` and `scripts/_watch.luau`. After editing either, or `schemas/source_rules.json`, run `python scripts/sync_embeds.py`. The test suite fails if the tools are out of sync.
- **Adding a code heuristic:** add a rule to `schemas/source_rules.json`, add a broken and a healthy fixture under `tests/fixtures/src/`, add the rule to `EXPECTED_BAD` in `tests/test_python_tools.py`, sync, run the tests.
- **Changing weights or targets:** edit `schemas/genre_profiles.json`. Weights must sum to 100 per genre; target keys must name a metric a tool really produces. Both are tested.
- **Tests:** `python -m unittest discover -s tests` for the Python side; `tests/studio/README.md` for the in-Studio self-test.

## Known limitations

- **Playtest measurement adds one folder to the place.** `execute_luau` cannot load code or reach the bridge in the Client and Server datamodels, so runtime tools are installed as `ReplicatedStorage.__GameFeelTools` (with the user's OK) and removed afterwards. Results come back through Studio's log file, which `collect_results.py` finds under `%LOCALAPPDATA%\Roblox\logs` (Windows, tested) or `~/Library/Logs/Roblox` (macOS, untested).
- **Engine-level timing only.** Latency figures are measured inside the engine and quantised to frames. They exclude touch-panel, OS and display latency, which need a high-speed camera or hardware probe.
- **Studio is not a phone or a full server.** Frame times, memory and network numbers from a Studio playtest are a best case. Mobile layout checks use device emulation. Real-device and live-server checks are outside the skill.
- **Feedback the tools cannot see.** Particle bursts fired with `Emit()` and tweens of existing GUI are invisible to the feedback watcher, so "no feedback" results need a visual check. Sounds played through the newer `AudioPlayer` graph are counted but not hooked.
- **Code heuristics are substring patterns.** They produce leads, with false positives and false negatives, and must be confirmed by reading the code. They weigh less in scoring for that reason.
- **Readability, animation quality, audio mix and fun are not measured.** The skill supplies checklists and a place to record a reviewer's judgement, labelled as subjective.
- **Scores are heuristic.** They track one game over time. They are not validated against enjoyment, retention or revenue, and are not comparable between games audited differently.
- **Custom rigs.** Tools assume a Humanoid with an Animator on the local character. Vehicles and custom controllers work with `movement_audit` in observe mode; AnimationController rigs need a small edit to `animation_audit`.
- **One client.** A single Studio client cannot show what other players see; remote-player presentation is not measured.
- **Network conditions.** Tools measure under whatever conditions Studio is set to. They do not turn network simulation on by themselves.
- **roblox-level-design** was not available when this was built; the traversal hand-off format is a proposal that has not been tested against that skill.
- **Runtime validation status:** see `tests/VALIDATION.md` for exactly what has and has not been executed.

## Licence and sources

Proprietary. Internal use only. No third-party code, text or assets are included. The ideas it builds on and the existing skills that were reviewed are credited in `references/research-notes.md`.
