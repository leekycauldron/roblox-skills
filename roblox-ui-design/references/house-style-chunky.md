# House style: bold outline simulator

Use this default unless the project specifies another style.

## The traits (what makes it read like the target)

1. **Heavy sans text**: Montserrat Black for buttons, titles, names and labels; Montserrat Heavy *Italic* for big
   numbers (money, speed, height) and the one CTA; Montserrat Bold for small print. Never Fredoka/Gotham/Arial.
2. **White text inside a fat black stroke** (UIStroke `#0E0E14`): 2.5 px labels, 3 buttons, 3.5 titles, 4 hero.
   Every label on a coloured fill is white + black stroke. Big HUD numbers are coloured (bright green money,
   deep purple speed, gold scrap) with the same black stroke and **no panel behind them**.
3. **Flat bright fills.** A button is one saturated colour with only a slight top-to-bottom shift. **No gloss band,
   no glint, no highlight shapes, no bevel lip**: any overlay shape reads as a pasted-on rectangle.
4. **Two-line border**: a thick (3 px) dark outline in the fill's *own* very dark shade (dark green on green, dark
   navy on cyan, maroon on red, brown on orange), then a thin (2 px) light tint of the fill just inside it.
5. **Small, crisp corners**: 3-7 px. Squares and rectangles, not pills (pills only for badges and round controls).
6. **Notification badges**: red circle, dark-red outline, white "!" or count with a black stroke, overhanging the
   top-right corner. Counter badges can use any variant colour (green "2").
7. **Square icon tiles** on the right rail: variant fill + two-line border, one big icon filling ~2/3 of the tile.
8. **Toggles**: dark see-through track with a dark outline; square green knob slides right when on (grey when off);
   white stroked label to the right.
9. **Press feedback**: the button squashes to 0.93 and springs back (no sinking lip).
10. **Windows**: navy body with a near-black outline and a lighter inner line; header is a flat variant-colour bar
    with the same two-line border, white stroked caps title, bare currency (icon + italic number) and a red square X.
    Item cards: rarity rim + inner line, rarity-gradient render well, white stroked name, full-width state button.

## Tokens (all live in `Chunky.Style`; canvas px on a 667x375 landscape phone)

| Token | Value |
|---|---|
| Fonts | display `Enum.Font.MontserratBlack`; hero Montserrat Heavy Italic; body Montserrat Bold (`rbxasset://fonts/families/Montserrat.json`) |
| Text sizes | caption 14, body 16, label 18, button 22, title 26, hero 38 |
| Text stroke | caption 1.5, body 2, label 2.5, button 3, title 3.5, hero 4; colour ink `#0E0E14` |
| Radii | sm 3, md 4, lg 5, xl 7, pill 999 |
| Outlines | `rim` button 3, panel 3, card 3, chip 2; `inner` (light line) 2 |
| Lip / gloss | `lip` 0 / 0 / 0, `gloss` 0 (both supported, off in this style); `pressScale` 0.93 |
| Sizes | button 44, tab 34 (+8 well), icon tile 58, close 34, chip 20, pill 32, badge 22, header 46 |
| Variants | green, cyan, orange, gold, blue, red, pink, purple, teal, slate, navy, white, disabled: `top`/`bottom` fill, `rim` (dark outline), `inner` (light line), `text`, `stroke` |
| Rarity | common, uncommon, rare, epic, legendary, mythic (well gradient, rim, chip colours in `Style.rarity`) |
| Colours | `badge` red dot, `track` + `trackAlpha` for toggles / progress tracks |
| Motion | press 0.07, release 0.12 (Back), pop 0.18 (Back); all zeroed when ReducedMotion is on |

Re-skin a game by overriding a few tokens, e.g. `Chunky.configure({ header = { variant = "blue" } })`.

## Builders

