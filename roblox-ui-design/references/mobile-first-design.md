# Mobile-first responsive design

Load this when you are laying out an interface that must work on phones, tablets, desktop and console,
choosing layout objects, setting ScreenGui insets, or fixing a layout that breaks at some screen size.

Tags: `[official]` Roblox / W3C / Apple docs, `[measured]` measured in Studio for this skill,
`[convention]` common practice, `[unverified]` not confirmed.

## Principle

Design the phone layout first, at about 667 x 375 and 844 x 390 landscape, then decide what the extra
space on tablet and desktop is for. Shrinking a desktop layout with one `UIScale` gives small text,
small targets and controls under the thumbstick; it is a scaled desktop UI, not a mobile design.

## Reserved zones on a touch device

| Zone | Size | Source |
|---|---|---|
| Top bar | 58 px tall; Roblox menu hit area 44 x 44 at screen (16, 12); adjacent buttons 36 x 36 | `[measured]` in Studio play mode. Roblox documents no pixel height `[unverified]`; read `GuiService:GetGuiInset()` / `GuiService.TopbarInset` rather than hardcoding |
| Thumbstick capture | Left 40% of width, lower two-thirds of height (landscape). Portrait: full width, bottom 40% | PlayerModule source, archived repo; current engine may differ `[unverified]` |
| Jump button | 70 px when the short screen axis is 500 px or less, otherwise 120 px; right edge about 1.5x its size from the right edge; 20 px above the bottom on phones | Same source `[unverified]` |
| Device cutouts | Notch side and home indicator; varies per device | Handled by `ScreenInsets` `[official]` |

Roblox's own guidance: default touch controls occupy the bottom-left and bottom-right corners; keep
important information and buttons out of them `[official]`. In play mode, measure the real control
rectangles from the running client instead of trusting this table.

## ScreenGui inset settings

| `ScreenInsets` | Content area | Use for |
|---|---|---|
| `CoreUISafeInsets` (default) | Clear of cutouts and Roblox top-bar controls | Anything interactive or important `[official]` |
| `DeviceSafeInsets` | Clear of cutouts only | HUD that may use the top-bar row but must avoid the notch |
| `TopbarSafeInsets` | The free strip inside the top bar; resizes with Roblox's controls | Custom top-bar buttons; pair with `GuiService.TopbarInset` `[official]` |
| `None` | Whole screen | Backgrounds, vignettes, full-screen fades only `[official]` |

- `ClipToDeviceSafeArea` (default true) clips descendants to the safe area; ignored when insets are `None` `[official]`.
- `SafeAreaCompatibility = FullscreenExtension` stretches full-area backgrounds to the screen edge; Roblox
  suggests `ScreenInsets` for new work `[official]`.
- Setting `IgnoreGuiInset = true` while insets are `CoreUISafeInsets` switches them to `DeviceSafeInsets` `[official]`.
- Common split: one `None` ScreenGui for backdrops, one `CoreUISafeInsets` ScreenGui for controls.

## Scale, offset and the layout objects

Rule of thumb: position with Scale plus a small Offset margin; size touch controls in Offset (pixels are
points on phones, so 44 stays tappable); size large panels in Scale with constraints.

| Object | Use it for | Trap |
|---|---|---|
| Scale / Offset (`UDim2`) | Scale for regions, Offset for controls and margins | Pure Scale buttons shrink below tappable size on phones; pure Offset panels overflow small screens |
| `AnchorPoint` | Pinning to the edge or corner the element belongs to | Leaving (0, 0) on a right- or bottom-aligned element pushes it off-screen when the viewport narrows |
| `UIScale` | Stepping a whole panel up or down per device class; press animations | One global scale for the entire UI; scaling below 1 makes text and targets too small |
| `UIAspectRatioConstraint` | Icons, cards, square buttons, images that must not distort | It shrinks the element to fit, which can drop a button under the touch minimum. Check the result |
| `UISizeConstraint` | Min size for touch targets, max size for panels on ultrawide | Overrides a layout's control of the object's size `[official]`; a large `MinSize` overflows tiny screens |
| `UITextSizeConstraint` | Bounding `TextScaled` text | `MinTextSize` under 9 is discouraged `[official]`; it overrides the user's preferred text size |
| `UIListLayout` | Rows, columns, button rails, toasts | Without `Wraps` or a scroll container a horizontal list overflows narrow screens. Flex has a slight cost `[official]` |
| `UIGridLayout` | Inventory and shop grids | Fixed cell Offset gives a different column count per device (usually what you want); Scale cells distort unless paired with an aspect constraint |
| `UIPadding` | Inner margins, safe gutters | Scale padding grows on big screens; prefer Offset from the spacing scale |
| `AutomaticSize` | Labels and containers that hug content; localisation | Do not combine with `TextScaled` `[official]`; give it a max via `UISizeConstraint` |
| `ScrollingFrame` | Any list that can exceed its box | Set `AutomaticCanvasSize` (or compute `CanvasSize`); otherwise content beyond the canvas is unreachable. Keep scroll direction single-axis on touch |
| `UIFlexItem` | Letting one child of a list take the remaining space | `FlexMode` `Fill`/`Grow`/`Shrink` `[official]`; test at the smallest width |
| `UIPageLayout` | Swipeable pages, onboarding carousels | Needs explicit gamepad and button navigation too |

