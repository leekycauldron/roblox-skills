# Components

Load this in Build or Polish mode, when you are about to use, extend or replace a component.

The components are plain Luau ModuleScripts with no dependencies: `Instance.new`, TweenService, tokens. Each file's header comment is its API reference; read the header of the one you need rather than this whole file.

## Chunky kit first

For the house look (chunky cartoon simulator) use `components/chunky/Chunky.luau`: one dependency-free ModuleScript with
`screen, text, button, cta, iconButton, closeButton, coin, currencyPill, header, window, tabs, rarityChip, checkBadge,
itemCard, grid, banner, progressBar, levelBadge`. Spec and self-check: `references/house-style-chunky.md`. The token
components below are flatter and remain for non-chunky directions, audits and behaviours (purchase flow, toasts,
dialogs); when you use one next to Chunky, restyle it with Chunky's gradient + gloss + lip + stroke rules.

## Use them or not?

1. **The project already has a UI framework or kit** (Fusion, React-lua, Vide, Roact, an in-house kit): keep it. Take the *token values* (`design_system.json` -> the project's theme module) and the *behaviour* from these components (states, sizes, feedback, disclosure rules) and implement them in the project's idiom. Do not introduce a second UI architecture.
2. **The project has loose UI scripts and no kit**: vendor `components/` and build new screens from it; migrate old screens only when you touch them.
3. **New project**: vendor `components/` whole.

Licences of the common libraries, if the project wants one: Fusion, react-lua, Vide, spr, Otter are MIT; Roact (archived) and Rodux are Apache-2.0; TopbarPlus uses a custom credit licence that must be read before bundling; UI Labs is GPL-3.0 and Hoarcekat MPL-2.0 (dev-time storybooks). Nothing third-party is bundled in this skill.

## Vendoring

Copy the `components/` folder into the client-visible part of the project, e.g. with Rojo:

```
src/ReplicatedStorage/NRUI/        <- contents of components/
    core/  buttons/  navigation/  panels/  hud/  inventory/  shops/  notifications/  feedback/  themes/
```

```lua
local NRUI = game:GetService("ReplicatedStorage").NRUI
local Tokens = require(NRUI.core.Tokens)
local Button = require(NRUI.buttons.Button)

Tokens.register("game", require(NRUI.themes.Simulator))   -- or your generated theme
Tokens.use("game")
Button.new({ text = "PLAY", variant = "primary", parent = someFrame, onActivated = play })
```

Modules find each other **by name** anywhere under the folder that contains `core/` (`script.Parent.Parent:FindFirstChild(name, true)`), so the folder can be renamed or moved but module names must stay unique. The folder layout was verified in Studio by installing every file as a ModuleScript and building `examples/simulator_hud.luau` at runtime from a LocalScript (`tests/studio/install_components.luau`).

For a quick preview without vendoring, load the full bundle in Edit mode (`bundle.luau` without `?only=audits`) and use `_G.NRUI.Button` etc.; `tests/studio/component_gallery.luau` renders every component.

## Tokens (the design system at runtime)

`core/Tokens.luau` holds the active theme. `Tokens.color("color.rarity.epic")`, `Tokens.number("space.md")`, `Tokens.font("display")`, `Tokens.textSize("label")`, `Tokens.readableOn(fill)` (picks the text colour that contrasts), `Tokens.onChanged(fn)`. Themes are generated: edit the JSON, then

```bash
python scripts/design_system.py validate design/game.design_system.json
python scripts/design_system.py contrast design/game.design_system.json
python scripts/design_system.py luau design/game.design_system.json -o src/ReplicatedStorage/NRUI/themes/Game.luau
```

Named variants under `"themes"` register as `name/variant` (e.g. `simulator/night`). Components repaint colours on `Tokens.use`; fonts and sizes are read when a component is created, so switch themes before building a screen.

Rule for any code you add: no literal `Color3`, text size, radius, padding or duration outside the tokens (a repo test enforces this for `components/`).

## Shared behaviour

| Concern | Where | What every component gets |
|---|---|---|
| Press / hover / focus / disabled | `Util.bindButton` | `Activated`-based (touch, mouse, gamepad), 0.12 s debounce against double fires, click sound, `Interactable`/`Selectable` toggled together |
| Motion | `core/Motion.luau` | named presets from motion tokens; reduced motion (`GuiService.ReducedMotionEnabled` or `Motion.forceReduced`) turns movement into instant change or a short fade; never tweens stroke thickness |
| Sound | `core/Sound.luau` | roles (`click`, `open`, `success`, `error`, `purchase`, `reward`, `tick`…) mapped to asset ids by the theme; silent until ids are set; no audio ships with the skill |
| Sizes | button/panel tokens | hit areas never below `button.minTouch`, even when the visual is smaller |
| Device | `Util.screenClass`, `Util.inputKind`, `Util.onLayoutChanged` | switch layouts by device class and input type instead of scaling one layout |
| Cleanup | `Util.maid` | every component has `destroy()` that disconnects everything |
| Audit markers | attributes | `NRUIComponent` on interactive roots, `NRUIModal` on panel windows, `NRUIPrimary` on primary gameplay controls |

## Catalogue

Every constructor takes `parent`, and returns a table with `Instance` and `destroy()`.

| Module | Create | Notable methods / options |
|---|---|---|
| `buttons/Button` | `Button.new`, `Button.icon` | variants primary / secondary / success / danger / premium / accent / ghost; sizes sm / md / lg; `setText` `setDisabled` `setLoading` `setSelected` |
| `buttons/Toggle` | `Toggle.new` | `value`, `label`, `onChanged`; knob position and an I/O glyph change with the colour |
| `buttons/Slider` | `Slider.new` | `min` `max` `step` `value`, `onChanged` / `onCommit`, keyboard and D-pad steps |
| `navigation/Tabs` | `Tabs.new` | `select` `setBadge` `getSelected`; selected = fill + underline; scrolls when it overflows |
| `navigation/Dropdown` | `Dropdown.new` | options list overlay, closes on outside tap / B |
| `panels/Panel` | `Panel.new` | scrim + window + header + `Body` (+ `Footer`); `open` `close` `isOpen` `setTitle`; scales down instead of overflowing; B / Escape closes |
| `panels/Dialog` | `Dialog.new` | confirm / cancel, `details` rows (price, permanence), `danger`, `setBusy` |
| `panels/Tooltip` | `Tooltip.attach(target, content)` | hover, long-press or focus; never Active; `Tooltip.hide` |
| `panels/SettingsMenu` | `SettingsMenu.new` | sections of toggle / slider / dropdown / button rows; `SettingsMenu.accessibilityDefaults()` (reduced motion, UI scale, separate volumes) |
| `panels/LoadingScreen` | `LoadingScreen.new` | `setProgress(0..1, label)`, indeterminate mode, rotating tips, `finish()`; no fake progress |
| `panels/ResultScreen` | `ResultScreen.new` | `outcome` victory / defeat / draw, counting stats, rewards, actions usable immediately |
| `hud/CurrencyDisplay` | `CurrencyDisplay.new` | `set(amount)` counts, pops and floats the delta; `chip`; optional `+` button |
| `hud/ProgressBar` | `ProgressBar.new`, `ProgressBar.health` | `set(value, { ghost })`, `setHealth(current, max)` with a low-health marker as well as colour |
| `hud/Cooldown` | `Cooldown.new` | `start(seconds)` `setReady` `setCharges`; one bounded Heartbeat while cooling |
| `hud/QuestTracker` | `QuestTracker.new` | `setProgress` `complete` `setCollapsed` `setQuest(nil)` hides it |
| `hud/Leaderboard` | `Leaderboard.new` | `setRows` reuses rows; local player marked by fill + glyph; empty state |
| `hud/VotePanel` | `VotePanel.new` | `setVotes` `lock(winnerId)`; countdown ticks once a second |
| `hud/AbilityControls` | `AbilityControls.new` | touch: arc around the live jump button; keyboard / gamepad: key-hint hotbar; `startCooldown` `setEnabled` `setCharges` |
| `inventory/ItemCard` | `ItemCard.new`, `ItemCard.character` | rarity border + word, quantity / level / equipped / new badges, locked with reason; `update(item)` |
| `inventory/InventoryGrid` | `InventoryGrid.new` | virtualised (pool = visible rows + 2); `setItems` `refresh` `setCapacity` `scrollTo`; explicit empty state with optional action |
| `shops/ShopCard` | `ShopCard.new` | always shows contents, price or "Loading price…", permanent / consumable, owned; `kind = "random"` requires `odds` or renders unavailable; `setPrice` `setOwned` `setBusy` `setRestricted` |
| `shops/PurchaseFlow` | functions | `fetchPrice` (never hard-coded), `ownsGamePass`, `policy` (paid random item restriction), `prompt`, `softCurrency` with confirmation for large spends, `bind(card, spec)` |
| `notifications/Toasts` | `Toasts.new` | FIFO queue, `maxVisible`, duplicates collapse to "xN", min dwell 2.5 s, `align = "right"` for a feed |
| `notifications/RewardPopup` | `RewardPopup.show` | queued popups, staggered reveal that can be skipped, Claim works from the first frame |
| `feedback/Feedback` | functions | `flyTo`, `damageFlash` (rate-limited), `error`, `success`, `floatText`; all pooled |

Examples that compose them: `examples/simulator_hud.luau`, `examples/competitive_hud.luau`, `examples/rpg_inventory.luau`.

## What was and was not verified

Earlier Studio validation covered all 25 component modules were constructed, exercised and destroyed without error under all three themes (`component_smoke.json`); the controls, HUD and card pages were rendered at 1280x720 and audited; the three genre examples were rendered and audited on a simulated iPhone 13; the simulator HUD was built at runtime in Play from vendored ModuleScripts, audited (0 findings), press-probed and rapid-clicked; InventoryGrid kept 20 cards alive for 60 items.

Constructed but not exercised by a person or by simulated input (treat as untested interaction until you use it in your game): Slider dragging by touch, Dropdown outside-tap and gamepad paths, Tooltip hover / long-press timing, Panel Escape/B closing and gamepad focus restore, Dialog confirm flow, SettingsMenu, LoadingScreen, ResultScreen, VotePanel and RewardPopup as rendered screens, AbilityControls against the live TouchGui in Play, every `PurchaseFlow` call that needs real product ids, and all sound playback. Known limitation: a Dropdown inside a ScrollingFrame is clipped by it (place dropdown rows last or outside the scroller).

## Extending

- New component: copy the header + `use()` shim from `buttons/Button.luau`, build with `Util.text` / `Util.surface` / `Util.bindButton`, return `{ Instance, destroy }`, give the file a unique name.
- New variant or size: add it to the theme JSON and read it by token path; do not branch on theme names in component code.
- After any change: rebuild the gallery page it appears on, screenshot it, and run the audits on it. The audits found several defects in these components during development (truncated rarity labels, a 1.74:1 error notice, low-contrast disabled text); expect them to find yours.