`screen` (ScreenGui + root scaled from the canvas, CoreUISafeInsets), `text`, `button`, `cta`, `iconButton`,
`closeButton`, `coin`, `currencyPill` (bare icon + italic number), `stat` (big HUD number), `badge` (notification
dot), `toggle`, `header`, `window`, `tabs`, `rarityChip`, `checkBadge`, `itemCard`, `viewport`, `grid`, `banner`, `progressBar`,
`levelBadge`; helpers `innerLine`, `gloss` (off by default), `fade`. API in the file header. Every builder returns
`{ Instance = ..., ... }`; buttons have `setText`, `setVariant`, `setDisabled`, `pop`, and `Activated(fn)`.

**Show the real item, never an emoji.** Anything the player can buy (parts, tools, pets, passes, products) shows
its actual model: `itemCard({ model = template })` puts a spinning `viewport` in the render well, and
`card.setModel(template)` swaps it when the offer changes (call it only when the item changes; re-cloning every
refresh restarts the spin). Passes and products show the thing they affect (a scrap pile for 2x scrap, the big tank
for more fuel). Emoji `glyph`s are for mockups only. `viewport` frames the model by its bounding sphere
(`Style.viewport`: fov, fill, yaw, pitch, spin), lights it with ambient + light colour, and spins only while on
screen (off under reduced motion).

**Fading stroked text:** every Chunky label carries a UIStroke, and a UIStroke has its own `Transparency`. Tweening
only `TextTransparency` leaves an outline-only ghost on screen. Use `Chunky.fade(label, t, 1)` to fade out and
`Chunky.fade(label, 0, 0)` to reset; it moves the text/image and its strokes together.

**Studio module cache:** `require` inside `execute_luau` can return a stale copy of an edited ModuleScript. Clone it
and require the clone (`local m = path:Clone() m.Parent = game.ServerStorage local C = require(m) m:Destroy()`).

