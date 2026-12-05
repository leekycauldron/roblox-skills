# Tooling: running the toolkit in Roblox Studio

Load this before the first Studio call. It covers how the scripts get into Studio, which datamodel to use for what, the exact recipes, and what was measured about the platform while building this skill.

## Contents
- Architecture in one minute
- Studio MCP tools this skill uses
- Recipe A: Edit-mode audit (fast, StarterGui)
- Recipe B: device matrix
- Recipe C: Play-mode audit on the client (source of truth)
- Recipe D: annotated screenshots and before/after
- Recipe E: press probe and game-state capture
- Recipe F: no Studio at all (static scan)
- Recipe G: no bridge (paste fallback)
- Platform facts measured in Studio
- Limitations

## Architecture in one minute

```
scripts/*.luau  --make_bundle-->  one Luau chunk  --bridge (HTTP 127.0.0.1)-->  Studio Edit datamodel (_G.NRUI)
                                                  --install()-->  ReplicatedStorage._NRUI_Toolkit --require--> Play client
Studio results  --run_audit.send() (Edit only)-->  ./.nrui-out/*.json  -->  Python: annotate / contrast / report
```

- `ui_inspector` walks the live GUI tree and builds a snapshot (rects in **screen pixels**).
- Each `*_audit` is a pure function over that snapshot returning findings. `run_audit` runs them all.
- Python tools read the saved JSON and real screenshots.
- The bridge exists because Studio cannot read local files and re-sending a 150 KB bundle in every tool call is wasteful. It binds to 127.0.0.1 only, serves only `.luau`/`.json` under the skill folder and writes only under `--out`.

Start the bridge from the folder where you want output (`.nrui-out/` is created there):

```bash
python <skill>/scripts/bridge.py            # options: --port 8765 --out <dir>
```

## Studio MCP tools this skill uses

Discover them; names can differ between MCP servers. With Roblox's built-in Studio MCP server:

| Tool | Used for |
|---|---|
| `list_roblox_studios` | get the `studio_id` every other call needs; confirm with the user which place before editing |
| `get_studio_state` | Edit vs Play, and which datamodels are available |
| `execute_luau` (`datamodel_type` = Edit / Client / Server) | everything in this file |
| `screen_capture` | real screenshots (includes PlayerGui / StarterGui; **does not include CoreGui**, so Roblox's top bar is not in the picture) |
| `start_stop_play` | enter/leave Play. The Edit datamodel is unavailable while playing |
| `user_mouse_input`, `user_keyboard_input` | press probes, rapid-input tests, opening menus |
| `get_console_output` | runtime errors after interacting |
| `script_read` / `script_grep` / `multi_edit` | reading and (when authorised) editing scripts in the place |
| `get_roblox_skill` | Roblox's own skills; `rbx-device-simulator-lua` documents `StudioDeviceSimulatorService` |

What each datamodel can do (verified):

| | Edit | Play - Client | Play - Server |
|---|---|---|---|
| HTTP to the bridge | yes | no ("can only be executed by game server") | no ("Assistant HTTP permissions are not configured") |
| `loadstring` | yes | no | no |
| `_G` persists between calls | yes | yes | - |
| Sees | StarterGui | PlayerGui, CoreGui, TouchGui | server instances |
| Device simulator setters | yes | yes | blocked |

So: load from the bridge in Edit; for Play, install the module in Edit first and `require` it on the client; return results from the call (`brief` / `json`) because the client cannot post to the bridge.

## Recipe A: Edit-mode audit

```lua
-- once per Studio session
return loadstring(game:GetService("HttpService"):GetAsync("http://127.0.0.1:8765/bundle.luau?only=audits", true))()
```
```lua
local NRUI = _G.NRUI
local r = NRUI.run_audit.run({
    root = nil,                      -- nil = all of StarterGui; or an Instance / "StarterGui.HUD"
    label = "hud",
    config = { genre = "simulator", touch = { assumeTouch = true } },   -- any threshold in nrui_core.defaults
    audits = nil,                    -- nil = all; or { "layout", "touch" }
})
NRUI.run_audit.send("hud_edit.json")           -- full results -> .nrui-out/hud_edit.json
return NRUI.run_audit.brief(r, 25)             -- compact summary for the tool result
```

- `NRUI.run_audit.page(26, 60)` returns more findings in full.
- `NRUI.ui_inspector.outline(NRUI.run_audit.lastSnapshot, 150)` gives a readable tree with rects.
- `NRUI.run_audit.sendSnapshot("hud_snapshot.json")` saves the whole machine-readable hierarchy.
- Drop `?only=audits` to also load the components and themes (needed for Build mode previews).
- Mark intent with attributes on instances: `NRUIIgnore`, `NRUIAllowOverlap`, `NRUIModal`, `NRUIDecorative`, `NRUIPrimary` (all boolean, inherited by descendants). Setting attributes is an edit: only with authorisation.

## Recipe B: device matrix

```lua
local m = _G.NRUI.device_matrix.run({
    portrait = false,                -- true adds portrait for phones and tablets
    devices = nil,                   -- nil = default set; or { "iPhone 13", { w = 2560, h = 1080, label = "Ultrawide" } }
    config = { genre = "simulator" },
})
_G.NRUI.run_audit.send("matrix.json", m)
return _G.NRUI.device_matrix.brief(m, 30)
```

Default set: iPhone 7 (667x375), iPhone 13 (844x390), Samsung Galaxy A06 (800x360), iPad 10th Generation (1180x820), HD 720, HD 1080, and a temporary 2560x1080 ultrawide. It merges findings per (rule, path) with the devices they occur on, adds cross-device checks (`layout.aspect_distortion`, `layout.missing_on_device`), removes its temporary device and restores the previous one. About 0.6 s per device.

Check `StarterGui.ScreenOrientation` first: do not report portrait problems for a landscape-only game. `_G.NRUI.device_matrix.list()` shows the simulator's devices.

For screenshots per device, switch one device at a time and capture:

```lua
local svc = game:GetService("StudioDeviceSimulatorService")
for _, id in svc:GetDeviceListAsync() do
    if svc:GetDeviceInfoAsync(id).Name == "iPhone 7" then svc:SetDeviceAsync(id) end
end
task.wait(0.3)
return tostring(workspace.CurrentCamera.ViewportSize)
-- screen_capture now; afterwards: svc:StopSimulationAsync()
```

## Recipe C: Play-mode audit on the client

Edit-mode numbers are a fast first pass. The source of truth is the running client on a phone device, because that is where runtime-built UI, the 58 px top-bar inset and Roblox's real touch controls exist.

1. Edit: set the device (snippet above), then `return _G.NRUI.run_audit.install()` - creates `ReplicatedStorage._NRUI_Toolkit` (tell the user; this is the one temporary edit).
2. `start_stop_play` (start). Wait for the game to load; drive it to the state you want.
3. Client datamodel:
   ```lua
   local NRUI = require(game.ReplicatedStorage._NRUI_Toolkit)
   local r = NRUI.run_audit.run({ label = "hud-play-iphone13", config = { genre = "simulator" } })   -- samples performance for 3 s
   return NRUI.run_audit.brief(r, 30)
   ```
   To keep the full results, `return NRUI.run_audit.json(r)` and write the returned string to `.nrui-out/<name>.json` yourself (the client cannot reach the bridge). `brief` is usually enough; page with `NRUI.run_audit.page`.
4. `screen_capture`; optionally annotate (Recipe D).
5. `start_stop_play` (stop). Edit: `return _G.NRUI.run_audit.uninstall()` and stop the device simulation.

In Play the snapshot's `meta.native` holds Roblox's controls **measured** from CoreGui (`TopBarApp`) and `PlayerGui.TouchGui`; safe-area findings then say `basis = measured`.

## Recipe D: annotated screenshots and before/after

In-engine (works with any agent that can take a screenshot):

```lua
local NRUI = _G.NRUI   -- or the required module on the client
local r = NRUI.run_audit.last
return NRUI.annotate.show(r.findings, { zones = r.audits.safe_area.zones, max = 20 })   -- returns the numbered legend
-- screen_capture
return NRUI.annotate.clear()
```

The overlay lives in PlayerGui (Play) or StarterGui (Edit, `Archivable = false`) because the screenshot tool does not capture CoreGui. Always clear it.

On disk (needs the screenshot as a file):

```bash
python scripts/screenshot_comparison.py annotate shot.png --results .nrui-out/hud_edit.json -o out/hud.annotated.png
python scripts/screenshot_comparison.py compare before.png after.png -o out/compare.png --json out/compare.json
python scripts/screenshot_comparison.py sheet "iPhone 7=a.png" "iPad=b.png" "1080p=c.png" -o out/devices.png
python scripts/contrast_audit.py measure .nrui-out/hud_edit.json --screenshot shot.png -o out/contrast.json
```

Where the screenshot file is depends on the agent harness. In Claude Code the `screen_capture` result names a saved image path (under the session's `tool-results` folder); use that path. If your harness returns the image inline with no file, use the in-engine overlay and say that Python annotation was not possible.

Captures are scaled to the Studio viewport widget (an 843x388 phone screen may arrive as 605x279). The Python tools scale findings by `image width / audited viewport width`. For pixel-accurate contrast measurement set `svc:SetScalingModeAsync(Enum.DeviceSimulatorScalingMode.ActualResolution)` first (it persists; set it back to `FitToWindow`).

The screenshot used with a results file must be the **same device and state** the audit ran on. A before/after pair must share camera and game state or the diff measures the 3D scene, not the UI.

## Recipe E: press probe and game-state capture

Does a control react? (Play, client)

```lua
return require(game.ReplicatedStorage._NRUI_Toolkit).state_audit.watchStart("Players.LocalPlayer.PlayerGui.HUD.Shop")
```
Then `user_mouse_input` (`moveTo` the instance path, wait 150 ms, `mouseButtonClick`), then:
```lua
return require(game.ReplicatedStorage._NRUI_Toolkit).state_audit.watchStop()
-- { reacted = true/false, firstChangeAfter = s, animationSeconds = s, changes = { ... } }
```
`reacted = false` is a measured "no visual feedback" (or the click missed: check the screenshot).

Rapid input: send 8-10 clicks 50 ms apart on a purchase/claim button while watching, then read `get_console_output` and capture the state. Look for duplicated toasts, double charges in the UI, stuck loading states.

Game states: drive the game into each state (the profile's `states[].howToReach`), then

```lua
local S = require(game.ReplicatedStorage._NRUI_Toolkit).state_audit
return S.capture("insufficient-currency")       -- audit + diff vs the previous capture (appeared / disappeared / new findings)
-- … later
return S.checklist({ "first-join", "empty-inventory", "insufficient-currency", "purchase-failed" })
```

Save `S.checklist()` output as JSON for `generate_report.py --states`. A state counts as validated only if it was reached in a running game and captured. States you could not reach are listed as not validated; do not infer them from code.

## Recipe F: no Studio (static scan)

```bash
python scripts/static_scan.py src/ --tokens design/game.design_system.json -o .nrui-out/static.json
python scripts/generate_report.py --results .nrui-out/static.json -o reports/static.md
```
Finds per-frame GUI writes, polling loops, tweens/remotes/instances created per frame, unreleased connections, hard-coded colours and sizes, `PromptProductPurchaseFinished` misuse, hard-coded prices. All `heuristic`. Layout, overlap, safe areas, touch targets, contrast and composition are **not** checked; the output's `notRun` says so and the report must repeat it.

With Studio but a Studio-only project, dump sources first (Edit): `return _G.NRUI.run_audit.dumpSources()` then scan `.nrui-out/sources.json`.

## Recipe G: no bridge

`python scripts/make_bundle.py --only audits` writes `dist/nrui_bundle.luau`. Pass its full text as the `code` of one `execute_luau` call (Edit or Client); it sets `_G.NRUI`. It is ~150 KB, so do this once per datamodel, and prefer the bridge. `run_audit.send` is unavailable; return `brief` / `json` instead.

## Platform facts measured in Studio

Measured in this skill's test place (Studio build of November 2026). Re-measure if behaviour looks different; never hardcode these in game code.

- `AbsolutePosition` is relative to the **CoreUISafeInsets origin**, not the screen. In Play the top-bar inset is 58 px (`GuiService:GetGuiInset()` = 0,58), so `screenshot_y = AbsolutePosition.Y + 58`. The inspector converts everything to screen pixels using `GuiService:GetInsetArea(Enum.ScreenInsets.None)`.
- On notched devices `Camera.ViewportSize` is the **safe-area size**, not the screen: simulated iPhone 13 reports 749x388 while the screen is 843x388 with 47 px cut-out insets left and right. Use the `None` inset rect for the real screen.
- In Edit mode there is no top-bar inset (`GetGuiInset` = 0,0): a `CoreUISafeInsets` ScreenGui is 58 px taller than it will be in Play. Vertical fit must be confirmed in Play.
- Roblox top bar in Play (desktop viewport, no device): menu button hit area 44x44 at screen (16,12); two unibar buttons 36x36 at (76,16) and (120,16); `GuiService.TopbarInset` = free area starting at x=164, height 58.
- Simulated iPhone 13 in Play: `TouchEnabled = true`; jump button measured 70x70 at screen (701,298), i.e. inside the safe area, right edge 95 px from the safe-area edge, bottom 20 px up (matches PlayerModule's small-screen layout); `DynamicThumbstickFrame` measured 400x320 starting above and left of the visible area (on-screen part roughly x 0-347, y 168-388).
- `screen_capture` returns the full screen scaled to the viewport widget and excludes CoreGui.
- A ScreenGui parented to CoreGui is invisible to `screen_capture`.
- `StudioDeviceSimulatorService`: `SetOrientationAsync` errors unless a phone/tablet device is already active; set the device first.
- `TextBounds.Y` of a single-line label equals its rendered text size exactly (ratio 1.000 for Gotham, Fredoka One, Merriweather, Montserrat, Source Sans Pro, Luckiest Guy and Builder Sans at 20 px), which is how the size of `TextScaled` text is read.
- A full device-matrix pass (11 device/orientation runs, ~20 elements) took 6.5 s.

## Limitations

- **Edit mode** sees StarterGui only: runtime-built UI is missing, the top-bar inset is absent, Roblox's controls are modelled.
- **Device simulation is not a device**: no real thumbs, DPI rendering, GPU or network. Sizes and insets come from Roblox's device presets.
- **Performance samples** are taken in Studio on a development machine. Use them to find per-frame updates and compare before/after, never as device frame rate or memory.
- **Contrast**: exact only for solid text on solid fills. Gradients/translucency are worst-case estimates; text over images or the 3D world needs `contrast_audit.py measure` on a screenshot, and that is one frame.
- **Overlap intent** is inferred from structure (ancestry, containment, scrims). A sibling close button drawn over a panel corner can be reported as layering; mark intended cases `NRUIAllowOverlap`.
- **Text size under `TextScaled`** is estimated from `TextBounds`.
- **Thumb reach** uses a simple distance model from the bottom corners and the preset's pixel density.
- **Not automated**: visual hierarchy, genre fit, icon style consistency, copy quality, sound, whether an animation feels good, gamepad navigation order, localisation expansion, screen readers. These need review of rendered output or play.
- **Accessibility**: these checks do not establish compliance with any standard.
- **Game states**: the tool records and diffs states; reaching them is game-specific.
- **Image assets**: native image sizes and memory are not read; distortion is detected from layout behaviour across devices.
- **BillboardGui / SurfaceGui** are counted but not audited.