```lua
-- A side button that stays tappable on every device
button.Size = UDim2.fromOffset(64, 64)
button.AnchorPoint = Vector2.new(0, 0.5)
button.Position = UDim2.new(0, 12, 0.5, 0)
local min = Instance.new("UISizeConstraint")
min.MinSize = Vector2.new(44, 44)
min.Parent = button
```

## Touch targets

| Guideline | Minimum | Tag |
|---|---|---|
| Apple HIG | 44 x 44 pt hit region | `[official]` |
| Material | 48 x 48 dp | `[official]`; the 8 dp spacing figure is `[unverified]` |
| WCAG 2.2 SC 2.5.8 (AA) | 24 x 24 CSS px, with a spacing exception | `[official]` |
| WCAG 2.2 SC 2.5.5 (AAA) | 44 x 44 CSS px | `[official]` |
| Roblox | No published minimum `[unverified]`; its own jump button is 70 px on phones | |

This skill's defaults (configurable): warn under 44 px, error under 32 px, warn when two targets are less
than 8 px apart. The hit area may be larger than the visible art: wrap a small icon in a transparent
44 px button. Gameplay action buttons used under time pressure should be 64 px or more `[convention]`.

## Thumb reach (landscape phone, two-thumb grip)

- Easiest: arcs around the bottom-left and bottom-right corners. Put repeated actions there, outside
  the native control zones.
- Comfortable: left and right edges up to mid-height. Good for button rails.
- Hard: top-centre and the middle of the screen. Use for display-only information.
- Controls near the thumbs' resting position are easier to reach `[official]`.

## Device classes and switching layouts

Use different layouts where a rescale is not enough: a 2x4 ability cluster on touch versus a hotbar with
key labels on desktop; a full-screen shop on phone versus a centred panel on desktop.

```lua
local GuiService = game:GetService("GuiService")
local UserInputService = game:GetService("UserInputService")

local function layoutClass()
	local size = GuiService.ViewportDisplaySize      -- Small / Medium / Large  [official]
	local input = UserInputService.PreferredInput    -- Touch / KeyboardAndMouse / Gamepad
	if input == Enum.PreferredInput.Touch then
		return size == Enum.DisplaySize.Small and "phone" or "tablet"
	end
	return size == Enum.DisplaySize.Large and "tv" or "desktop"
end
UserInputService:GetPropertyChangedSignal("PreferredInput"):Connect(applyLayout)
```

`ViewportDisplaySize` replaces the deprecated `IsTenFootInterface()` `[official]`. Re-apply on input
change and on viewport size change (rotation, window resize).

| Class | What changes |
|---|---|
| Small phone (short axis under about 400 px) | Fewest HUD items; panels go full-screen; one column of text |
| Large phone | Same structure, slightly more breathing room |
| Tablet | Do not just enlarge: 120 px native controls; hands rest at the lower sides, the centre is far away. Keep controls at the edges, cap panel width |
| Desktop | Hover states, key hints on buttons, denser lists are acceptable |
| Ultrawide | Cap HUD spread with a centred max-width container so corner elements are not at the far edges |
| Console / TV | Larger text (see `accessibility.md`), full gamepad navigation, keep key elements inside the TV-safe area `[official]`; 5% margins are a common allowance `[convention]`. No top bar on Xbox `[unverified]` |

## Portrait

Only support it if the game does (`StarterGui.ScreenOrientation`: `Sensor` allows both; `LandscapeSensor`
is landscape only `[official]`). In portrait the thumbstick zone becomes the bottom 40% across the full
width, so the HUD moves to the top half and side rails become a bottom tab bar above the controls.
Listen to `PlayerGui.CurrentScreenOrientation` and rebuild; a rotated landscape layout never works.

## Verify

Render and audit at 667 x 375, 844 x 390, a tablet (about 1180 x 820), 1280 x 720, 1920 x 1080 and an
ultrawide size, in the running client with touch controls visible. Run the layout, safe-area and touch
audits at each size and look at the screenshots. State which sizes were actually tested.
