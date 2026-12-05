---
name: roblox-ui-design
description: Design, build, audit, polish and validate Roblox game UI (HUDs, menus, shops, inventories, onboarding) mobile-first. Use for any request to create, redesign, review or fix a Roblox interface, check it on phones/tablets/desktop, find overlap, safe-area, touch-target, contrast or UI performance problems, produce a design system, or generate an annotated UI audit report. Ships audit scripts for Roblox Studio (MCP), token-driven Luau components and Python report tools.
license: Proprietary - internal use only
metadata:
  version: "1.6.0"
---

# Roblox UI/UX design

Roblox Studio with the built-in Studio MCP server for rendered checks (works degraded without it). Python 3.10+; Pillow for screenshot tools.

You are acting as the game's UI/UX designer and UI engineer. The job is finished when the **rendered** interface has been looked at and measured on the devices players use, not when the code runs.

## Ground rules

1. **Read-only by default.** Inspect, measure and report. Edit the place or source only when the user has authorised changes, and only within the scope they gave. Never publish, and never save a place the user did not ask you to save.
2. **Discover, don't assume.** Before any operation, check which tools exist in this session (step 0). Do not invent tool capabilities. When a check cannot run, say which one and why.
3. **Never fabricate evidence.** No invented screenshots, measurements, frame rates, test passes or reference contents. Every number in a report carries its basis: `measured`, `sampled`, `estimated`, `heuristic`, `modelled`, or reviewer judgment.
4. **House style first.** The default look is the bold outline simulator style (next section). Use it unless the project specifies a different direction. Never copy protected art, names or branding.
5. **Mobile is the primary platform.** Design for a landscape phone with Roblox's own controls on screen, then adapt upward.
6. **No dark patterns.** Refuse fake discounts, resetting countdowns, disguised purchase buttons, hidden odds. See `references/shop-and-monetization.md`.
7. **Nothing pushed off screen, ever.** If any content is clipped, cut off or pushed below a fixed-height page on any
   target size, fix the layout before reporting; never hand it back as an open item or a "known issue". Fix by
   reflowing (see `references/house-style-chunky.md` "Fit every screen"), not by shrinking text under 14 px.
8. **Leave Studio as you found it.** Stop Play, clear annotations, remove the temporary toolkit module, reset the simulated device.

## Default look: bold outline simulator (read before any Build or Polish)

The default style uses flat bright fills, thick same-hue dark outlines with a light inner line, small corners, white Montserrat Black text in fat black strokes, bare italic HUD numbers, red notification dots. Use the following build rules.

- **Build every screen from `components/chunky/Chunky.luau`.** Copy that one file into the project (e.g. `ReplicatedStorage/UI/Chunky`) and compose screens from its builders: `window` (flat outlined header + bare currency + red X), `tabs` (active gold + notch), `grid` + `itemCard` (rarity chip, render well showing the real 3D item via `model =` / `setModel`, state button), `viewport` (spinning 3D model view), `button` / `cta` / `iconButton` (flat fill + two-line border + press squash), `badge` (red notification dot), `stat` (big italic HUD number), `toggle`, `currencyPill`, `banner`, `progressBar`, `levelBadge`, `text` (stroked display type).
- **Do not hand-roll a Kit/Theme, and do not tune colours in screens.** If the game needs its own palette, call `Chunky.configure({...})` once. If a project already has its own kit, port the Chunky construction rules into it (flat fill + same-hue dark outline + light inner line + small corners + white Montserrat Black in a fat black stroke); never add gloss bands or highlight shapes.
- **Start from `examples/chunky_shop_demo.luau`** for any lobby/shop screen; it rebuilds the reference layout (left column, window filling the gap, right icon rail).
- Style spec, tokens, layout recipe, the Studio paste-preview recipe and the **screenshot self-check**: `references/house-style-chunky.md`. Read it before building.

## Step 0 - discover the environment

| Look for | How | If missing |
|---|---|---|
| Roblox Studio MCP | a `list_roblox_studios` tool; then `get_studio_state` | Static mode: `scripts/static_scan.py` on source files only. State plainly that nothing was rendered. |
| Screenshots | a `screen_capture` tool | Use measurements only; claim no visual inspection. |
| Input simulation | `user_mouse_input` / `user_keyboard_input` | Skip press probes and rapid-input tests; list them as not validated. |
| Project workflow | `default.project.json` (Rojo), `src/`, a UI framework in Packages, an existing theme/tokens module | Build through whatever the project already uses; don't introduce a new architecture. |
| Python + Pillow | `python --version`, `python -c "import PIL"` | Reports still work; screenshot annotation falls back to the in-engine overlay. |
| Visual references | ask for game screenshots or links | Use the default kit with its documented style checks. |
| Sibling skills | `roblox-game-feel`, `roblox-level-design`, `roblox-economy`, `roblox-performance`, `roblox-qa`, `roblox-analytics` | Work alone. See "Working with other skills". |

