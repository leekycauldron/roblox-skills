# Audit rules

Load this when you need to interpret a finding, decide whether it is a false positive, or tune a threshold. Every rule id the scripts can emit is listed here (a test checks that this file stays complete).

## Reading a finding

```json
{ "rule": "touch.target_too_small", "category": "touch", "severity": "error",
  "path": "PlayerGui.HUD.Panel.Close", "rect": { "x": 561, "y": 184, "w": 18, "h": 18 },
  "message": "Close is 18x18 px; the minimum comfortable target is 44px …",
  "measured": { "width": 18, "height": 18, "minimum": 44, "touchAssumed": true },
  "basis": "measured", "fix": "Grow the button, or keep the art small and enlarge the hit area …" }
```

- `severity`: **error** = a player is blocked or misled (cannot tap, cannot read, off-screen). **warn** = degraded or risky. **info** = worth a look; often intentional.
- `basis`: **measured** = read from live layout. **sampled** = runtime sample in Studio. **static** = instance counts. **estimated** = computed with stated assumptions. **modelled** = Roblox's own controls were not live, so their position came from a model. **heuristic** = a pattern that needs your eyes.
- `rect` is in screen pixels. `0,0 0x0` means "no single location".
- Report measured findings as facts; report heuristic/estimated findings as things to verify.

Thresholds live in `scripts/nrui_core.luau` (`Core.defaults`) and are overridden per run: `run_audit.run({ config = { touch = { minTarget = 48 }, text = { minSize = 16 } } })`. Per-rule output is capped at `maxFindingsPerRule` (40); the overflow count is in `audits.<name>.suppressed`.

Suppress intentional cases with a boolean attribute on the instance (inherited by descendants): `NRUIIgnore` (skip entirely), `NRUIAllowOverlap`, `NRUIDecorative` (skip text/contrast/composition), `NRUIModal` (treat as a modal), `NRUIPrimary` (reach matters).

## Layout (`layout_audit.luau`, cross-device rules in `device_matrix.luau`)

| Rule | Severity | Basis | Fires when | Notes |
|---|---|---|---|---|
| `layout.offscreen` | error / warn | measured | more than 10% of a meaningful element (control, text, image) is outside the screen | error when a control is >35% out or anything is fully out; scroll content is skipped |
| `layout.text_clipped` | error | measured | `TextFits` is false or `TextBounds` exceeds the box, with no truncation | |
| `layout.text_truncated` | warn | measured | same, but `TextTruncate` hides it behind an ellipsis | check the longest real value and translations |
| `layout.text_no_headroom` | warn | heuristic | text fits now but would not at `layout.textGrowth` (1.4x) its TextSize, and its box does not grow with it (no AutomaticSize on that axis; TextScaled and truncated text skipped) | phones raise small text to a minimum size, translations run longer, a wider font swaps in: a fixed-height wrapped box then drops whole lines with no ellipsis, on the device only |
| `layout.zero_size` | error / warn | measured | a visible control/text has zero width or height | usually a collapsed layout or missing Size |
| `layout.clipped_by_ancestor` | error / warn | measured | >10% is hidden by a `ClipsDescendants` ancestor (not a ScrollingFrame) | |
| `layout.anchor_mismatch` | warn | heuristic | Position scale 0.5 with AnchorPoint 0, or scale >= 0.9 with AnchorPoint 0 and no compensating offset | ignored under a UIListLayout/UIGridLayout |
| `layout.fixed_size_too_large` | warn | heuristic | pure-Offset size wider than 600 px or taller than 340 px with no constraint or UIScale | confirm with the device matrix |
| `layout.misaligned_siblings` | warn | measured | same-class siblings differ by 1-4 px in an edge or size | |
| `layout.uneven_spacing` | info | measured | 3+ siblings in a row/column with gaps that differ by 2-24 px | |
| `layout.aspect_unconstrained` | warn | heuristic | Stretch image sized by Scale on both axes with no aspect constraint | 9-slice panels: use `ScaleType.Slice` |
| `layout.aspect_distortion` | warn | measured | (matrix) a stretched image's aspect ratio changes >6% between devices | the measured version of the rule above |
| `layout.missing_on_device` | info | measured | (matrix) an element renders on some devices but not others | may be deliberate responsive hiding |
| `layout.scroll_content_unreachable` | error | measured | a child extends past the ScrollingFrame's canvas | CanvasSize too small / AutomaticCanvasSize off |
| `layout.scroll_disabled` | error | measured | content overflows but `ScrollingEnabled` is false | |
| `layout.scroll_wrong_direction` | error | measured | overflow is on the axis `ScrollingDirection` forbids | |
| `layout.missing_empty_state` | warn | heuristic | a list/grid container has no visible children and no text explaining why | capture the real empty state in Play |

