# Motion and interaction feedback

Load this when you are adding or reviewing animation, tweens, press feedback, reward moments, transitions
or sound cues on a Roblox UI, or when an interface feels unresponsive or over-animated.

Tags: `[official]` marks official guidance and `[convention]` marks a design convention.

## What motion is for

1. Confirm: the game received the input.
2. Explain: where something came from or went.
3. Direct attention: something changed that matters.
4. Reward: this moment is worth feeling.

Motion that does none of these is decoration and costs attention and frame time. Motion must never make
the player wait to act.

## Durations and easing

| Interaction | Duration | Easing | Notes |
|---|---|---|---|
| Button press down | 0.05-0.08 s | Quad Out | Scale to about 0.94-0.96 or move the face down 2-4 px |
| Button release | 0.10-0.15 s | Back Out | Small overshoot reads as springy; use Quad Out for restrained styles |
| Hover | 0.08-0.12 s | Quad Out | Scale up to about 1.03-1.05 or brighten; desktop only |
| Selection change | 0.10-0.15 s | Quad Out | Move a highlight rather than fading two states |
| Toggle, tab switch | 0.12-0.18 s | Quad Out | |
| Panel or modal open | 0.15-0.25 s | Back Out or Quint Out | Example: a tab modal at about 0.15 s Back Out |
| Panel close | 0.10-0.15 s | Quad In | Closing is faster than opening |
| Toast enter / exit | 0.2 s / 0.15 s | Quint Out / Quad In | Dwell 2.5 s or more |
| Progress bar change | 0.2-0.4 s | Quad Out | Health loss can lead with an instant drop and a trailing ghost bar |
| Currency count-up | 0.6-1.0 s | Expo or Quad Out | Example: about 1.0 s |
| Cooldown sweep | The cooldown itself | Linear | Add a 0.15 s "ready" pulse at the end |
| Damage or hit flash | 0.1-0.15 s | Linear | A melee hit flash about 0.15 s |
| Error shake | 0.25-0.3 s | Sine | 3-4 small horizontal oscillations, 4-6 px |
| Reward reveal | 1.0-2.0 s total | Staged | A reveal burst about 1.5-2.0 s; skippable |
| Repeated purchase late game | 0-0.08 s | Quad Out | Starting point |

Keep the values in the design tokens as named presets (`press`, `pop`, `panelIn`, `toastIn`), not as
numbers scattered through scripts.

## Never delay input

- Respond on press, in the same frame. Start the visual before any server round trip.
- Animations are interruptible. A second tap during a panel's open animation should work.
- A closing panel releases input immediately; do not wait for the tween to finish.
- Queue rewards and toasts rather than blocking: the player can keep playing under a queue.
- Reveals and result screens show their buttons at once, or after 0.3 s at most.
- Guard logic, not visuals: debounce the purchase request, but still animate each press.

## Reduced motion

`GuiService.ReducedMotionEnabled` is true when the user has asked for less motion. Roblox's guidance: set
tween time to zero, or replace movement with a fade `[official]`.

```lua
local GuiService = game:GetService("GuiService")
local TweenService = game:GetService("TweenService")

local function play(instance, info, goal)
	if GuiService.ReducedMotionEnabled then
		for prop, value in goal do instance[prop] = value end   -- snap to the end state
		return
	end
	TweenService:Create(instance, info, goal):Play()
end
```

- Keep opacity and colour changes (they carry information); drop scale bounces, slides, shakes, parallax
  and looping idle motion.
- Listen for the property changing during a session.
- The styling system exposes reduced-motion queries if the project uses style sheets `[official]`.
- Motion triggered by interaction should be possible to disable `[official: WCAG 2.3.3]`. Offer an
  in-game setting for screen shake and flashes as well.

## Limits

- No more than three flashes in any one second `[official: WCAG 2.3.1]`. Treat any full-screen or
  large-area flash as suspect and prefer a soft vignette.
- Screen shake: small amplitude, short, never on routine events, and switchable off.
- At most one looping attention animation on screen at a time. If three things pulse, none is noticed.
- Idle loops (badge bob, shine sweep) run at long intervals and stop when the element is hidden.

## Cheap and expensive

| Cheap | Why | Expensive | Why |
|---|---|---|---|
| `UIScale.Scale` on a button or panel | One property, no child layout change | Tweening `Size` on a parent with a layout | Every child is re-laid out each frame |
| `Position` of a single element | Simple move | Tweening `UIStroke.Thickness` on text | Re-renders glyphs every frame; Roblox says do not do it `[official]` |
| `BackgroundTransparency`, `ImageTransparency`, `TextTransparency` | No layout | Tweening `TextSize` | Re-rasterises text each frame |
| `Rotation` | No layout | Resizing a `CanvasGroup` | Needs a new texture each size change `[official]` |
| `CanvasGroup.GroupTransparency` for a whole-panel fade | One value for the subtree | Changing `ZIndex` or reparenting during animation | Rebuilds the Z-order list `[official]` |
| `UIGradient.Offset` for a shine sweep | One property | Animating many elements with separate tweens each frame | Tween and layout churn |

Other rules:
- Create a tween when it is needed and let it finish; do not create tweens inside a per-frame callback.
- For continuous values (a bar following health) set the property on change rather than tweening every
  frame; if smoothing is needed, use one spring or lerp updater for all bars.
- Stop and disconnect animation loops when a panel hides. Hidden interfaces that keep tweening are a
  common performance finding.
- Pool short-lived instances (damage numbers, flying coins) instead of creating and destroying them.
- Number roll-ups update text a limited number of times per second (about 20), not every frame.

## Feedback recipes

- Currency gain: counter pops (scale 1.15 then back, 0.15 s), number rolls, optional 3-8 icons fly from
  the source to the counter over 0.4-0.6 s, soft tick sound.
- Upgrade confirmed: the row flashes its positive colour, the value ticks to the new number, the button
  presses; under 0.2 s total so it can be repeated quickly.
- Item acquired: card scales in with overshoot, rarity treatment behind it, name appears, continue
  available immediately. Longer build-up only for rare tiers.
- Error or cannot afford: price shakes and turns red briefly, a short low sound, a one-line reason.
- Selection: the highlight frame slides or snaps to the new item; the old one does not animate out.
- Notification stack: new toast slides in, others move up by one slot over 0.15 s; the oldest fades.
- Menu transition: outgoing content fades quickly, incoming content slides a short distance (16-24 px),
  never a full-screen sweep on every tab.

## Sound

Pair each motion preset with an optional sound: press, hover (desktop only, very quiet), confirm, error,
reward tiers, toast. Roblox recommends a sound on purchase and notes that information must not rely on
sound alone `[official]`. Route UI sounds through one group with a volume setting, separate from music
and effects `[official]`. Rate-limit repeated sounds so fast tapping does not stack them.

## Review checklist

- Every interactive element visibly responds on press, on the first frame.
- No animation blocks a tap; all are interruptible.
- Reduced motion honoured; shake and flash can be turned off.
- No `UIStroke.Thickness` or `TextSize` tweens on text; no tweens created per frame.
- Hidden panels have no running tweens or loops.
- Durations come from token presets.
- Verified by watching it run, on a phone size; a still screenshot does not validate motion.
