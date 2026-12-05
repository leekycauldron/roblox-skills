# Competitive UI: shooters, arena and PvP

Load this when the game is a competitive shooter, arena fighter or other PvP title where reaction time
matters, and you are designing its combat HUD, lobby or match flow. For battlegrounds-style brawlers see
`genre-patterns.md` as well.

Tags: `[convention]` genre convention without a citable source, `[official]` Roblox or W3C guidance,
`[unverified]` not confirmed.

## Design goal

Every pixel on screen during combat either helps the player make a decision in under a second or it is
in the way. The measure of the HUD is how little attention it takes.

## Priorities during a match

| Priority | Information | Typical place `[convention]` | Why there |
|---|---|---|---|
| 1 | Health, shield | Bottom-left or bottom-centre | Peripheral vision reads a bar's length without a glance |
| 2 | Ammo, reload, weapon | Bottom-right | Paired with the firing hand |
| 3 | Ability cooldowns | Bottom-centre or beside the weapon | Read just before use |
| 4 | Crosshair, hit and kill confirmation | Exact centre | Where the eyes already are |
| 5 | Objective, timer, score | Top-centre | Glanceable, never needs a tap |
| 6 | Team status, kill feed | Top-right or under the score | Lowest urgency |
| Menu | Loadout, stats, cosmetics, settings | Lobby or pause | Not during combat |

On touch the fire, aim, reload and ability buttons take the bottom-right around the jump button, and
the movement stick owns the left 40% of the lower screen. Health and ammo readouts then move up and
inward so thumbs do not cover them.

## Obstruction budget

- Keep a clear central region. A working default: nothing persistent inside the middle 50% of the width
  and 60% of the height except the crosshair and transient hit feedback.
- Panels behind stats are usually unnecessary. Use text with a thin stroke or soft shadow, or a plate at
  low opacity only where contrast needs it.
- Decoration (animated borders, glows, mascots) belongs in the lobby. In combat, motion on the HUD
  should mean something changed.
- Screenshot the HUD over a real fight, on a phone size, and estimate the covered area. If more than
  roughly 15-20% of the screen is HUD during combat, cut. That figure is a working heuristic, not a
  standard.

## Fast recognition

- Shape first, colour second, text last. A cooldown should be readable from its radial sweep before the
  number is read.
- Fixed positions. Never reorder ability slots or move health between modes.
- One meaning per colour: damage/enemy, ally, objective, low-resource warning. Do not reuse the enemy
  colour for a decorative accent.
- Change state in more than one way: low health changes colour and pulses and adds a vignette, so the
  message survives colour-blindness and peripheral viewing.
- Numbers use a monospaced or tabular-width face, or a fixed-width container, so ammo counts do not
  shift the layout.

## Team colours

- Two team colours that differ in lightness as well as hue, so they separate for colour-blind players.
  Red against green is the pair to avoid; blue against orange is a common safe choice `[convention]`.
- Offer "ally/enemy" colouring (your team is always the same colour) and a colour-blind preset.
- Apply the team colour identically to nameplates, score, objective markers, kill feed and the scoreboard.
- Never rely on colour alone `[official: WCAG 1.4.1]`: add an icon shape or a label.

## Ability and cooldown indicators

- States to draw: ready, active, cooling down, no resource, locked, disabled (stunned).
- Cooling down: dimmed icon, radial or vertical wipe, remaining seconds once under about 10 s.
- Ready: full brightness, plus a brief pulse on becoming ready. The pulse is information, so keep it
  even in reduced motion as a brightness change without movement.
- Show the key or button glyph on the slot for the active input type, and swap glyphs when
  `UserInputService.PreferredInput` changes `[official]`.
- Touch ability buttons: 64 px or more for anything used under pressure, 8 px or more apart, arranged on
  an arc around the right thumb, outside the jump button's rectangle.

## Combat feedback

| Event | Feedback | Limit |
|---|---|---|
| You hit | Hit marker at the crosshair, 0.1-0.15 s | No screen shake for ordinary hits |
| You kill | Distinct marker, kill-feed line, short sound | One banner at a time; queue multi-kills |
| You are hit | Directional indicator, brief edge vignette | Do not cover the centre; cap opacity |
| Low health | Persistent edge tint, bar colour change | Must not hide enemies |
| Ability used | Slot press, cooldown starts immediately | Never wait for the server to start the visual |

Avoid full-screen flashes. Anything flashing more than three times in a second is a known risk
`[official: WCAG 2.3.1]`. Screen shake should be small and switchable off.

## Match flow screens

- Lobby: one dominant Play button; mode and loadout secondary. Decoration is welcome here.
- Loadout: grid of items with selected, equipped, locked and owned states that differ by more than colour.
- Round start: countdown top-centre, objective restated in one line.
- Death: killer and cause, respawn timer, and nothing that needs dismissing.
- Spectating: who is being watched, how to switch, time until respawn; hide your own combat HUD.
- Round transition and results: show the outcome within a second, details after. Buttons appear
  immediately; do not make players wait for an animation to requeue.
- Scoreboard: held or toggled, sorted, your row highlighted, team totals at the top.

Check every state above for leftover HUD: ammo counters on the death screen and ability buttons while
spectating are common leaks.

## Readability

- Text over a moving scene needs a stroke or shadow; contrast can only be estimated against the world,
  so test screenshots on the brightest and darkest maps.
- Minimum sizes still apply during combat: keep numbers at 18 px or more on phones.
- Clean sans faces at medium to bold weight; avoid thin weights over gameplay `[convention]`.

## Performance

Combat is when frame time matters most. Update the HUD on change, not every frame; reuse kill-feed and
damage-number instances from a pool; avoid `ViewportFrame`s and large blurred or `CanvasGroup` effects on
the combat HUD. Measure in a real match and report measured numbers only.

## Checklist

- Centre region clear; HUD coverage estimated from a real combat screenshot.
- Health, ammo and cooldowns readable in peripheral vision at 844 x 390.
- Team identity never by colour alone; a colour-blind option exists.
- Touch controls clear of the thumbstick region and jump button, 64 px or more.
- Every match state reviewed: lobby, countdown, alive, dead, spectating, transition, results.
- References gathered and listed; no copied art, names or branding.
