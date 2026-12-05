# Roblox UI fundamentals

Load this when you are about to build, restructure or debug Roblox GUI instances and need the engine
facts: containers, coordinate spaces, draw order, text, input events, styling and performance costs.
For layout objects and device handling load `mobile-first-design.md` instead.

Provenance tags: `[official]` Roblox docs, `[measured]` measured in Studio for this skill,
`[convention]` common practice, `[unverified]` could not be confirmed.

## Containers

| Container | Use for | Notes |
|---|---|---|
| `ScreenGui` in `StarterGui` | HUD, menus | Cloned into `PlayerGui` on spawn. Set `ResetOnSpawn = false` for anything that must survive death (menus, currency, toasts) |
| `ScreenGui` created at runtime | Generated UI | Only exists in `PlayerGui`; a `StarterGui` inspection will not see it. Always inspect the running client too |
| `BillboardGui` | World-anchored labels, prices, health bars | Draws in the 3D scene; can appear over modals unless hidden or the modal's `DisplayOrder` is raised |
| `SurfaceGui` | Screens on parts, vehicle dashboards | Needs `Adornee`/parent part; input works only with `Active` buttons and a nearby camera |
| `CanvasGroup` | Fading or tinting a whole subtree as one unit | Flattens descendants into one texture, only when the ancestor's `ZIndexBehavior` is `Sibling`; always clips; re-renders when its size changes, so use static sizes `[official]` |
| `ViewportFrame` | 3D item previews | No shadows or post-processing; nested GuiObjects unsupported `[official]`. Each one is a separate render: cap the count and do not animate hidden ones |

## Coordinate spaces

- `UDim2.new(xScale, xOffset, yScale, yOffset)`. Scale is a fraction of the parent, Offset is pixels.
- `AnchorPoint` is the point of the element that `Position` places. Anchor to the edge you are pinned to:
  a bottom-right HUD cluster uses `AnchorPoint = Vector2.new(1, 1)`, `Position = UDim2.new(1, -12, 1, -12)`.
  A wrong anchor is the usual cause of an element sliding off-screen on a narrower device.
- `AbsolutePosition` / `AbsoluteSize` are in pixels of the ScreenGui's coordinate space. In play mode the
  origin sits below the top-bar inset for every `ScreenInsets` mode, so a screenshot pixel is
  `AbsolutePosition + GuiService:GetGuiInset()` (inset measured as `0, 58`) `[measured]`. Convert before
  comparing audit rectangles with a screenshot.
- On phones the viewport is in points, not physical pixels (iPhone 13 emulates as 844 x 390) `[measured]`.
  A 44 px button is therefore 44 pt.
- `GuiService:GetGuiInset()` can return `0, 0` on the first frame; wait for a non-zero value before
  caching it `[official: DevForum report]`.

## Draw order and input order

1. `ScreenGui.DisplayOrder` (higher draws on top). Equal values between overlapping ScreenGuis leave the
   order undefined; give every ScreenGui a distinct, documented value.
2. Inside a ScreenGui with `ZIndexBehavior = Sibling` (the default for new ScreenGuis): a child always
   draws above its parent; `ZIndex` only orders siblings.
3. With `ZIndexBehavior = Global` (legacy): `ZIndex` is compared across the whole ScreenGui, so a child
   with a lower `ZIndex` than its parent disappears behind it.

Suggested `DisplayOrder` ladder `[convention]`: world prompts 0, HUD 10, panels/menus 20, modals 30,
toasts 40, tutorial highlight 50, loading/transition 100. Put the numbers in the design tokens.

Input goes to the top-most element with `Active = true` (buttons are active by default). A modal backdrop
must be `Active = true` or taps fall through to the HUD beneath it. Changing `ZIndex` or reparenting
forces a Z-order rebuild for the whole ScreenGui `[official]`; do not do either every frame.

## Buttons and input

- Connect `GuiButton.Activated`. It fires for mouse click, touch tap and gamepad select `[official]`.
  `MouseButton1Click` misses gamepad; `InputBegan` fires on press, before the user has committed.
- `SecondaryActivated` covers right-click and long-press `[official]`.
- `GuiObject.Interactable = false` puts the element in `GuiState.NonInteractable`; `GuiState` reports
  `Idle`, `Hover`, `Press`, `NonInteractable` and is read-only `[official]`. Drive disabled visuals from
  it rather than from a separate flag.
- `AutoButtonColor` only darkens the background. If you turn it off you must supply your own pressed
  feedback.
- Hover does not exist on touch. Anything revealed only on hover (tooltips, prices) needs a tap path.
- Check the active input with `UserInputService.PreferredInput` (`KeyboardAndMouse`, `Gamepad`, `Touch`,
  `MicroGamepad`) and listen for changes; a gamepad connected to a touch device makes gamepad primary
  `[official]`.

