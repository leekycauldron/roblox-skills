# Game HUD design

Load this when you are deciding what the HUD shows during play, where each element sits, and when it
appears or hides. Use it before laying out any always-on-screen interface, and when auditing a HUD that
feels cluttered or blocks gameplay.

Tags: `[official]` marks official guidance and `[convention]` marks a design convention.

## Step 1: list what the player needs, then tier it

Write every piece of information and every action the game has. Put each into exactly one tier.

| Tier | Test | Treatment |
|---|---|---|
| 1. Critical real-time | Misreading it for one second loses the fight, race or run | Always visible, largest, highest contrast, near the player's focus, no decoration |
| 2. Frequently referenced | Checked every few seconds | Always visible, smaller, at a consistent edge position |
| 3. Secondary progression | Checked every minute or so | Compact; may collapse to an icon with a badge |
| 4. Contextual | Only matters in a state or place | Hidden by default; appears with its trigger and leaves with it |
| 5. Menu-only | Reference, configuration, long lists | Not on the HUD; one tap away |

If more than about seven readouts are visible during play, something is in the wrong tier. Roblox's own
guidance: most important information first, minimal HUD on mobile, swap contextual buttons by state
`[official]`.

## Step 2: place by zone (landscape phone)

```
+--------------------------------------------------------------+
| Roblox  |        ALERTS / OBJECTIVE / TIMER        |  status  |   top bar: 58 px [measured]
| menu    |        (display only, hard to reach)     |  small   |
+---------+------------------------------------------+----------+
| left    |                                          |  right   |
| rail    |          KEEP CLEAR: the game            |  rail    |   upper third
| (menus) |                                          | (events) |
+---------+                                          +----------+
|                    |                      |                   |
|  THUMBSTICK        |   bottom-centre:     |   ACTIONS         |   lower two-thirds
|  left 40% x        |   hotbar / prompt    |   around JUMP     |
|  lower 2/3         |   (narrow)           |   (70 px phone)   |
+--------------------------------------------------------------+
```

- Top-left belongs to Roblox: menu hit area 44 x 44 at (16, 12), neighbours 36 x 36 `[measured]`.
- Thumbstick capture region: left 40% of the width, lower two-thirds of the height; jump button 70 px on
  screens whose short axis is 500 px or less (120 px above), sitting about 1.5x its size in from the
  right edge `[unverified: archived PlayerModule source]`. Measure the real rectangles in the running
  client when you can.
- Left rail above the thumbstick zone and right rail above the action cluster are reachable and free:
  the usual home for menu and event buttons.
- Top-centre is easy to see and hard to reach: alerts, objectives, timers. No buttons.
- The screen centre is the game. Only transient feedback goes there (damage numbers, a reward moment,
  a crosshair).
- Status that is glanced at rather than touched can sit over the thumbstick zone's upper edge or at the
  bottom-left if it is non-interactive and small. An RPG layout can keep money, level, XP, health and
  energy in a bottom-left cluster on desktop; on a phone that cluster must move
  up or shrink to clear the thumbstick.

Desktop gets more room, not a different logic: the same zones, with key hints on buttons.

## Step 3: contextual visibility

Define states and what each one shows. For example, during a chase every corner HUD
element hides, leaving a top-centre `RUN!!` pill, a pulsing red edge vignette and one bottom-centre drop
button. The state is unmistakable and nothing competes with it.

Rules:
- Each element has an owner state and a hide condition. "Always" must be justified per element.
- Opening a modal hides or dims tier 3-4 HUD and world-space billboards; check whether world
  BillboardGuis draw over modals.
- Cutscenes and round transitions hide prompts; check whether HUD prompts leak into cutscenes.
- Show a resource bar only while it is not full or recently changed, if it is tier 3.
- Buttons swap by state rather than stacking: the treadmill state replaces a toggle with a boost offer
  in the same slot.
- Transitions are fast (0.1-0.2 s) and never block input.
- Alerts queue. Single-slot toasts overwrite each other; use a FIFO queue with about three visible and a
  dwell of at least 2.5 s. Reward text shown only as
  a transient top line is easy to miss.

## Step 4: genre priorities

Competitive shooter / arena (gather references first) `[convention]`:
1. Health and shield. 2. Ammo and reload state. 3. Ability cooldowns. 4. Crosshair and hit confirmation.
5. Objective and match timer, score. 6. Team status, kill feed. Menu-only: loadout, stats, cosmetics.
Keep the centre and the aim path clear; use team colours consistently; no ornament during combat.

Simulator / idle / collection:
1. Primary currency and its rate of change. 2. The current action's meter or progress. 3. Upgrade
opportunity (a badge on the button that leads to it). 4. Immediate reward feedback. 5. Boosts and event
timers. Menu-only: index, settings, full shop. Example layouts: currency stack bottom-left, Index/Shop
buttons on a left rail, pets or eggs drawers on the right, hotbar bottom-centre, event timers
bottom-right.

Racing `[convention]`:
1. Position. 2. Speed. 3. Lap and progress. 4. Upcoming turn or minimap. 5. Boost state. 6. Race status
(countdown, wrong way, final lap). Menu-only: car stats, standings history. Steering and pedals own the
bottom corners on touch; everything else is glance-only at the top.

RPG / action:
1. Health and resource. 2. Skill cooldowns with key or touch hints. 3. Target info. 4. Active quest
step. 5. Level and XP, currency. Menu-only: stats, inventory, map. Example layout: quest card docked
above the menu button, mastery and skill rows `[Z]`/`[X]` bottom-right with locked skills dimmed, a
badge on the Menu button counting unspent stat points.

## Readability over gameplay

- Text on the HUD sits over an unpredictable 3D scene: give it a stroke or a plate. Contrast against the
  world can only be estimated; measure it on screenshots from bright and dark areas.
- Stats do not need boxes. An icon and a stroked number read faster than a framed card and cover less.
- Bars beat numbers for "how much is left"; numbers beat bars for "exactly how many". Critical values
  often need both.
- Keep each element's position fixed. Players learn locations, not labels.
- Use a notification badge (red dot or count) to pull attention to a menu button instead of adding a
  HUD element.

## World-space UI

Prompts, prices and health bars attached to objects are part of the HUD budget. Use distance limits,
fade by distance, and hide them when a modal is open. A world billboard that blocks sightlines for
seconds is a gameplay obstruction.

## Verify

Screenshot the HUD during real play, not on an empty baseplate: in combat, at low health, with a toast
showing, with touch controls on. Check the coverage of the playfield, run the overlap, safe-area and
touch audits on a phone size, then repeat for each defined state.
