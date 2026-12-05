# Simulator, idle and incremental UI

Load this when the game is an incremental simulator, idle tycoon, clicker or pet/egg collector, and you
are designing its HUD, upgrade and hatch flows, or reward feedback. For shop rules also load
`shop-and-monetization.md`.

Tags: `[official]` marks official guidance and `[convention]` marks a design convention.

## Why the genre looks the way it does

The loop is short and repeats thousands of times: act, earn, upgrade. The UI's jobs are to make the
number going up feel good, to show the next affordable upgrade, and to stay out of the way of an action
the player performs constantly. Loud, saturated, chunky styling fits because the world is stylised and
the audience skews young; it also survives a busy 3D background.

## HUD structure

- Show currency and its income rate together.
- Place related stats together with a shortcut to upgrade them.
- Keep two to four clearly labelled menu buttons within reach.
- Offer bulk actions for frequent repeated tasks.

## Mobile adaptation

A bottom-left currency stack and bottom-centre hotbar collide with the thumbstick region and
the jump cluster on a phone. Options:
- Move currency to the top-left strip right of the Roblox controls, or to the left edge above the
  thumbstick region.
- Keep the left rail but start it below the top bar and end it above 1/3 screen height.
- Put the primary repeated action (click, throw, collect) at the bottom-right near the thumb, 72 px or
  more, not in the centre.
- Drawers become full-height sheets from the right edge with a 44 px close button.

## Visual language

- Bold, rounded display type with a dark stroke on every number and label that sits over the world
  `[convention]`.
- Dimensional buttons: fill, darker bottom lip, top highlight, dark outline, visible press travel.
- Colour by role, consistently: green for affordable/claim, gold for premium or "best", red for sell,
  locked or unaffordable, blue for neutral navigation.
- Each currency gets its own icon shape and colour; the number takes the currency's colour or white with
  a stroke.
- Striped or gradient headers on panels (`Welcome Back!`, `Sell Animals`) give each panel an identity.
- Abbreviate large numbers (`160.4M`, `$2T`) and keep the label width stable.

## Rarity

Rarity can be carried by text tags (`GOLD`, `GIGANTIC`), `1 in N` odds, named tiers
(`Legendary` to `Eternal`, `DIVINE`) and model shaders or particles, not by a colour code. The grey/green/blue/purple/gold ladder is a wider genre
convention `[convention]`. Either way: name the tier in text, use a colour as reinforcement, and reserve
motion (shine sweep, rotating rays, particles) for the top tiers so they stay special.

## Upgrade and progression surfaces

- An upgrade row shows: icon, name, current to next value, price in its currency, and one button. Price
  turns red when unaffordable `[official]`; maxed rows go grey with "MAX".
- Affordable upgrades advertise themselves: badge on the launcher, highlight on the row.
- Collection index: grid of entries with `???` silhouettes for undiscovered, a progress count
  (`Unlocked: 43/134`, per-area `Lake 5/8`) and a claim button for milestones.
- Offline return: a `Welcome Back!` panel with the amount, time away, a free claim and an optional paid
  multiplier. Make the free claim the obvious, equal-sized choice.
- Late-game upgrades are bought in bursts: make repeated purchases instant, or under 0.08 s of
  animation.

## Reward feedback

- Currency gain: small pop on the counter, a rolling number (about 1 s, ease-out), optional flying icons from the source to the counter.
- Hatch or reveal: a build-up, then the reveal, then a clear exit. Example sequence: odds counter
  `1 in N` with `LUCKY!` above a threshold, a gauge, letter-by-letter name reveal, tilted `NEW!` /
  `NEW BEST!` badge, `Tap to continue`; burst about 1.5-2.0 s.
- Always allow skip or fast mode for repeat reveals, and never block input longer than the first
  showing needs.
- Toasts for state changes: green success, red failure, yellow guidance, top-centre.

## Common friction

- An error with no reason: `Cannot place egg here!`. Say why and what to do.
- Unexplained gains (`+500M` toasts with no source). Name the source.
- Overlapping toasts; a badge claiming `NEW BEST!` for a worse result. Queue toasts and make labels true.
- A social gate (like, favourite, join) in front of a starter gift: check current
  Roblox policy before building anything similar, and never block play on it.

## Checklist

- Currency and its rate readable in one glance on a 667 x 375 screen.
- Primary action reachable by the right thumb, outside native control zones.
- Every purchase surface shows price, currency and ownership; odds shown before any random purchase.
- Reward animation skippable; repeated upgrades not delayed by animation.
- No more than about four always-visible buttons; the rest behind a menu.
- Art, icons and names are original. Do not reuse another game's mascots, icons or layout wholesale.