```lua
button.Activated:Connect(function()
	if busy then return end          -- guard rapid repeated input
	busy = true
	local ok = requestPurchase:InvokeServer(itemId)   -- server decides, client only asks
	busy = false
end)
```

## Text

- Prefer a fixed `TextSize` with `AutomaticSize` on the label. Roblox recommends avoiding `TextScaled`
  because scaled text can become unreadable; never combine `TextScaled` with `AutomaticSize` on the same
  label `[official]`.
- If you do use `TextScaled`, add a `UITextSizeConstraint` (`MinTextSize` no lower than 9 `[official]`;
  this skill treats under 11 px on a phone as an error) and a `MaxTextSize`.
- Maximum `TextSize` is 100 `[official]`.
- `TextFits` is false when the text does not fit its box; `TextBounds` is the rendered size. Check both
  after layout, on the smallest target device.
- `TextTruncate = AtEnd` hides overflow behind an ellipsis: acceptable for player names, a defect for
  prices and button labels.
- `GuiService.PreferredTextSize` enlarges text for users who ask for it. `TextScaled` text ignores it and
  `UITextSizeConstraint` limits override it; `AutomaticSize` and `TextWrapped` labels grow `[official]`.
- Gotham and Arial were deprecated in favour of Montserrat and Arimo `[official: DevForum]`; whether
  removal completed is `[unverified]`. Use `Font.new` / `FontFace` with a current family.
- `AutoLocalize` controls whether text is collected for translation; turn it off for names and unique
  strings `[official]`. Leave room for longer translations; 30-40% extra width is common practice
  `[convention]`, Roblox publishes no figure `[unverified]`.

## Appearance modifiers

| Object | Purpose | Trap |
|---|---|---|
| `UICorner` | Rounded corners | Cost on text labels with gradients shows up as "Process GuiEffect" `[official]` |
| `UIStroke` | Outline on frames or text (`ApplyStrokeMode`) | Never tween `Thickness` on text: it re-renders glyph sets every frame `[official]`. `BorderStrokePosition` (`Center`/`Inner`/`Outer`) changes the visual size of the element |
| `UIGradient` | Fill gradient, or gradient stroke when parented to a `UIStroke` | Multiplies with the base colour; set the base to white for a pure gradient |
| `UIPadding` | Inner spacing | Scale padding is relative to the parent's size, not the content |

## Styling system

`StyleSheet` holds `StyleRule`s; tokens are attributes on a StyleSheet referenced as `"$TokenName"`;
`StyleLink` attaches one sheet to a ScreenGui tree; `StyleDerive` imports another sheet; `StyleQuery`
gives conditional styles `[official]`. Selectors: `Frame` (class), `.Tag`, `#Name`, `:Hover` (GuiState),
`@Query`, `>` child, `>>` descendant, `::UICorner` for modifier components `[official]`. Built-in queries
include reduced motion and preferred input `[official]`. The Style Editor lives in the Studio UI tab and
generates a `BaseStyleSheet` that should not be edited `[official]`. General-availability status is
`[unverified]`: if the project does not already use it, a plain Luau token module is the safer default.

## Performance facts

- Layout runs for every enabled `LayerCollector`; more elements cost more. Reduce the number of elements
  being resized or moved, including by layouts and tweens `[official]`.
- Hidden is not free. `Visible = false` skips rendering, but scripts, connections and tweens attached to
  hidden UI keep running. Disconnect or pause them when a panel closes.
- Texture memory depends on pixel count: 1024 x 1024 uses four times the memory of 512 x 512; compressing
  or dropping alpha does not reduce it. Use sprite sheets with `ImageRectOffset`/`ImageRectSize`
  `[official]`.
- Preload only what the first screen needs with `ContentProvider:PreloadAsync`; defer unopened panels
  `[official]`.
- `UIListLayout` flex and wrap add a slight cost; use them where they earn it `[official]`.
- Measure with the MicroProfiler (`UpdateUILayouts`, `fillGuiVertices`, `Scene/UI`) and
  `Stats:GetMemoryUsageMbForTag(Enum.DeveloperMemoryTag.Gui)` `[official]`. Studio numbers are not device
  numbers; never report an estimate as a measurement.

## Client and server

The server owns state; the client sends intent and renders what the server confirms. A price, balance or
ownership flag shown in the UI must come from server-replicated data, and a purchase or equip is a
request the server may refuse. Do not fire a remote per frame from UI code; send on change.

## Checklist before calling a build done

- Every ScreenGui has an explicit `DisplayOrder`, `ScreenInsets` and `ResetOnSpawn`.
- No element relies on hover alone; every button uses `Activated`.
- Text uses fixed sizes or constrained scaling, and `TextFits` is true on the smallest device.
- The interface was rendered and looked at, on a phone and a desktop size, in the running client.
