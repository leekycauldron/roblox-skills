# RPG and action-RPG UI

Load this when the game is an RPG, action-RPG or progression adventure and you are designing its HUD,
stats and skills, quests, inventory, dialogue or onboarding choice screens.

Tags: `[official]` marks official guidance and `[convention]` marks a design convention.

## What an RPG UI must do

RPGs carry more systems than any other genre (stats, skills, quests, gear, currencies, factions), and
the risk is showing all of them at once. The HUD shows the fight; menus hold the build. Progress should
be visible without opening anything.

## HUD layout

- One colour per resource (green health, cyan energy, purple XP), repeated on bar and number. The player
  learns the colour once.
- Bars with numbers: length for a glance, digits for planning.
- The badge on `Menu` turns "you have points to spend" into a pull toward the menu without a popup.
- Key labels on skills teach the bindings in place.
- Locked skills are shown dimmed rather than hidden: the player sees what is coming.
- A zone label for PvP rules explains a rule at the moment it applies.

What does not, in the same footage:
- Reward and level-up messages are plain top-centre text lines and are easy to miss. Level-ups deserve a distinct, brief moment.
- The whole status cluster sits bottom-left, which on a phone is under the thumbstick. This is a desktop
  layout; do not port it unchanged.

## Mobile adaptation (not covered by project references)

- Health and resource bars: top-left strip beside the Roblox controls, or above the thumbstick region.
- Skills: touch buttons on an arc around the jump button, 64 px or more, with cooldown wipes; key labels
  appear only when a keyboard or gamepad is the preferred input.
- Quest tracker: right edge, upper half, collapsible to an icon.
- Menu button: left rail, with the same badge.
- Keyboard-heavy games need every bound action reachable by touch; list the bindings and account for
  each one.

## Menus and conventions

- Menu hub: a 2 x 2 grid (Stats, Items, Close, Shop). Four large targets beat a long list.
- Stats: five rows (Melee, Defense, Sword, Gun, Blox Fruit) each with a yellow `+1` button; padlocks
  replace the buttons at zero points. Add a hold-to-repeat or `+10` for late game `[convention]`.
- Skill mastery: a level with a progress fraction per weapon; unlock thresholds visible.

Inventory `[convention]`:
- Grid of fixed-size slots; rarity as a border plus a named tier in the tooltip; equipped marked with a
  badge, not only a colour.
- Tooltip or detail pane: name, tier, the two or three stats that matter, comparison against equipped
  (green up, red down, with arrows as well as colour).
- Sort and filter above the grid; an empty state that says how to get items.
- Hundreds of items: recycle slot instances while scrolling instead of creating one per item.

Stat blocks: show derived values (damage, health) rather than only raw points, and preview the change
before the player confirms an allocation.

## Quests

- Tracker shows one to three active steps: verb, target, count (`Defeat Bandits 0/5`), and the reward.
- Quest-giver interaction: nameplate and subtitle bottom-centre, stacked choice buttons at the right
  (`Accept` / `Return` / `Nevermind`). On touch, make each choice 44 px or taller
  and put the safe choice last, not adjacent to a purchase.
- A purchase inside dialogue (`$1,000 Purchase`) must state the price on the button and use a confirm
  step for large sums.
- World markers: distinct shape and colour per purpose (quest pad, shop ring, misc ring). Fade them with distance and hide them under modals.

## Onboarding choices

For an initial class choice, show two large cards whose benefits can be compared at a glance.
a single decision, two visually opposed options, consequences stated on the card. To improve on it:
say whether the choice is permanent, provide a selected state that works without hover, and let a
gamepad or tap select and then confirm.

## Combat feedback and conventions

- Melee hit flash of about 0.15 s; chest reward coin fountain of about 1.2 s.
- Damage numbers: brief, near the target, pooled; larger or coloured for critical hits `[convention]`.
- Cooldowns: wipe plus seconds; a short "ready" cue.
- Level up: a centred banner for under 2 s, a sound, and the menu badge. Never block input.

## Visual direction

The tone varies widely across RPGs, from bright anime action to dark and austere `[convention]`. Take
it from the game's world: parchment and metal for fantasy, clean panels for sci-fi, bold colour for
anime action. Whatever the tone, keep resource colours consistent and text readable over the world.

## Checklist

- Combat HUD shows health, resource, skills and target only; everything else is one tap away.
- Each resource has one colour used on its bar, icon and number.
- Unspent points and claimable rewards surface as badges, not popups.
- Every keyboard action has a touch control outside the native control zones.
- Inventory has empty, full, locked and equipped states that are distinct without colour.
- Level-up and quest-complete feedback is noticeable but under 2 s and non-blocking.
- No copied names, icons or art from the reference game.
