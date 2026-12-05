# Accessibility for Roblox UI

Load this when you are checking or designing for readability, contrast, text size, colour use, motion
sensitivity, touch size or gamepad navigation, or when writing the accessibility section of an audit.

Tags: `[official]` W3C, Roblox, Apple or Microsoft guidance as reported by this skill's research,
`[convention]` common practice, `[unverified]` not confirmed.

## What automated checks can and cannot say

Automated checks measure rectangles, colours, sizes and settings. They cannot judge whether an icon is
understandable, whether wording is clear, whether a flow can be completed with one hand, or whether a
real player with low vision can play. **Passing these checks does not establish accessibility
compliance.** Report results as "no issues found by these checks" and list what was not tested.

## Contrast

Formula (WCAG) `[official]`:

```
c = channel / 255
linear = c / 12.92                      if c <= 0.04045
       = ((c + 0.055) / 1.055) ^ 2.4    otherwise
L = 0.2126 * R + 0.7152 * G + 0.0722 * B        (linear channels)
ratio = (L_lighter + 0.05) / (L_darker + 0.05)   -- 1 to 21
```

| Criterion | Minimum | Applies to |
|---|---|---|
| WCAG 1.4.3 (AA) | 4.5:1 | Normal text |
| WCAG 1.4.3 (AA) | 3:1 | Large text: 18 pt and up, or 14 pt bold and up (about 24 px and 19 px) |
| WCAG 1.4.6 (AAA) | 7:1, or 4.5:1 for large text | Enhanced |
| WCAG 1.4.11 (AA) | 3:1 | UI component boundaries, states and meaningful graphics |

Roblox's documentation asks for "sufficient contrast" without a number `[official]`; this skill uses the
WCAG AA values as defaults.

### Measured versus estimated

| Situation | Basis to report |
|---|---|
| Opaque text on an opaque solid ancestor | Measured from properties |
| Text on a partially transparent plate over another solid | Computed by blending; report as computed |
| Text on a gradient | Report the worst case across the gradient; estimated |
| Text on an image, or directly over the 3D world | Cannot be known from properties. Estimated at best; measure on screenshots |
| Text with a stroke | The stroke is the effective background at the glyph edge; report both text-on-stroke and stroke-on-background |
| Screenshot sampling | Measured for that frame only; say which screenshot |

Never present an estimated ratio as measured. For HUD text over gameplay, sample screenshots from the
brightest and darkest places in the game, and add a stroke or plate rather than hoping.

`GuiService.PreferredTransparency` (1 by default, 0 means fully opaque) expresses the user's wish for
less see-through UI. Multiply it into background transparency for panels that sit behind text
`[official]`:

```lua
plate.BackgroundTransparency = designTransparency * GuiService.PreferredTransparency
```

## Colour is never the only signal

WCAG 1.4.1: colour must not be the only visual means of conveying information `[official]`; Roblox and
the Game Accessibility Guidelines say the same `[official]`.

| Information | Add |
|---|---|
| Rarity | Tier name, border pattern or gem count |
| Team | Icon shape, label, ally/enemy outline |
| Affordable or not | Lock icon, "Need 50 more", disabled state |
| Positive or negative stat change | Arrow and sign as well as green or red |
| Status (online, ready, selected) | Check mark, text, thicker border |
| Error | Icon and a sentence |

Test by viewing a greyscale copy of the screenshot: every distinction should survive.

## Text size and readability

This skill's defaults for rendered text height (configurable): on phone-sized viewports warn under
14 px and treat under 11 px as an error; on desktop warn under 12 px.

Reference numbers:
- Xbox Accessibility Guideline 101 `[official]`: console at least 26 px at 1080p; PC at least 18 px at
  1080p; mobile 18 px at 100 DPI scaling linearly with density. Players should be able to scale text to
  200%. For blocks over two lines: 80 characters per line or fewer, line spacing 1.5 or more. Offer a
  sans-serif, non-stylised option.
