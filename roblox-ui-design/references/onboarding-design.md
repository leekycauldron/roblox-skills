# Onboarding design

Load this when you are designing or auditing the first minutes of play: loading, first-time join,
tutorials, hints, first choices, and the returning-player experience.

Tags: `[official]` marks official guidance and `[convention]` marks a design convention.

## Goal

Get the player to perform the core action and receive its reward as fast as possible, learning by doing.
Text explains only what the world cannot show. Roblox players arrive from a thumbnail with no manual and
often cannot or will not read a paragraph.

## The first five minutes, as a sequence

| Moment | What the UI does | Avoid |
|---|---|---|
| Loading | Branded screen, real progress or an honest indeterminate spinner, one tip | A fake progress bar; long forced waits after assets are ready |
| First frame of control | Almost empty HUD; one clear objective marker or prompt | The full HUD, a shop popup, a reward modal stack |
| First action | A prompt at the place of action, with the input for this device | A text box describing the action elsewhere on screen |
| First reward | Unmistakable feedback: number pops, sound, short celebration | A silent counter change |
| First upgrade | Point at the button, wait for the tap | Auto-opening menus the player did not ask for |
| First choice (class, side) | A dedicated screen with consequences stated | A permanent choice presented as casual |
| Free play | Remaining HUD elements appear as their systems unlock | Everything unlocked and blinking at once |

## Progressive disclosure

- Start with tier 1-2 HUD only (see `game-hud-design.md`). Reveal each further element when the player
  first needs it, with a brief highlight.
- Unlocks are onboarding: show locked features dimmed with a requirement so players know they exist.
- One new concept at a time. If two systems unlock together, stagger them.
- Returning players skip all of this: store completion per step on the server, and never replay the
  tutorial for a returning account.

## Prompts and hints

- Put the prompt where the action is: a world-space marker on the object, an arrow on the button.
  A world prompt can use a circular keycap with a radial fill ring for hold actions.
- Show the input for the active device. `E` on keyboard, a tap target on touch, a button glyph on
  gamepad; switch when `UserInputService.PreferredInput` changes `[official]`. Desktop examples can use
  keyboard prompts only; mobile equivalents are a gap you must fill, not copy.
- One instruction, under about eight words, verb first: "Tap to throw".
- Use a distinct colour for guidance and errors, and describe the action the player can take.
- A hint stays until the action is done, not for a fixed time. Then it leaves and does not return.
- Highlighting a control: dim the rest lightly or pulse the target. Never block the whole screen for
  something the player could just do.
- Players progress through text at their own pace `[official: Game Accessibility Guidelines]`. No
  auto-advancing dialogue.

## First choices


Why it works: one decision, two options that look different, a concrete consequence on each card.
What to add:
- State permanence ("You can change this later in Settings" or "This is permanent").
- A selected state and a separate Confirm, so a mis-tap on touch is recoverable.
- Do not rely on hover to reveal information; touch has none.
- A sensible default or a "recommended for new players" tag when one option is harder.

## Tutorials

- Prefer a guided first loop in the real game over a separate tutorial room.
- Every step has: a goal, a pointer, a completion condition, and a skip.
- Skip is always available and never punished. A returning or experienced player should be playing
  within seconds.
- Do not gate the tutorial on purchases or social actions. A starter gift locked behind like, favourite
  and join steps was observed; check current Roblox policy before considering it,
  and keep it out of the critical path.
- Avoid tutorial text colliding with other UI: reserve a dedicated region for the overlay. Place tutorial overlays in a dedicated layer and keep them clear of quest text.
- Test with the HUD in its tutorial state at phone size; overlays that fit on desktop often cover the
  control they point at.

## Returning players

- Greet with what changed while away: earnings, completed timers, new content. Example: a `Welcome Back!`
  panel with amount, time away and a claim.
- One panel, one tap to dismiss. Queue further notices behind it; do not stack modals.
- Daily rewards and event notices wait until the first panel is closed, and never cover the controls
  during play.
- Restore the HUD state they had: unlocked elements stay unlocked.

## Empty and error states are onboarding too

- An empty inventory says what goes here and how to get the first item.
- An insufficient-currency tap says how much is missing and where to earn it.
- A failed action gives the reason. `Cannot place egg here!` with no reason was recorded as friction.
- Unexplained numbers teach nothing: label the source of every gain.

## Monetization during onboarding

- No purchase prompts before the player has completed the core loop at least once.
- A starter pack can be offered after the first session goal, in the shop and via a badge, not as an
  interrupting modal.
- Roblox guidance: avoid high-pressure wording, particularly with young audiences `[official]`.

## States to validate

First-time join; returning player; join mid-round; skip pressed at each step; death or respawn during a
tutorial step; disconnect and rejoin mid-tutorial (resume, do not restart); device rotation or input
change while a prompt is showing; a toast arriving during a tutorial overlay.

## Measuring

Onboarding quality is judged by funnel data, which this skill cannot see from the UI. If an analytics
capability is available, define a step funnel (joined, first action, first reward, first upgrade,
tutorial complete) and review drop-off there. Otherwise say plainly that the design is unvalidated
against real players.

## Checklist

- Time from control to first reward is short and was actually timed in a playtest.
- The first screen shows one objective and almost no HUD.
- Every prompt names the right input for the device and sits at the point of action.
- Skip exists; returning players never see the tutorial again.
- Permanent choices say they are permanent and require a confirm.
- No purchase or social gate on the critical path.
- All states in the validation list were exercised on a phone size.