## Overlap and layering (`overlap_audit.luau`)

Ancestor/descendant pairs never count. A full-screen scrim between two elements means the lower one is intentionally blocked.

| Rule | Severity | Basis | Fires when |
|---|---|---|---|
| `overlap.controls` | error | measured | two unrelated controls intersect (>= 4 px and >= 8% of the smaller) |
| `overlap.control_occluded` | error | measured | a control is >50% covered by something drawn above it that paints or sinks input, or >90% covered by another control |
| `overlap.stacked_controls` | info | heuristic | a small control sits fully inside a larger one (info button on a card) |
| `overlap.text` | warn | measured | the glyph boxes of two unrelated labels intersect by >= 15% |
| `overlap.modal_layering` | error | measured | something outside a modal draws on top of it |
| `overlap.modal_click_through` | warn | heuristic | controls under a modal that is neither Active nor opaque |
| `overlap.display_order_tie` | warn | measured | a modal's ScreenGui shares its `DisplayOrder` with other enabled ScreenGuis |
| `overlap.child_behind_parent` | warn | measured | Global ZIndexBehavior with a child ZIndex below its painting parent |

Modal detection: attribute `NRUIModal`, or a centred frame covering >12% of the screen whose name contains modal/dialog/popup/prompt/confirm/overlay. Tag real modals for reliable results.

## Safe areas (`safe_area_audit.luau`)

| Rule | Severity | Basis | Fires when |
|---|---|---|---|
| `safe.device_cutout` | error / warn | measured | content extends >5% outside the device safe area (notch, rounded corners) |
| `safe.topbar_overlap` | error / warn | measured (Play) / modelled (Edit) | content overlaps Roblox's top-bar buttons. In Edit, ScreenGuis using CoreUISafeInsets are skipped because they will be pushed down in Play |
| `safe.jump_button_overlap` | error | measured / modelled | anything overlaps the mobile jump button |
| `safe.thumbstick_zone` | warn / info | modelled | a control (warn) or readout (info) is >30% inside the area where the left thumb rests |
| `safe.tv_overscan` | warn | modelled | on a console device, content in the outer 5% of the screen |
| `safe.edge_hugging` | info | measured | a control within 6 px of the screen edge |
| `safe.insets_none_interactive` | warn | measured | a ScreenGui with `ScreenInsets.None` contains controls |

The touch-control zones only apply when touch is assumed: a touch-enabled client, a phone/tablet device preset, a phone-sized viewport, or `config.touch.assumeTouch = true`. Games with custom touch controls should set `assumeTouch = false` for these rules or expect noise. The zones drawn by `annotate` show exactly what was assumed.

## Touch and feedback (`touch_target_audit.luau`)

| Rule | Severity | Basis | Fires when |
|---|---|---|---|
| `touch.target_too_small` | error <32 px, warn <44 px (touch); warn <24 px (desktop) | measured | the visible hit area of a button/TextBox is smaller than the minimum in either dimension |
| `touch.spacing` | warn | measured | two targets less than 8 px apart when the smaller is under 66 px |
| `touch.hard_to_reach` | info (warn if `NRUIPrimary`) | estimated / modelled | on phones, a control is further than ~9.5 cm from the nearest bottom corner |
| `feedback.none_detected` | info | heuristic | a button with `AutoButtonColor` off and no hover/pressed image, UIScale or component marker. Confirm with the press probe |

## Typography (`typography_audit.luau`)

| Rule | Severity | Basis | Fires when |
|---|---|---|---|
| `text.too_small` | error <11 px, warn <14 px (phone); warn <12 px (desktop); 26 px at 1080p scaled (console) | measured, or estimated under TextScaled | rendered text below the minimum for the device class |
| `text.scaled_unbounded` | warn | measured | `TextScaled` with no UITextSizeConstraint |
| `text.scaled_with_autosize` | warn | measured | `TextScaled` and `AutomaticSize` on the same label |
| `text.thin_weight` | warn | measured | Thin/ExtraLight/Light under 18 px |
| `text.excessive` | info | heuristic | a non-scrolling, non-modal label over 90 characters |
| `text.too_many_sizes` | warn | measured | more than 7 distinct fixed text sizes on screen |
| `text.too_many_fonts` | warn | measured | more than 3 font families (also emitted by the static scan from `Enum.Font` usage) |

## Contrast and colour (`contrast_audit.luau`, `contrast_audit.py`)

