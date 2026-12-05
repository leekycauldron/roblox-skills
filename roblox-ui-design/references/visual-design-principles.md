# Visual design principles for game UI

Load this when you are choosing a visual direction, critiquing a screenshot, or fixing an interface that
"works but looks generated". It covers hierarchy, type, colour, depth, and the specific failure modes of
machine-made UI with a detection hint and a fix for each.

Tags: `[official]` marks official guidance and `[convention]` marks a design convention.

## Start from the game, not from a component library

1. Name the genre, the audience age and the session shape (30-second loops or 20-minute matches).
2. Look at the game's own art: palette, outline weight, how stylised the models are. UI should look like
   it came from the same world.
3. Collect 5-10 reference screens from games in the genre and write down what each does with hierarchy,
   type, spacing, colour, materials and motion. Extract the principle ("currency is the loudest element
   on the idle screen") rather than the pixels.
4. Write the direction in three sentences before making tokens. If you cannot, you are not ready to build.

Do not copy another game's icons, mascots, logos, names or distinctive layouts wholesale. Borrow
structure and reasoning; make the art your own.

## Hierarchy

A player should be able to answer "what matters most here" in under a second. You have five tools, in
order of strength: size, contrast, position, colour saturation, motion. Use one or two per level; using
all five on everything gives no hierarchy at all.

- One primary element per screen (the claim button, the health bar, the price). Everything else steps down.
- Bright colours for key items, muted for the rest; give high-value items more size and padding `[official]`.
- Group by proximity: related things sit closer to each other than to unrelated things `[official]`.
- One colour per stat across its text, icon and bar `[official]`.
- Squint test: blur the screenshot or view it at 25%. The primary element should still be findable.

## Typography

- Two families at most: a display face for numbers and titles, a plainer one for body text.
- Build a scale and stick to it. Example for a phone-first HUD: 14 / 18 / 24 / 32 / 48 px. More than six
  distinct sizes on one screen is usually accidental.
- Stylised genres (simulators, cartoon collectors) use heavy rounded faces with a dark stroke so text
  survives a busy 3D background `[convention]`. A DevForum designer cites Fredoka One as matching the
  "bright, bubbly, cartoonish" style `[official: DevForum]`. Competitive and realistic genres use a clean
  sans with a thin stroke or shadow `[convention]`.
- Text over the 3D world needs a stroke, a shadow or a plate. Without one, contrast cannot be guaranteed.
- Numbers are content: abbreviate (`1.2K`, `3.4M`), right-align columns, and keep width stable while
  counting so the layout does not jitter.

## Colour

- Roles before hues: primary action, secondary action, positive, negative, warning, info, disabled,
  each currency, each rarity. Assign a colour to each role once, in tokens.
- Conventions players already know `[official]`: unaffordable price in red, lock icon for locked, grey
  for disabled, X to close in the same corner of every dialog.
- Rarity ladder most players recognise `[convention]`: grey, green, blue, purple, gold/orange, then red
  or animated for the top tier. Use labels and other redundant cues for rarity alongside colour.
- Saturation is a budget. A simulator can spend a lot; a shooter HUD should spend almost none during
  combat so that damage and objective colours read instantly.
- Check text contrast (4.5:1, or 3:1 for large text) and never rely on colour alone.

## Depth and material

Flat rectangles read as a web dashboard. Game UI usually has a material: a button that looks pressable.

- Dimensional button recipe: base fill, a darker bottom edge (a second frame offset 3-4 px, or a
  gradient), a lighter top highlight, a dark stroke, and a press state that moves the face down onto the
  edge. Observed style in project references: "thick black outlines, rounded corners, bright saturated fills".
- Use one light direction for every highlight and shadow.
- Restrained styles get depth from layering and contrast instead: a dark translucent plate, a thin
  accent line, a soft shadow.

## Spacing and shape

- Use a spacing scale (4 / 8 / 12 / 16 / 24 / 32) and a radius scale (for example 6 / 12 / 20 / pill).
  Inner radius = outer radius minus padding, or nested corners look wrong.
- Space separates groups better than boxes do. Add a container only when it carries meaning (a modal, a
  card that is one tappable thing).
- Vary shape with purpose: pills for currency, circles for icon buttons, banners for titles, tilted
  badges for "NEW". A screen of identical rounded rectangles has no landmarks.

## Failure modes: detect and fix

| Problem | How to detect | Fix |
|---|---|---|
| Excessively flat | No strokes, gradients or shadows; buttons differ from labels only by fill | Add a material: edge, highlight, stroke, press travel |
| Dashboard aesthetic | Grey cards in a grid, thin sans text, uniform padding, no display type | Pick a display face, give the primary element 2x the size, break the grid for the hero |
| Unnecessary containers | Frames whose only child is one label or icon; nested frames with the same bounds | Delete the frame; use spacing and alignment |
| Too many rounded rectangles | Same radius and aspect on more than about 70% of visible elements | Introduce two or three distinct shapes tied to roles |
| Tiny text | Rendered text under 14 px on a phone-sized viewport | Raise the scale; shorten the string instead of shrinking it |
| Too much text | Labels over about 40 characters on a HUD; sentences where an icon plus a number would do | Icon + number; move explanation to a tooltip or first-time hint |
| Poor negative space | Elements touching edges or each other; padding under 8 px; no empty band anywhere | Apply the spacing scale; leave the centre of a gameplay screen empty |
| Weak hierarchy | Squint test fails; several elements share the largest size and brightest colour | Choose one primary; reduce size or saturation of the rest |
| Random gradients | Gradients with unrelated hue pairs or different angles on sibling elements | One gradient rule: same hue, lighter top, one angle, defined in tokens |
| Inconsistent icons | Mix of outline, filled, emoji and 3D-render icons; differing stroke weights | One icon family; redraw or re-source the outliers |
| Excess transparency | Panels above about 0.4 transparency behind text; text contrast only "estimated" | Make text plates opaque enough to guarantee contrast; keep transparency for non-text chrome |
| Overlapping controls | Interactive rectangles intersect; run the overlap audit | Re-anchor, add a layout, or move one control to another zone |
| Decoration competing with gameplay | Animated or saturated ornaments near the screen centre or on always-visible HUD | Remove, or restrict to menus and reward moments |
| Inconsistent button sizes | Sibling buttons whose heights differ by a few pixels | Size buttons from tokens (for example 44 / 56 / 72 px heights) |
| Information density | More than about 7 distinct readouts visible during play | Tier the information; hide contextual and menu-only items |
| Everything in one corner | Most HUD elements share one screen quadrant | Distribute by role: status in one zone, actions near thumbs, alerts top-centre |
| Panels behind simple stats | A framed card holding a single number | Icon + stroked number directly on the screen |
| Pretty in isolation, obstructs play | Designed on a blank canvas; never screenshotted over gameplay | Evaluate only on screenshots of the running game, at phone size |

## Reviewing a screenshot

Look at the actual rendered screen, at phone size first, and answer in this order:

1. What do I see first? Is that the right thing?
2. Can I read every piece of text without effort?
3. How much of the playfield is covered, and is the centre clear?
4. Do things that are related look related, and things that are different look different?
5. Does it look like this game, or like any game?
6. What can be removed without losing anything?

If you have not rendered it, you have not reviewed it. Say which screens and sizes were actually viewed.
