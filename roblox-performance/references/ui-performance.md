# UI performance

Purpose: reduce the CPU, GPU and memory cost of Roblox UI (ScreenGuis, ScrollingFrames, inventories, HUDs, world-space GUIs) without changing what the player sees or how it works. Read before touching UI controllers, list rendering, per-frame UI updates or UI cleanup. Layout, hierarchy and usability decisions belong to the sibling skill `roblox-ui-design`; every change here must preserve usability and visual quality. If a performance fix would change layout, readability, touch target size or look, stop and hand that decision to `roblox-ui-design`.

Contents: Measure first / Per-frame property writes / Text / Lists and ScrollingFrames / Respawn and duplicate ScreenGuis / Loops, tweens and connections / Visual effects / ViewportFrames / Inventory rendering / Offscreen UI / World-space GUIs / Recommendations / Tools / Sources

## Measure first

- Client counters: `Stats.UI2DDrawcallCount`, `UI2DTriangleCount`, `UI3DDrawcallCount`, `UI3DTriangleCount` (https://create.roblox.com/docs/reference/engine/classes/Stats). Read on the client; sample before and after a change.
- MicroProfiler UI tags: `Render/PreRender/UpdateUILayouts` (with `/Rebuild Z-order list` and `/Layout`), `Perform/fillGuiVertices`, `Perform/Scene/UI`, `Render/PreRender/TweenService`, `Render/PreRender/UpdateInput` (https://create.roblox.com/docs/performance-optimization/microprofiler/tag-table).
- Roblox publishes no universal draw call or triangle budget. Derive a budget from your lowest target device and compare against it.

## Per-frame property writes

| Pattern | Problem | Fix |
|---|---|---|
| `RenderStepped` / `Heartbeat` writing `Text`, `Size`, `Position`, `Visible` every frame | work every frame even when the value did not change | write only on change; drive from the data event |
| Health/ammo/timer UI updated per frame | same | `Humanoid.HealthChanged`, your own state signal; timers at 4-10 Hz, not 60 |
| Writing the same value repeatedly | may still dirty layout | compare to last value; skip equal writes |

```lua
local lastText
local function setCount(n)
	local s = tostring(n)
	if s ~= lastText then lastText = s; label.Text = s end
end
```

- The skill's `scripts/script_audit.py` rule `ui-write-per-frame` flags property writes inside per-frame callbacks.

## Text

- Changing `Text`, `Font`, `TextSize` or text properties forces the label's text to be rebuilt; many labels changing every frame is a cost. Measure to confirm with `UpdateUILayouts` and `fillGuiVertices` in the MicroProfiler.
- `TextScaled`, `RichText` and large auto-sized text can cost more to relayout than fixed size text. Measure to confirm before replacing them, and defer to `roblox-ui-design` if the replacement affects legibility or scaling.

## Lists and ScrollingFrames

- A ScrollingFrame with hundreds or thousands of children (leaderboards, inventories, logs, chat) is the main UI scaling hazard. Layout cost grows with child count; `UIListLayout` / `UIGridLayout` relayout when any child changes.
- Virtualize: keep a data array; create only enough row objects to cover the visible window plus a small buffer; on scroll, reuse the row objects by re-binding them to different data indices. Set `CanvasSize` from `#data * rowHeight` (or use `AutomaticCanvasSize` only when the list is small).
- PerfKit finding `ui.long_list` flags large lists.

```lua
local first = math.max(1, math.floor(scroll.CanvasPosition.Y / ROW_H) + 1)
if first ~= lastFirst then
	lastFirst = first
	for slot, row in ipairs(rows) do
		bind(row, data[first + slot - 1], first + slot - 1)
	end
end
```

## Respawn and duplicate ScreenGuis

- `ScreenGui.ResetOnSpawn = true` (the default) destroys and re-clones the ScreenGui from StarterGui on every respawn. For HUDs that hold state or connections this is expensive and a common source of leaks and duplicates.
- Set `ResetOnSpawn = false` for persistent HUDs; drive their state from data, not from character objects.
- If a UI must reset, destroy it fully: disconnect every connection, cancel tweens, remove references (see below).
- Duplicates: controllers that `Clone()` a template into PlayerGui on each open, or on each `CharacterAdded`, without removing the previous copy. Count same-named ScreenGuis and top-level frames in PlayerGui.
- PerfKit `ui` finding `ui.duplicates` reports duplicate names. `ui.total` reports total GUI object counts.
- The audit rule `clone-without-cleanup` flags `Clone()` with no matching destroy or reuse path.

## Loops, tweens and connections

- Persistent looping tweens (`RepeatCount = -1`) and spin/pulse animations run while the object exists, even hidden; stop when hidden.
- Animation `while true do ... task.wait()` loops in UI controllers: replace with a tween, a signal, or one shared UI ticker that updates all registered elements.
- A controller that connects to signals each time a panel opens must disconnect each time it closes, or connections accumulate. Keep connections in a table and disconnect together (a Maid/Janitor pattern or a simple array).
- The audit rule `connection-leak-risk` flags connections made without a visible disconnect or cleanup path.

```lua
local conns = {}
local function open()
	conns[#conns + 1] = state.Changed:Connect(refresh)
end
local function close()
	for _, c in ipairs(conns) do c:Disconnect() end
	table.clear(conns)
end
```

## Visual effects

| Element | Cost note | Guidance |
|---|---|---|
| `UIStroke` | extra geometry per element; many on a big list adds up | use on a few key elements; avoid on every row of a long list; measure `UI2DDrawcallCount`/`UI2DTriangleCount` |
| `UIGradient` | per-element extra work | same; prefer a pre-made image where the look is fixed |
| `CanvasGroup` | renders its subtree to an offscreen surface and composites; can cost draw calls and memory | use where group transparency/clipping is required; avoid nesting or using on every list row |

These are general engineering judgment, not documented costs. Measure to confirm with the UI counters and `fillGuiVertices` before and after, and keep the look unless the measured gain is worth a design change (ask `roblox-ui-design`). PerfKit finding `ui.effects` lists heavy effect usage.

## ViewportFrames

- A ViewportFrame renders a separate 3D scene to a 2D surface; each active one costs rendering and memory in proportion to its contents and update rate. Many ViewportFrames (one per inventory slot or per shop item) is a recurring hazard.
- Show a ViewportFrame only when visible; destroy or clear its contents when the panel closes.
- PerfKit finding `ui.viewportframes` flags counts.

## Inventory rendering

- Virtualize the item list (see above). Render icons as images, not ViewportFrames, for grid views.

## Offscreen UI

- A GUI object with `Visible = false` (or in a `ScreenGui` with `Enabled = false`) should not be updated by your code. Gate updates on visibility; refresh once when shown.
- Prefer toggling `ScreenGui.Enabled` for whole panels over moving them offscreen with `Position`.

## World-space GUIs

- `BillboardGui` and `SurfaceGui` render in the 3D scene; they show up in `UI3DDrawcallCount` / `UI3DTriangleCount`. One per NPC, player, pickup or sign multiplies fast.
- Set `MaxDistance` so far GUIs are not drawn. Disable `Enabled` for those outside a radius via a single shared staggered pass (`assets/runtime/update_scheduler.luau`).

## Recommendations

| Do | Instead of |
|---|---|
| Event-driven updates (signals, state changes) | per-frame polling |
| Reuse and pool objects | `Clone`/`Destroy` per use |
| Lazy creation on first open | building every panel at join |
| Batch state changes: set properties, then parent once; update many rows in one pass | many separate relayouts |
| Clean up on destroy: disconnect, cancel tweens, clear references, remove clones | relying on garbage collection |
| Stop work when hidden | animating invisible UI |
| Cap update rates for fast-changing text | rewriting every frame |

Build a new subtree fully before parenting it to the visible ScreenGui; this lets layout run once instead of per child.

## Tools

| Tool | Use |
|---|---|
| PerfKit `ui` command | Inspects StarterGui in Edit mode and the live PlayerGui on a running client. Findings: `ui.duplicates`, `ui.total`, `ui.long_list`, `ui.viewportframes`, `ui.effects`. |
| `memory.cycles` | Repeat open/close N times and look for growth in PlayerGui.* class counts. Growth with each cycle means a leak or duplicate creation. |
| Stress stage `ui_churn` | Used with the `benchmark` command to open, close and rebuild UI repeatedly under load. |
| `scripts/script_audit.py` | Static rules: `ui-write-per-frame`, `connection-leak-risk`, `clone-without-cleanup`. |
| Stats counters | `UI2DDrawcallCount`, `UI2DTriangleCount`, `UI3DDrawcallCount`, `UI3DTriangleCount` on the client. |


## Sources

- Stats UI counters: https://create.roblox.com/docs/reference/engine/classes/Stats
- MicroProfiler tag table (UI tags): https://create.roblox.com/docs/performance-optimization/microprofiler/tag-table
- Performance improvement guide: https://create.roblox.com/docs/performance-optimization/improve
- Rendering notes (no universal draw call budget): https://create.roblox.com/docs/performance-optimization/design