| Rule | Severity | Basis | Fires when |
|---|---|---|---|
| `contrast.text_low` | error / warn | measured (solid on solid) or estimated (gradient, translucency) | ratio below 4.5:1, or 3:1 for large text (>= 24 px, or >= 19 px bold), and no outline that rescues it |
| `contrast.unprotected_text` | warn | estimated | text over an image or the 3D world with no outline or backing |
| `contrast.weak_outline` | warn | estimated | text over an unknown background whose outline contrasts poorly with the text |
| `contrast.control_boundary` | info | measured / estimated | a filled button under 1.25:1 against its surroundings with no outline |
| `a11y.color_only` | info | heuristic | 3+ identical unlabeled swatches that differ only in colour |

`audits.contrast.records` lists every text element with its resolved colours and basis. `contrast_audit.py measure` re-measures all of them from a screenshot (basis `screenshot`).

## Consistency (`consistency_audit.luau`)

| Rule | Severity | Fires when |
|---|---|---|
| `consistency.near_duplicate_colors` | warn | two colours in use are within 12 RGB units but not equal |
| `consistency.too_many_colors` | info | more than 24 distinct colours |
| `consistency.too_many_radii` | warn | more than 4 corner radii |
| `consistency.too_many_stroke_widths` | info | more than 3 outline thicknesses |
| `consistency.button_heights` | info | text buttons in more than 4 heights |
| `consistency.off_token_color` / `_text_size` / `_radius` / `_font` | warn / info | with `config.consistency.tokens` set to a design system: a value in use is not a token |
| `consistency.hardcoded_colors` / `consistency.hardcoded_text_sizes` | warn | (static scan) many literals in a file that references no token/theme module |

Pass the design system to enforce it: load the JSON, then `run_audit.run({ config = { consistency = { tokens = <decoded table> } } })`.

## Composition (`composition_audit.luau`)

Coverage is measured on a 64x36 grid of the screen. Skipped while a modal or full-screen menu is open.

| Rule | Severity | Basis | Fires when |
|---|---|---|---|
| `composition.hud_coverage` | warn | measured | painted HUD covers more than 30% of the screen |
| `composition.center_obstructed` | warn | measured | more than 12% of the central 40% x 50% is covered |
| `composition.corner_crowding` | info | measured | one screen quadrant holds more than 65% of HUD area |
| `composition.panel_for_one_stat` | info | heuristic | a plain box whose only content is one short label |
| `composition.flat_buttons` | info | heuristic | >80% of 6+ buttons have no outline, gradient or art (skipped for `genre = "competitive"`) |
| `composition.excess_transparency` | info | heuristic | >60% of 4+ panels are semi-transparent |
| `composition.nested_containers` | info | heuristic | painted frames nested 4+ deep |

The 30% / 12% guides are this skill's defaults, not a published standard; tune `config.composition` per genre (a shooter wants far less, a tycoon management screen may want more).

## Performance (`performance_audit.luau`, `static_scan.py`)

| Rule | Severity | Basis | Fires when |
|---|---|---|---|
| `perf.per_frame_update` | info / warn | sampled | an instance's properties change more than 20 times/s (warn when its size/position also changes, forcing layout) |
| `perf.hidden_ui_updating` | warn | sampled | the same, while the instance is not visible |
| `perf.instance_churn` | warn | sampled | more than 30 GUI instances created or destroyed per second |
| `perf.instance_count` / `perf.visible_count` | warn | static | more than 4000 GuiObjects / 1500 visible |
| `perf.large_hidden_subtree` | info | static | a hidden root with more than 400 descendants |
| `perf.unvirtualized_list` | warn | static | a ScrollingFrame with more than 100 direct children |
| `perf.viewport_frames` | warn | static | more than 6 visible ViewportFrames |
| `perf.image_assets` | info | static | more than 60 distinct image ids |
| `perf.per_frame_ui_write`, `perf.polling_loop`, `perf.tween_per_frame`, `perf.remote_per_frame`, `perf.instance_per_frame`, `perf.stroke_thickness_tween`, `perf.connections_never_released` | warn / info | heuristic (source) | static scan of code patterns |

`audits.performance.sampled` reports frame ms (avg, p95), property and layout changes per second and GUI memory **as sampled in Studio**. Quote them only as Studio samples.

## Monetisation (`static_scan.py`)

| Rule | Severity | Fires when |
|---|---|---|
| `shop.grant_on_prompt_finished` | warn | code uses `PromptProductPurchaseFinished` (it does not confirm a purchase) |
| `shop.hardcoded_price` | warn | a numeric price literal in a file that sells Robux items and never fetches product info |

Disclosure, odds and pressure tactics are reviewed by reading the shop UI against `references/shop-and-monetization.md`; they are not automated.