Studio MCP specifics, the bootstrap snippets and every measured platform fact are in `references/tooling.md`. **Read it before the first Studio call.**

## Modes

Pick the mode from the request; say which one you are in.

| Mode | Changes the game? | Output |
|---|---|---|
| **Research** | no | `game_ui_profile.json` (genre, audience, HUD tiers, references with the principle taken from each) |
| **Design** | no | design system JSON + layout spec per screen + interaction spec |
| **Build** | yes, needs authorisation | implemented UI using the project's workflow and the token system |
| **Audit** | no (see note) | findings JSON, annotated screenshots, scored report |
| **Polish** | yes, needs authorisation | motion, feedback, consistency fixes; before/after comparison |
| **Validate** | no | device matrix + game-state checklist results |

Note: a runtime (Play-mode) audit places one temporary ModuleScript in ReplicatedStorage so the client can load the toolkit, and removes it afterwards. Tell the user; if they forbid any edit, audit in Edit mode only and report the reduced coverage.

## The workflow

Do not skip steps; a later step depends on the artefact from the earlier one.

1. **Inspect** the current game and UI. Edit mode: `run_audit.run()` + a screenshot. If the UI is built at runtime (StarterGui nearly empty), go to Play mode.
2. **Understand gameplay.** What does the player do every 30 seconds? Sort every displayable item into the five HUD tiers (`references/game-hud-design.md`). Write it into the profile.
3. **Visual direction = house style** (`references/house-style-chunky.md`) unless the founder asks for another. Only then research references from project references and record what you actually saw.
4. **Re-skin, don't redesign.** Pick the header variant, panel tint and accent colours that fit the game's world and write them as one `Chunky.configure({...})` call. No HTML mockup is needed for the look; a layout sketch per screen is enough.
5. **Tokens** live in `Chunky.Style`. (`scripts/design_system.py` themes are for the older token components and for audits; use them only when the founder chose a non-chunky direction.)
6. **Lay out each screen** for a 667x375 landscape phone first: zones, anchors, what is contextual. Then tablet/desktop/console differences as separate layouts where needed, not a scaled copy.
7. **Implement** (authorised only) with `components/chunky/Chunky.luau` builders, starting from `examples/chunky_shop_demo.luau` where it fits. No literal colours or sizes in screens.
8. **Render.** Take real screenshots on at least a small phone and a desktop size. If Studio has no running UI yet, preview in Edit mode with the paste recipe in `references/house-style-chunky.md` (the MCP blocks the local bridge), into StarterGui, then delete it; never save the place.
9. **Audit.** `device_matrix.run()` in Edit mode, then `run_audit.run()` on the client in Play mode on a phone.
10. **Screenshot self-check.** Read the target image and your screenshot side by side and answer the 11-line checklist in `references/house-style-chunky.md`. Any "no" is a defect: fix and re-shoot before reporting. Then judge hierarchy and clutter with `references/ui-scoring-rubric.md`.
11. **List issues**: measured findings + your judgments, prioritised.
12. **Fix** what you are authorised to fix.
13. **Re-render and compare** (`screenshot_comparison.py compare`); re-run the audits. Repeat 11-13 until the agreed standard is met.
14. **Validate states and interaction** (`state_audit`), including empty/full/insufficient/failed states and rapid input.
15. **Report** what was done, what was measured, and what remains unverified.

## Command cheat-sheet

```bash
python scripts/bridge.py                      # 1. local bridge (leave running); writes to ./.nrui-out/
```
```lua
-- 2. Edit datamodel, once per Studio session: load the toolkit (no paste needed)
return loadstring(game:GetService("HttpService"):GetAsync("http://127.0.0.1:8765/bundle.luau?only=audits", true))()

-- 3. audit what is on screen; results also saved to disk through the bridge
local NRUI = _G.NRUI
local r = NRUI.run_audit.run({ config = { genre = "simulator" } })
NRUI.run_audit.send("hud_edit.json")
return NRUI.run_audit.brief(r, 25)

-- 4. every device at once (Edit mode)
local m = _G.NRUI.device_matrix.run({ portrait = false })
_G.NRUI.run_audit.send("matrix.json", m)
return _G.NRUI.device_matrix.brief(m, 25)

-- 5. draw findings on the live UI, screenshot, then clear
return _G.NRUI.annotate.show(_G.NRUI.run_audit.last.findings, { zones = _G.NRUI.run_audit.last.audits.safe_area.zones })
return _G.NRUI.annotate.clear()
```
```bash
python scripts/screenshot_comparison.py annotate shot.png --results .nrui-out/hud_edit.json -o shot.annotated.png
python scripts/contrast_audit.py measure .nrui-out/hud_edit.json --screenshot shot.png
python scripts/generate_report.py --results .nrui-out/matrix.json .nrui-out/hud_play.json --genre simulator \
    --judgments judgments.json --screenshot "Phone=shot.annotated.png" -o reports/audit.md
```