- Roblox: `UITextSizeConstraint.MinTextSize` should not go below 9 `[official]`; avoid `TextScaled` in
  favour of fixed sizes with `AutomaticSize` `[official]`.
- Roblox phone viewports are in points, so these pixel figures are already density-independent.

`GuiService.PreferredTextSize` (`Medium`, `Large`, `Larger`, `Largest`) enlarges text for users who ask.
`TextScaled` text ignores it and `UITextSizeConstraint` limits override it, while `AutomaticSize` and
wrapped labels grow `[official]`. So: build labels that can grow, then test at `Largest` for clipping
and overlap.

Readability beyond size: sentence case for anything longer than a few words; avoid thin weights and
tight tracking over gameplay; simple, clear language `[official: Game Accessibility Guidelines]`; no
text baked into images (it cannot scale or translate).

## Touch targets

| Source | Minimum |
|---|---|
| Apple HIG | 44 x 44 pt `[official]` |
| Material | 48 x 48 dp `[official]` |
| WCAG 2.5.8 (AA) | 24 x 24 CSS px, or adequate spacing `[official]` |
| WCAG 2.5.5 (AAA) | 44 x 44 CSS px `[official]` |
| Roblox | No published figure `[unverified]` |

Skill defaults: warn under 44 px, error under 32 px, warn when neighbours are under 8 px apart. "Make
interactive elements large and well spaced, especially on small or touch screens"
`[official: Game Accessibility Guidelines]`.

## Motion and flashing

- Honour `GuiService.ReducedMotionEnabled`: snap or fade instead of moving `[official]`.
- No more than three flashes in any one second `[official: WCAG 2.3.1]`.
- Motion triggered by interaction can be disabled `[official: WCAG 2.3.3]`; offer settings for screen
  shake and flashes.
- Avoid flickering images and repetitive patterns `[official: Game Accessibility Guidelines]`.

## Gamepad and keyboard

- Every UI area reachable with the same input method as gameplay `[official: Game Accessibility Guidelines]`;
  every action reachable by gamepad, keyboard and touch `[official]`.
- `GuiObject.Selectable`, `NextSelectionUp/Down/Left/Right`, `SelectionOrder`;
  `GuiService.SelectedObject`; `GuiService:Select(container)` selects a visible selectable descendant
  `[official]`. `AddSelectionParent` and related methods are deprecated `[official]`.
- When a menu opens: set the selection to its primary control. When it closes: restore the previous
  selection. Trap selection inside a modal. Provide a back/cancel binding.
- Show a clear focus indicator with 3:1 contrast against its surroundings; do not disable the selection
  image without replacing it.
- Show glyphs for the active input and swap on `UserInputService.PreferredInput` change `[official]`.

```lua
local function openMenu(menu, firstButton)
	previousSelection = GuiService.SelectedObject
	menu.Visible = true
	if UserInputService.PreferredInput == Enum.PreferredInput.Gamepad then
		GuiService.SelectedObject = firstButton
	end
end
```

## Sound and settings

- Do not rely on sound alone for information `[official]`; pair every audio cue with a visual one.
- Separate volume sliders for effects, music and speech `[official]`.
- Save and remember all settings `[official: Game Accessibility Guidelines]`.
- Let players read prompts at their own pace `[official: Game Accessibility Guidelines]`.

## Reporting template

```
Automated checks run: contrast (N measured, M estimated), text size, touch targets, colour-only
heuristic, reduced-motion handling in code.
Devices: <list actually tested>.
Not tested: screen reader behaviour, cognitive load, real-user playtests, <anything skipped>.
Statement: these results do not establish accessibility compliance.
```

## Checklist

- Text contrast meets 4.5:1 (3:1 large) where measurable; estimated cases listed separately.
- HUD text over gameplay has a stroke or plate and was checked on bright and dark screenshots.
- Greyscale screenshot keeps every distinction.
- Text at `PreferredTextSize.Largest` does not clip.
- Reduced motion and preferred transparency are read and applied.
- Full gamepad path through every menu, with visible focus.
- The report says what was not tested.
