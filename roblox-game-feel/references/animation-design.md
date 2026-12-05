# Animation design

Measure what plays with `scripts/animation_audit.luau`; judge how it looks from captured video. Tools catch broken and misconfigured animation; they cannot see whether a pose is good.

## What to look for in video

Record the action at 60 FPS through the MCP's video capture and step through it.

- **Anticipation:** is there a readable wind-up before the action, proportional to its power? A punch with no pull-back looks weak and gives opponents nothing to read.
- **Clear key pose:** at the moment of impact, does the silhouette read from the gameplay camera's angle and distance?
- **Follow-through and recovery:** does the motion overshoot and settle, or stop dead?
- **Timing against gameplay:** does damage land on the visual contact frame? Compare the animation's hit marker time with `combat_audit` damage times.
- **Transitions:** popping between idle, run, jump and attack; a blend that drags a limb through the body.
- **Foot sliding:** feet moving faster or slower than the ground. Run playback speed should scale with actual speed.
- **Clipping:** weapons through the body, arms through accessories, at the default avatar scale and at large and small scales.

## Roblox specifics

- **Priorities**, lowest to highest: Core, Idle, Movement, Action, Action2, Action3, Action4. Locomotion sits at Core to Movement. Attacks and abilities belong at Action or above or the walk cycle will override them. Use Action2 to Action4 for upper-body overlays that must beat a full-body Action.
- **Load through the Animator:** `humanoid:WaitForChild("Animator"):LoadAnimation(animation)`. `Humanoid:LoadAnimation` is deprecated and can break replication.
- **Fade time:** `track:Play(fadeTime)`. Default 0.1 s. Use 0.03 to 0.08 for attacks so they start promptly without popping; 0.15 to 0.3 for relaxed transitions.
- **Markers:** add named markers in the animation editor and connect with `track:GetMarkerReachedSignal(name)`. Use them to time hit windows, footsteps, swooshes and effects, so retiming the animation retimes everything. Markers are client-side timing signals; they do not validate anything on the server.
- **Speed:** `track:AdjustSpeed`. Scale attack speed with stats by adjusting speed, and scale hit-window timing with it automatically if windows come from markers.
- **Ownership:** an animation only loads in places owned by the same user or group that owns the asset. A track that "plays" with `Length == 0` is this problem (ANIMATION_NOT_LOADED).
- **Replication:** animations played on a client-owned character's Animator replicate to others automatically. Play attack animations on the owning client immediately; do not round-trip through the server to start them.
- **Server Authority mode:** at most 8 playing tracks per Animator; do not cache track references across simulation frames.

## Combat animation breakdown

Author and document each attack as data, not just an asset:

| Phase | Purpose | Typical share of a light attack |
|---|---|---|
| Startup | telegraph; no hitbox | 20 to 35% |
| Active | hitbox live | 10 to 20% |
| Recovery | committed, punishable | 45 to 65% |

Mark which part of recovery can be cancelled into which actions (dodge, next combo hit). Keep the table next to the code that reads the markers so designers can tune without opening the animation.

## State machines

For anything beyond the default Animate script, use an explicit state machine: states (Idle, Run, Jump, Fall, Land, Attack1, Stunned), allowed transitions, and per-transition fade times. One module owns which track plays; gameplay code requests a state. This removes the two commonest bugs: two systems fighting over the same track, and looping Action tracks that never stop (masking locomotion). Keep it small; a table of states and a `SetState` function is enough for most games.

## Findings from the tool

| Finding | Meaning | Fix |
|---|---|---|
| ANIMATION_NOT_LOADED | track has no keyframes | re-upload under the place's owner; check Output |
| ONE_SHOT_ANIM_LOW_PRIORITY | action at Core or Idle | set Action priority |
| MOVING_WITHOUT_LOCOMOTION_ANIM | character slides | restore Animate; stop stuck Action loops |
| ACTION_ANIM_ZERO_FADE | pops in | `Play(0.05)` unless the pop is the style |
| ANIMATION_MISSING_ID | empty asset id | assign or delete |
| ANIM_TRACK_LIMIT | 8 tracks under Server Authority | stop finished tracks |

Missing animations (an action with no animation at all) show up indirectly: `combat_audit` ATTACK_NO_ANIMATION, or `input_latency_audit` inputs answered only by sound or effects. List each player action and check it has one.
