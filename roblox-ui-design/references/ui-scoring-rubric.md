# UI scoring rubric

Load this when you are about to score an interface or write the judgments file for `scripts/generate_report.py`.

The rubric has 12 categories, each 0-100, combined with per-genre weights into one score out of 100. Configuration: `schemas/scoring.json` (copy it and pass `--scoring` to change weights, penalties or categories).

## What the number means

- It is a **heuristic for comparing iterations of the same interface** (before vs after, build 12 vs build 13).
- It is **not** a validated predictor of retention, revenue or conversion, and it does not certify accessibility. Never present it that way.
- Each category says how its score was obtained. The report prints the share of the rubric (by weight) that was actually assessed; an unassessed category is left out of the overall score rather than guessed.

## How categories are scored

| Kind | Score | Categories |
|---|---|---|
| **objective** | 100 minus penalties from audit findings | readability, mobile responsiveness, touch accessibility, screen-space efficiency, runtime performance |
| **mixed** | half measured, half reviewer judgment | gameplay clarity, visual consistency, interaction feedback |
| **subjective** | reviewer judgment from rendered screenshots; findings listed as supporting signals | visual hierarchy, genre appropriateness, navigation efficiency, monetization clarity |

Penalties: error 12, warn 5, info 1 per finding, capped at 30 per rule so one repeated problem cannot zero a category on its own. Runtime performance is "not assessed" without a Play-mode sample. Mobile responsiveness on a single device is flagged as partial.

## Writing the judgments file

Judgments are made by **looking at real screenshots** of the rendered UI (phone first) and, for feedback and navigation, by using the UI in Play. If you did not render it, do not score it: leave the category out.

```json
{
  "visual_hierarchy": { "score": 72, "evidence": "iphone13.png: cash is the largest element as intended, but the three right-rail buttons and the quest card all compete at the same weight; nothing leads the eye to Rebirth when it becomes affordable." },
  "genre_appropriateness": { "score": 80, "evidence": "Matches the reference direction (thick outlines, saturated fills, dimensional buttons from the design brief). Icon set mixes flat and outlined styles." },
  "navigation_efficiency": { "score": 65, "evidence": "Shop is 1 tap, equip-best is 3 taps (Pets > tab > button). Close is top-right on every panel. Gamepad focus not tested." },
  "gameplay_clarity": { "score": 70, "evidence": "…" },
  "visual_consistency": { "score": 75, "evidence": "…" },
  "interaction_feedback": { "score": 60, "evidence": "Press probe: Shop reacts in 0.02s; Claim has no visual change on press." },
  "monetization_clarity": { "score": null, "na": true }
}
```

Rules for judgments:
- Cite the screenshot or probe each score rests on. "Looks good" is not evidence.
- Score against the **agreed visual direction and references**, not personal taste.
- Use `"na": true` only when the category truly does not apply (no purchase surfaces).
- If you could not test something (gamepad, sound), say so in the evidence and score only what you saw.

## Anchors for the judged categories

Use these to keep scores comparable between runs.

**Visual hierarchy** - squint test on the phone screenshot.
- 90+: one clear focal point per screen; a second and third level are obvious; nothing decorative outranks information.
- 70: the right thing is biggest, but several secondary elements compete at equal weight.
- 50: flat hierarchy; the eye has no entry point; important state changes are easy to miss.
- 30: decoration or a minor element dominates; critical information is small or peripheral.

**Genre appropriateness** - against the approved references.
- 90+: weight, colour, shape language, density and motion all match the direction and the audience.
- 70: right direction, with one clear mismatch (e.g. corporate flat buttons in a cartoon simulator, or bubbly chrome on a shooter HUD).
- 50: generic; could belong to any app.
- 30: actively fights the game's art and tone.

**Navigation efficiency** - count taps in Play.
- 90+: every frequent action within 1-2 taps; back/close consistent; nothing is a dead end; focus order sensible.
- 70: frequent actions fine; one buried action or inconsistent close.
- 50: several 3+ tap paths for common actions, or tabs that reset state.
- 30: players can get stuck, or core actions are hidden.

**Gameplay clarity** (judged half) - a mid-action screenshot.
- 90+: the play area is open; tier-1 information is readable in a glance; contextual UI appears only when relevant.
- 70: readable, with something irrelevant always on screen.
- 50: HUD competes with the game; players must hunt for health/ammo/currency.
- 30: UI hides the thing the player is acting on.

**Visual consistency** (judged half) - several screens side by side.
- 90+: one button family, one icon style, one spacing rhythm, colours always mean the same thing.
- 70: consistent within a screen, drift between screens.
- 50: two or more visual languages.

**Interaction feedback** (judged half) - from press probes and play.
- 90+: every press, purchase, reward and error confirms itself visibly (and audibly where sound exists) within ~100 ms; nothing blocks input.
- 70: buttons react; rewards or errors are easy to miss.
- 50: some controls give no feedback, or animations delay the next action.

**Monetization clarity** - every purchase surface against `shop-and-monetization.md`.
- 90+: contents, fetched price, permanent/consumable, ownership, limits and odds are all stated before purchase; no pressure tactics.
- 70: all facts present, some require an extra tap that is not obvious.
- 50: a fact is missing (e.g. permanence) on some offers.
- 0: any deceptive pattern (fake discount, resetting timer, disguised button, undisclosed odds). Fix before anything else.

## Genre weights

Weights (sum 100) shift attention to what matters in the genre: competitive, battlegrounds and racing weight gameplay clarity and readability; simulator, collection and tycoon weight interaction feedback, genre fit and monetization clarity; RPG and social weight navigation. See `weights` in `schemas/scoring.json`. Pass `--genre`; unknown genres use `default`.

## Reporting

`generate_report.py` produces the score table, the reviewer judgments with their evidence, prioritised recommendations (severity, how many devices, category weight), per-device results, measurements with their basis, and the limitations list. Keep all of those sections when you summarise for the user; in particular, do not quote the overall score without its coverage percentage.