**Text boxes follow their text.** A phone raises small text towards a minimum size, translations run longer and a
wider font (Montserrat Black vs Fredoka) changes widths, all after you laid the box out. A wrapped label in a
fixed-height box then silently drops its second line (no ellipsis, and Studio on a desktop never shows it). So:
every wrapping label is `AutomaticSize.Y` with a fixed width, and stacked text (a card's name, tag, description) is
one footer frame anchored to the card's bottom edge (`AnchorPoint (0,1)`, `AutomaticSize.Y`) with a bottom-aligned
`UIListLayout`, so it grows upward instead of clipping or overlapping. Never position one label by hand-computing
another's height (`name.Position = ... -84`). The audit flags misses as `layout.text_no_headroom`.

**Secondary info on a card is a chip + a plain line, not a box.** A dark rectangle with a coloured outline inside a
picture card reads blocky. Put the status (weather, modifier, rarity, "NEW") in a small variant-colour chip with the
two-line border and white stroked text, and the one-line explanation as plain stroked body text on the card's
bottom scrim (darken the scrim further when there is more text).

**Pad the content, not the outlined frame.** `Chunky.innerLine` is a child `UIStroke` frame sized to its parent, and a
`UIPadding` on that parent shrinks it, so the light inner line moves inward and no longer hugs the dark outline. Put
the padding on the label/content child (or a plain inner frame) instead; keep the outlined frame itself padding-free.

**Cards in a clipping ScrollingFrame.** A `ScrollingFrame` clips its children at its edge, and a card's outline and
inner line sit right on its border, so the outer pixels of a card in the first/last row or column get cut off. Size
cards with fixed offsets (not scale, which rounds differently per row), and give the scroller about 4 px of
`UIPadding` on every side so the outlines have room.

**`Chunky.tabs` takes a fixed list.** When the set of tabs changes at runtime (a tab unlocks, a gate opens), destroy
and rebuild the bar with the new list, and restore the active tab by its name, not its index: an index points at a
different tab once one is inserted before it.

## Layout recipe (landscape phone first)

- Left column ~170 wide: logo, level + XP bar, CTA, two menu buttons, reward banner.
- Right rail ~52 wide: square icon buttons, 8 px apart.
- Windows fill the gap between them with scale + offset (`UDim2.new(1, -(left + rail + margins), 1, -2*margin)`),
  never a fixed width, so nothing collides on 16:9 vs 19.5:9.
- Grids: 3 columns, card height ~170-180, gap 8; the scrollbar sits inside the sunken well.
- Keep the centre clear during gameplay; windows are for lobby/shop states.

## Fit every screen (never leave content pushed off)

A page that does not fit is a bug to fix now, not an item for later. Method:
1. **Measure the real content area**, not the screen: the list / window size the page actually gets. Fit matrix
   (landscape phones + desktop): 568x320, 667x375, 740x360, 844x390, 926x428, 1280x720, plus the user's own window
   if they reported the problem.
2. **Run a geometry check at each size** (client `execute_luau`: render the page into a frame of that size, then
   for every visible GuiObject check `TextFits` (and `TextService:GetTextSize` vs width for truncated labels), bottom
   edge <= the area's bottom on a no-scroll page, and pairwise overlap of a card's art / title / text / buttons).
   Report the numbers, then screenshot the user's size and the smallest phone.
3. **Pick a layout per size instead of squeezing one.** Compute each candidate from the available height/width and
   take the one that gives the primary content the most room: art above the text (narrow, tall cards), art beside
   the text (wide, short cards), a small icon beside the title (tightest). Secondary rows (progress strips, notes)
   give up their space before the primary content shrinks to an icon; move their info behind an ⓘ or to another
   page.
4. **Never solve it by hiding the main thing.** "Fits but the chest picture is gone" is a failure: the check must
   assert the primary content is visible and above a minimum size (e.g. art >= 56 px when there is room).
5. Shorten labels before wrapping ("Silver" for "Silver Chest" when the picture is clear), keep text
   >= 14 px, keep buttons >= 44 px.

## Studio preview without saving (Edit mode)

The Studio MCP blocks HTTP to `127.0.0.1`, so the bridge cannot serve files. Paste instead:
1. One `execute_luau` call: `local function build() <Chunky.luau body, comments stripped> end _G.Chunky = build()`.
   Strip comments to shrink it: `python -c` regex over the file (block comments, then `--` lines).
2. Build the screen with parent `game:GetService("StarterGui")` (renders in the Edit viewport), then `screen_capture`.
3. Iterate by redefining single builders on `_G.Chunky` (`Chunky.frame`, `Chunky.hex`, `Chunky.toUDim2` are exposed
   for that) and mirror every fix into the file.
4. Destroy the ScreenGui and `_G.Chunky`; never save the place.

## Screenshot self-check (run before reporting any UI as done)

Compare a Studio screenshot with these checks. Any "no" = fix and re-shoot.

1. Every title, label, number and button text is Montserrat Black / Heavy Italic with a fat black stroke; text on
   coloured fills is white.
2. Buttons are flat fills with a dark same-hue outline and a light inner line: no gloss band, glint, highlight
   shape or lip anywhere.
3. Corners are small (3-7 px); only badges and round thumb controls are circles.
4. Big HUD numbers have no panel behind them: icon + coloured italic number + black stroke.
5. Notification badges are red circles with a dark-red outline and a stroked white "!"/count on the top-right corner.
6. Window header is a flat coloured bar with the two-line border, stroked caps title, bare currency and red square X.
7. Item cards have rarity rim, render well with gradient, stroked name, full-width state button.
8. The primary action (PLAY/LAUNCH) is the biggest, brightest thing on the screen.
9. Text fits its box at the phone size (no clipping or overflow), **and still fits with every label's TextSize x1.4**
   (set it in Studio and re-shoot: that is what a phone's minimum text size does); no glyph renders as a box
   (avoid "✕"; use "X"). No outlined boxes inside cards: chips + plain lines.
10. Nothing overlaps another element unintentionally; touch targets >= 44 px at phone scale.
11. After every animation has finished, nothing is left behind (no outline-only text from a faded label).
12. Every purchasable shows the real item (3D model in the well), not an emoji, and the model fills the well.
