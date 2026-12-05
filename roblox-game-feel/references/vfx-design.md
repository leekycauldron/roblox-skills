# Visual effects design

To build an effect, start from `modules/VfxPresets.luau` and follow `references/vfx-presets.md` (verified textures, recipe rules, screenshot self-check). This page covers what effects are for and how to budget them.

Measure load with `scripts/vfx_audit.luau`. Readability is judged from screenshots and video; use the checklist below and record the outcome as `assessments.visual`.

## Effects are information

Before adding or keeping an effect, name what it tells the player. The useful categories, in priority order:

1. **Danger:** telegraphs and hazard areas the player must react to.
2. **Confirmation:** my action worked (hit, pickup, ability fired).
3. **State:** buffs, cooldown ready, low health, charged.
4. **Ownership:** mine, ally, enemy.
5. **Atmosphere:** everything else.

Higher categories must always win the fight for attention: brighter, higher contrast, on top. Atmosphere must never look like danger. If an effect fits no category it is clutter.

## Timing: anticipation, impact, follow-through

Every strong effect has three beats, the same as animation.

- **Anticipation** (100 to 500 ms): gathering particles, a glow, a ground ring filling. This is the telegraph; its length is a gameplay value.
- **Impact** (1 to 3 frames): the brightest, largest, highest-contrast moment. A single-frame flash or a fast-expanding ring. Short is what makes it punchy.
- **Follow-through** (200 to 800 ms): debris, smoke, fading embers, a decal. Low contrast so it does not hide what happens next.

A common mistake is spending the whole budget on follow-through (lingering smoke) with no sharp impact frame.

## Readability checklist (screenshots at the gameplay camera)

- Can you tell friend from foe effects without relying on colour alone (shape, outline, motion direction)? Roughly one in twelve boys has a colour vision deficiency.
- Are dangerous areas marked on the ground, with a clear edge, before they hurt?
- Is the character's silhouette still visible inside their own effects?
- During the busiest moment (several abilities at once), can you still find your character, your target and the nearest threat?
- Does every effect's colour belong to a small, consistent palette (element, team, rarity) used the same way everywhere?
- Is anything flashing faster than about three times a second over a large area? Avoid it: it is uncomfortable for everyone and dangerous for photosensitive players.
- Do confirmed hits look different from attacks that merely happened?

## Roblox implementation

- **Bursts:** keep emitters disabled and call `ParticleEmitter:Emit(count)`. Reuse the emitter through a pool (`modules/EffectPool.luau`); creating and destroying instances per event causes frame spikes (FX_INSTANCE_CHURN).
- **Client-side:** the server sends one event describing what happened; each client spawns the visuals. Server-created particles and tweens arrive late, look stepped and cost bandwidth (SERVER_DRIVEN_COSMETICS).
- **Caps:** an emitter draws at most about 400 particles per second, 100 on mobile. Design to the mobile number for mobile-first games (EMITTER_RATE_OVER_CAP). Get density from larger particles and flipbook textures, not count.
- **Highlights:** only 31 render at once. Reserve them for gameplay meaning and pool them (HIGHLIGHT_LIMIT). Keep a budget table per game (below).
- **Trails and Beams** are cheap and read well in motion: weapon arcs, dashes, projectiles, tethers. A `Trail` needs its attachments to move through the world; in a treadmill presentation it draws nothing (below).
- **Overdraw:** many large, transparent, overlapping particles are the main GPU cost on phones. Fewer, smaller, more opaque.
- **Lights:** shadow-casting lights on effects are expensive; use `Shadows = false` for transient lights.

## Highlight budget table

The 31 limit is shared by the whole screen, and each feature added later (glowing pickups, danger outlines, hit flashes, a tutorial target) takes from it without knowing about the others. Past the limit some Highlights simply do not draw, and which ones is not yours to choose. So write one table per game in its config or docs, and decide there which things get a Highlight at all:

| User | Category | Most at once | When over budget |
|---|---|---|---|
| obstacle danger outline | danger | 8 (only those on screen) | never dropped |
| hit flash (`flashModel`, `HitFeedback`) | confirmation | 6, pooled | skip the flash |
| pickup glow through walls | state | 12 nearest | farthest lose it; keep the light and sparkles |
| tutorial target | state | 1 | never dropped |

The rows must sum to 31 or less at the busiest moment, with danger and confirmation funded first (the priority order above). Anything that would need dozens (every pickup on a map) gets a cheaper look instead: a ring, a light, particles. Add a row before adding a Highlight to a new feature.

## Treadmill presentation: trails are particles

In a treadmill (the vehicle stays near one spot and the world scrolls past: endless runners, climbing rockets, falling games) the vehicle has almost no world velocity.

- **`Trail` objects draw nothing.** A Trail is built from the path its attachments travel, and here they do not travel. Build the trail from particles thrown opposite to the apparent motion: `EmissionDirection` pointing where the scenery goes, zero or small `SpreadAngle`, `LockedToPart = false`, speed about the on-screen speed. Lifetime then reads as distance along the trail, so the Color, Size and Transparency curves describe the trail from head to tail (a rainbow is a `ColorSequence`, a taper is the Size curve). Budget is rate x lifetime; keep each trail near 100 live particles and scale the rate by quality and speed.
- **Keep it out of the exhaust.** One stream from the nozzle hides behind the engine flame and smoke. Emit from attachments offset to the side (twin streams at the fin or wing tips) and give the trail a higher `ZOffset` than the smoke so it draws in front.
- Speed lines in the same view: the side-view recipe in `references/vfx-presets.md`.
- When progression makes the vehicle many times faster, compress the presentation scale instead of the effects (`references/camera-design.md`).

## Budgets and quality tiers

Give the game three tiers and scale decorative effects only. `FeedbackController:Scale("particles")` returns the multiplier; `EffectPool` applies it.

| Tier | Decorative particle scale | Concurrent pooled effects | Cull distance |
|---|---|---|---|
| Low | about 0.35 | 12 | 80 studs |
| Medium | about 0.7 | 24 | 150 studs |
| High | 1 | 48 | 300 studs |

Telegraphs, hit confirmation and ownership markers are gameplay-critical: mark their pools `critical = true` so they are never scaled down or culled. A player on the low tier must receive the same information as one on high.

`vfx_audit` reports the steady-state particle estimate from always-on emitters (the floor everything else stacks on), the peak during play and the creation rate. Trigger the heaviest moment while it samples, and pair it with `performance_audit` during the same moment.

## Other effect types

- **Movement trails and dust:** tie emission to speed and ground contact; they are the cheapest way to show speed.
- **Environmental reactions:** grass bending, water splashes, debris on impact. Small, local, short-lived.
- **Destruction:** pre-fractured pieces from a pool, anchored after settling; never leave hundreds of unanchored parts simulating (see `physics-interactions.md`).
- **Spawn and elimination:** distinct and short. Elimination is a reward beat for one player and information for everyone nearby.
- **World machines** (a press, a crane, a gate): everyone nearby sees the same wind-up and impact; the player who caused it also gets a personal reward beat on the impact frame. Timing: `network-responsiveness.md`; shake for bystanders: `camera-design.md`; the reward beat: `reward-feedback.md`.
- **Transformation and power-up:** anticipation matters most; hold the build-up, then a sharp reveal frame.
