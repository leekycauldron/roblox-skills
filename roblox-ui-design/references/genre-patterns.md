# Genre patterns: tycoon, collection, racing, battlegrounds, social

Load this when the game is a tycoon, a collection game, a racing game, a battlegrounds brawler or a
social/roleplay experience. Simulators, competitive shooters and RPGs have their own files.

Tags: `[official]` marks official guidance and `[convention]` marks a design convention.

## Tycoon

Core need: know how much money there is, how fast it grows, and what to buy next.

- HUD: cash and income rate always visible; little else. The world itself is the shop: purchase pads
  and buttons with price billboards `[convention]`.
- Price billboards: item name, price, currency icon; green when affordable, red when not `[official]`.
  Limit view distance and hide them under modals.
- Leaderboard with Money and Money/s can use the native player list. Free, familiar, and already placed.
- Idle return panel: amount earned, time away, free claim, optional paid multiplier.
- Rebirth or prestige: a dedicated panel that states exactly what is lost and what is gained, with a
  confirmation. This is the most expensive misclick in the genre.
- Plot feedback: say why a placement failed. Give the player a reason and a way to recover.
- Mobile: purchase pads are walked onto, so the HUD can be nearly empty; keep any buy-menu buttons on the
  left or right rail.

## Collection

Core need: show what I have, what I am missing, and make getting a new one feel like an event.

- Index: grid with discovered entries, `???` silhouettes for undiscovered, an overall count
  (`Unlocked: 43/134`), per-area counts (`Lake 5/8`), tabs for categories (`World` / `Limited`), and a
  `CLAIM ALL` for milestone rewards. Silhouettes create the pull to complete;
  counts make progress concrete.
- Owned list: rows or cards with name, tier tag and yield (`GOLD Badger GIGANTIC $692/s`), per-item
  actions (`PICK UP`, `SELL`) and a bulk `EQUIP BEST`. Put destructive
  actions (sell) apart from routine ones and confirm bulk sells.
- Capacity shown in the title (`My Animals (4/10)`).
- Empty state written out (`NO ANIMALS IN BACKPACK`) with the action button disabled. Add how to get one.
- Reveal: build-up, reveal, exit. Odds as `1 in N`, letter-by-letter name, `NEW!` badge, tap to continue. Provide skip for repeats.
- Odds: every random purchase lists its outcomes and percentages before buying. See `shop-and-monetization.md` for the rule.
- Rarity: a named tier plus a visual treatment; colour ladders are convention `[convention]`.
- Trading, if present: both offers side by side, a change resets both confirmations, and a final
  countdown before completion `[convention]`.

## Racing

Core need: eyes stay on the road. Everything is glanceable and nothing needs a tap except driving.

| Priority | Information | Typical place `[convention]` |
|---|---|---|
| 1 | Position (`3 / 8`) | Top-left or top-centre, large |
| 2 | Speed | Bottom-centre or bottom-right, big digits; gauge optional |
| 3 | Lap and progress | Top, next to position |
| 4 | Upcoming turn or minimap | Top-right corner, or a track strip |
| 5 | Boost / nitro state | Beside the speed readout and on the boost button |
| 6 | Race status: countdown, wrong way, final lap, finish | Centre, large, brief |

- Touch: steering on the left (stick or left/right buttons), accelerate and brake on the right, boost
  above accelerate. These replace the default thumbstick and jump button, so bind them properly and hide
  the defaults rather than stacking on top of them.
- Digits should not jitter: fixed-width numerals, update a few times a second rather than every frame.
- At speed the screen edges blur into motion; keep text away from the extreme corners and use strong
  strokes.
- States to design: garage, lobby, countdown, racing, wrong way, respawn, finished-while-others-race,
  results. The post-finish state should already show the standings.
- Tablets and consoles: speed and position can grow; do not add more readouts.

## Battlegrounds

Core need: read my moves and their cooldowns instantly; see the fight.

- Move hotbar bottom-centre: numbered slots with icon, key label and a cooldown overlay `[convention]`.
- Health near the hotbar or top-left; an ultimate or mode meter with a clear "ready" state.
- Touch: move buttons on an arc at the right, around the jump button, 64 px or more; dash and block
  nearest the thumb because they are reactive.
- Target or duel indicator, combo counter and damage numbers near the action, small and short-lived.
- Character select: large portraits, a selected state that is more than a colour change, locked
  characters visible with how to unlock them.
- Reaction games need the cue in the world or at the centre (a parry prompt), with the button under the
  thumb. A cue in a corner will be missed.
- Stuns and disables must show on the hotbar (dimmed, with a lock) so presses that do nothing are
  explained.
- Keep ornament out of combat; follow the obstruction rules in `competitive-ui.md`.

## Social and roleplay

Core need: express, find people and things, with almost no HUD.

- Minimal persistent HUD: a few launchers (avatar, homes, vehicles, emotes, phone-style menu)
  `[convention]`. Chat and the player list are native; do not cover them.
- Catalogue screens: category tabs, a grid of items with an owned or price badge, a live preview, and a
  clear try-on versus buy distinction.
- Timed rounds (dress-up, minigames): a large theme and timer banner top-centre, then voting with big
  targets and visible confirmation of the vote cast.
- Voting interfaces: one tap to vote, a selected state, the ability to change until the timer ends,
  results shown with counts not only bar lengths.
- Tone is usually softer: pastel palettes, rounded shapes, lighter strokes `[convention]`. Match the
  game's art.
- Audience is often young: plain wording, no pressure language on purchases `[official]`, generous
  targets, text sizes at the upper end of the scale.
- Privacy and safety controls (who can join, who can interact) belong in an easy-to-find menu.

## Social features observed in project references

Server-wide toasts for rare events (`INSANE LUCK!`) and a crew button on the compass. Broadcasts are effective and cheap; rate-limit them so
they do not bury the player's own feedback.

## Checklist for any of these genres

- Write the tier list from `game-hud-design.md` before placing anything.
- Phone layout first, with native controls shown (or properly replaced).
- Each state of the session designed, including waiting, failing and empty.
- References listed, with a note on what was taken from each.