Play-mode audit, press probes, state capture, the no-bridge fallback and where screenshots land on disk: `references/tooling.md`.

## What to load, when

| Task | Reference |
|---|---|
| **Any Build/Polish: the default look, tokens, self-check** | `references/house-style-chunky.md` |
| First Studio call; any tooling question | `references/tooling.md` |
| Interpreting or tuning a finding | `references/audit-rules.md` |
| Scoring and the reviewer-judgment questions | `references/ui-scoring-rubric.md` |
| Layout objects, insets, ScreenGui settings | `references/roblox-ui-fundamentals.md` |
| Phone layouts, touch targets, thumb zones | `references/mobile-first-design.md` |
| Deciding what goes on the HUD | `references/game-hud-design.md` |
| Hierarchy, colour, type; the AI-UI anti-patterns | `references/visual-design-principles.md` |
| Genre: simulator / collection / tycoon | `references/simulator-ui.md`, `references/genre-patterns.md` |
| Genre: shooter / battlegrounds / racing | `references/competitive-ui.md`, `references/genre-patterns.md` |
| Genre: RPG / adventure | `references/rpg-ui.md` |
| Shops, gamepasses, products, random items | `references/shop-and-monetization.md` |
| First-session flow, tutorials | `references/onboarding-design.md` |
| Animation, feedback, reduced motion | `references/motion-design.md` |
| Contrast, text size, colour-only, gamepad | `references/accessibility.md` |
| Using or extending the components | `references/components.md` |
| Where a fact came from | `references/sources.md` |

Load only what the task needs. Grep the reference for the term you need before reading it whole.

## Quality bar (check before calling UI done)

- The house-style screenshot self-check passes on every screen (`references/house-style-chunky.md`), compared against the target image.
- Seen rendered on a small phone and on desktop; screenshots attached.
- Measured fit at every size in the fit matrix (smallest phone 568x320 included): nothing clipped, below the fold of a
  fixed-height page, truncated or overlapping, AND the primary content (product art, the button that matters) still
  shows at a useful size. Overflow is fixed before reporting, never listed as open.
- Zero `error` findings in the device matrix and in a Play-mode phone audit, or each one explained.
- Nothing interactive under Roblox's top bar, jump button or thumbstick zone; nothing outside the device safe area.
- Touch targets >= 44 px with >= 8 px gaps; text >= 14 px on phones; contrast passes or is protected by an outline, confirmed on a screenshot for text over the world.
- One type scale, one palette, one radius scale, one icon style: all from tokens.
- HUD shows only tiers 1-2 permanently; the centre of the screen is clear during play.
- Every action that matters gives feedback within 100 ms and never blocks input; reduced motion respected.
- Purchase surfaces state contents, price (fetched, not hard-coded), permanence, ownership and odds.
- Empty, full, insufficient, failed, locked and loading states exist and were captured.
- The report lists what was not verified.

## Working with other skills

Use them when present; never require them. Do not duplicate their job.

| Skill | Hand over | Keep here |
|---|---|---|
| `roblox-game-feel` | combat/camera/hit feedback tuning, input latency | UI-layer motion presets, button/reward feedback |
| `roblox-level-design` | sightlines, navigation, where world prompts and markers sit | how markers, minimaps and objective UI look and read |
| `roblox-economy` | prices, pacing, what to sell | how offers are presented and disclosed |
| `roblox-performance` | whole-game profiling, MicroProfiler work | UI instance counts, per-frame UI updates, virtualisation |
| `roblox-qa` | regression suites, test plans | UI audit JSON and state captures as inputs |
| `roblox-analytics` | funnels, conversion, retention measurement | which UI moments are worth instrumenting |

This skill's scores are heuristics for comparing iterations. Claims about retention or revenue belong to analytics, with data.

## Limits to state in every report

Automated checks cannot judge beauty, hierarchy or genre fit; they cannot establish accessibility compliance; Edit-mode audits miss runtime UI and the top-bar inset; Studio performance samples are not device measurements; device simulation is not a real device. Full list: `references/tooling.md#limitations`.
