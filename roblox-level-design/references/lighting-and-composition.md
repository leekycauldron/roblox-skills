# Lighting and Composition

Load when: setting up or auditing Lighting, Atmosphere and post effects, composing views from spawns and objectives, choosing team or region colours, or fixing characters and projectiles that are hard to see.

## Contents
- Source tags used here
- Priorities
- Value structure
- Focal points
- Contrast budget
- Foreground, midground, background
- Negative space
- Visual rhythm
- Colour for team and region identity
- Roblox Lighting setup
- Shadows and quality levels
- Character and projectile readability
- Tool-checked vs human-checked
- Lighting pass procedure
- Review checklist

## Source tags used here
`[Roblox docs]` (Lighting, Atmosphere, post-processing and performance pages), `[Roblox curriculum]`, `[Shaver/Yang GDC 2018]`, `[Level Design Book]`, `[Blizzard]`, `[WCAG]` are listed in `sources.md`. `[convention]` = standard art and composition practice. `[synthesis]` = this skill's judgment; every number so tagged is a starting point, not a published budget.

## Priorities
Order of importance for a playable map [synthesis]:
1. Players, projectiles and hazards are readable everywhere, on every quality level.
2. Routes and objectives are the brightest or highest-contrast things after those.
3. Regions and teams are distinguishable.
4. Mood and beauty.

A change that improves 4 and harms 1-3 is rejected. Lighting never fixes layout: if a route is ignored in greybox, fix the geometry first.

## Value structure
Value = lightness independent of hue. It carries most of the read at distance and on small screens [convention].

- Plan three to four value groups: dark, mid, light, plus a small accent group. Assign them to roles, e.g. walls mid-dark, walkable floors mid-light, sky light, gameplay accents brightest [convention].
- Keep each group internally close and the groups clearly apart. Mud (everything mid-grey) and confetti (every surface a different value) are the two failures.
- Walkable floor vs wall: keep a consistent value step so the ground plane reads as one shape.
- Test in greyscale: `screen_capture` -> `python scripts/rld.py contrast` (luminance proxies), or desaturate the image. If the route, the objective and a character do not separate in greyscale, colour will not save it for many players.
- Check the darkest and brightest areas of the map separately; exposure is global, so one very bright exterior can crush a dark interior. Balance with Ambient / OutdoorAmbient and ExposureCompensation before adding lights [Roblox docs].

## Focal points
- One primary focal point per composed view (spawn exit, objective approach, vista). A second, weaker one is allowed; more than that and nothing leads [convention].
- Tools that create focus: highest value contrast, saturation accent, isolated shape against plain background, converging lines, framing by a doorway or arch, motion, light pool [Shaver/Yang GDC 2018] [convention].
- The focal point must be something useful: the objective, the next route, a landmark. A beautiful prop at a dead end misdirects.
- Compose from where players actually stand: MapSpawn exits, junction approaches, objective entries, at eye height H above the floor with FieldOfView 70 (vertical) unless the project changes it [Roblox docs].
- Proxy: in the `contrast` output for that view (`local_contrast_grid`, a 6 x 4 grid of screen regions), the intended focal region should rank among the highest local-contrast cells. Human: ask a tester what they looked at first.

## Contrast budget
Contrast is finite; spending it on decor leaves none for gameplay. Allocate it by rank [synthesis]:

| Rank | Element | Allowed |
|---|---|---|
| 1 | Characters, projectiles, hit effects | Highest contrast vs any background they appear on; reserved saturated colours |
| 2 | Hazards, objectives, interactables, pickups | Reserved colours, emissive allowed, motion allowed |
| 3 | Route cues, door frames, landmark tops | Strong value contrast, limited saturation |
| 4 | Walkable surfaces and cover | Clear vs each other, low internal noise |
| 5 | Decor, far background | Lowest contrast, lowest saturation, no neon, no reserved colours |

Rules:
- Neon material, bloom-triggering brightness and particles are rank 1-2 privileges. Decor may use them only when motivated (a sign, a fire) and only if it stays below gameplay elements in the `contrast` proxy.
- Texture contrast counts: a high-contrast floor pattern is noise behind characters. Keep busy patterns off surfaces players are viewed against.
- Re-check the budget after every art pass; clutter creeps.

## Foreground, midground, background
| Layer | Content | Treatment |
|---|---|---|
| Foreground | framing elements near the camera: door frames, pillars, foliage edges | darker or silhouetted, low detail; must not block the play view or the bottom-centre of mobile screens |
| Midground | the play space: floors, cover, objectives, players | clearest values, strongest contrast, most detail |
| Background | skybox, distant buildings, terrain beyond bounds | lighter, cooler, lower contrast via Atmosphere; simple big shapes |

- Depth cue: values lighten and contrast drops with distance (atmospheric perspective). Atmosphere Density and Haze produce this; use it to separate out-of-bounds scenery from playable ground [Roblox docs] [convention].
- Overlap layers so each occludes part of the next; it gives depth without extra detail.
- Background must never contain shapes or colours that could be mistaken for players or objectives.
- Background geometry lives in `Decor` (tagged MapDecor), outside MapBoundary, with collision and queries off.

## Negative space
- Plain areas are functional: they are where players, projectiles and silhouettes are read. Plan them; do not fill them [convention].
- Behind common fight positions and along long sight lines (see `long_sightline` findings and the sight heatmap SVG), keep backdrops calm: large flat value, low texture contrast.
- Leave clear sky or plain wall behind high ground where enemies appear, so `dominant_position` occupants are visible rather than hidden in roof detail.
- Detail goes where players are not looked at: above head height, corners, behind boundaries, at rest spots.
- Proxy: the clutter measure from `contrast` (visual.edge_density) on views along the main sight lines should be lower than on rest-area views. Human: can a tester spot a stationary character within a second?

## Visual rhythm
- Repeat elements at a regular interval (pillars, lights, windows, floor seams), then break the repeat to mark something important: an exit, an objective, a hazard [convention].
- Alternate light and dark along a route (pool, gap, pool) to give pace and to measure distance.
- Tighten the interval approaching a decision or hazard; widen it in downtime.
- Avoid accidental rhythm: evenly spaced identical props across a whole map read as generated. Vary cluster size and spacing outside deliberate sequences (see `environmental-art.md`).
- Align rhythm to the kit bay width so it costs no extra pieces (see `architectural-design.md`).

## Colour for team and region identity
- Build the palette as: 1 dominant neutral range for most surfaces, 1 secondary, a small accent set. Many artists start from roughly 60/30/10 by area [convention].
- Team colours: choose a pair that differs in hue **and** value and stays distinct for common colour vision deficiencies; avoid equal-lightness red/green. Add a non-colour cue (shape, pattern, icon) [convention].
- Warm vs cool is a robust way to separate mirrored halves or attack/defend sides [Blizzard]; the Roblox sample mirrors its halves and marks them with team colours [Roblox curriculum].
- Environment team colour goes on large calm surfaces near bases at reduced saturation; full saturation is kept for characters and objective state so the environment never camouflages a team [synthesis].
- A team must not blend into its own base: check each team's character colours against its home palette and the enemy's ("Character and projectile readability").
- Region colours: one hue family per region, shifted in value between adjacent regions; reserved colours (hazard, interactable, each team) never appear as region colours.
- Coloured light tints everything, including characters. Keep strongly coloured lights local and check character readability under them.
- Saturation: environments mostly low to medium; saturation rises with gameplay importance.

## Roblox Lighting setup
Keep each map's values as a stored preset so maps can be swapped: a theme file (`templates/themes/<theme>.json`) holds one, and the `polish_pass` tool (WRITES: needs the user's go-ahead) applies it to the Lighting service, adds `RLD_<Class>` effect instances under Lighting and returns the previous values in `stats.lighting_changed`. The map convention (`Gameplay`, `Decor`, `Markers`, `Boundary`) has no Lighting folder. Verify with `screen_capture`.

**Lighting service** [Roblox docs]
- `Lighting.Technology` is deprecated; use `LightingStyle` (Realistic or Soft) together with `PrioritizeLightingQuality`. Do not write guidance or scripts against the old Technology enum.
- Practical choice [synthesis]: Realistic when the map relies on local lights, contrast and shadowed mood; Soft when it wants even, forgiving, stylised light. Capture the same view under both before deciding; do not assume from the names.
- Core fields to set deliberately: ClockTime / GeographicLatitude (sun direction: aim it so main routes are side-lit, not flat front-lit or fully backlit), Brightness, Ambient and OutdoorAmbient (floor for shadow darkness), ColorShift_Top / ColorShift_Bottom, EnvironmentDiffuseScale / EnvironmentSpecularScale, ExposureCompensation, GlobalShadows, ShadowSoftness.
- Never leave Ambient at black for a gameplay map: with shadows on, unlit interiors become unreadable [synthesis].

**Atmosphere** [Roblox docs]
| Field | Effect | Gameplay note |
|---|---|---|
| Density | amount of airborne particles; how fast distance fades | sets effective view range; check against sight.longest so intended long fights are still visible |
| Offset | how much the skybox shows through vs is covered by the atmosphere colour | controls horizon silhouette of landmarks |
| Color | tint of the air | should support, not fight, region colours |
| Decay | hue away from the sun when Haze/Glare are active | mood only |
| Glare | glow around the sun | can blind a team facing the sun: check both sides |
| Haze | haziness above the horizon and into the distance | lowers background contrast; good for depth |

Fog-like density must be symmetric in effect for competitive maps: compare captures from both teams' approaches.

**Post effects** [Roblox docs] (children of Lighting or Camera)
| Effect | Use | Risk |
|---|---|---|
| BloomEffect | glow on bright / neon surfaces | hides projectiles and hazards inside glow; keep modest |
| ColorCorrectionEffect | brightness, contrast, saturation, tint | crushed blacks or over-saturation reduce readability |
| ColorGradingEffect | tone-mapping preset | changes all tuned values; set early, not last |
| SunRaysEffect | light shafts from the sun | obscures one viewing direction |
| DepthOfFieldEffect | distance blur | avoid in gameplay cameras; fine for menus and cutscenes |
| BlurEffect | full-screen blur | UI states only |

Set post effects before fine-tuning colours, then re-run `contrast`.

**Local lights** [Roblox docs]
- PointLight, SpotLight, SurfaceLight. Light Range is capped by the engine (documented as 120 studs in the Lighting docs; confirm the per-light maximum in Studio); larger pools need several lights or emissive surfaces. `polish_pass` never sets Range above 60.
- Roblox publishes no light-count budget; treat counts as a per-project heuristic and measure with `python scripts/rld.py perf` and in-engine profiling [Roblox docs].
- Shadow-casting local lights cost more than non-shadowing ones; enable Shadows only on the few lights that define a space [synthesis].
- Every light has a visible source (fixture, window, fire) in `Decor`.
- Avoid partial transparency on large surfaces; it is called out as a rendering cost [Roblox docs]. Prefer opaque or fully transparent.

## Shadows and quality levels
Shadows are not rendered below graphics quality level 4 [Roblox docs]. Many devices run there, especially phones. Therefore:

- Gameplay must not depend on shadows: no "hide in shadow" stealth, no hazards or enemies telegraphed only by their shadow, no puzzle solved by shadow shape.
- Navigation must not depend on shadows either: light/dark guidance needs surface colour, emissive material or geometry backing it (see `wayfinding.md`).
- Dark areas must be dark by material and ambient settings if darkness matters, and equally dark for all players.
- Fairness: an area where a high-quality client sees deep shadow and a low-quality client sees flat light gives one of them an advantage. Capture both and compare.
- Audit at minimum two settings: lowest quality level and highest. Run `contrast` on both sets; any view that passes only on high fails.

## Character and projectile readability
- Measure against real content: put the actual character rigs, team colours and projectile effects in the scene, not a grey dummy.
- For each main fight position and each long sight line, capture a character standing against the typical backdrop at the typical engagement distance (use sight.longest for the worst case).
- Proxy: compare luminance of the character region with the surrounding backdrop with `contrast --pair x,y,w,h:x,y,w,h` (per-pair `contrast_ratio`; the lowest is visual.character_contrast_min). The WCAG contrast ratio, (L1 + 0.05) / (L2 + 0.05) on relative luminance, is a convenient way to express it; WCAG's 3:1 and 4.5:1 levels were set for UI and text, so using about 3:1 as a floor for characters is a heuristic, not a standard [WCAG] [synthesis].
- Avatars vary: players wear any colours. Readability must come from the backdrop being calm and mid-value (so both dark and light avatars separate) plus any team outline, highlight or nameplate the project adds [synthesis].
- Projectiles: bright, saturated, with a trail or shape that is unique among map effects; never the same colour as ambient particles, neon decor or sky. Check against the brightest backdrop (sky, emissive walls) and the darkest.
- Remove camouflage: no foliage, particle or prop at character scale and character colours inside fight spaces.
- Motion noise (swaying foliage, flicker, animated textures) near sight lines masks player movement; keep it out of rank 1-4 areas.
- Human test is mandatory: time-to-spot a stationary and a moving character on a phone, both teams, both quality levels.

## Tool-checked vs human-checked
| Automated proxy | Needs human perception testing |
|---|---|
| Mean luminance, RMS contrast, dark / bright share (`contrast`) | Whether the mood is right |
| Local contrast / clutter proxy per view (`contrast`) | Where the eye actually goes first |
| Character-vs-backdrop luminance ratio from staged captures | Time-to-spot in live play with real avatars |
| Same view at low vs high quality, shadows on/off | Whether either setting feels unfair |
| Team A vs team B approach captures compared | Whether glare or tint annoys one side |
| Script audit: light Range within the engine cap, lights have a fixture, reserved colours unused in decor | Whether lighting looks motivated |
| View range vs sight.longest under current Atmosphere | Whether distant targets are identifiable, not just visible |

`contrast` needs Pillow and reads screenshots only: it knows nothing about meaning. Treat results as flags to inspect.

## Lighting pass procedure
1. Freeze layout and architecture; save baseline captures from all spawn exits, junction approaches, objective entries.
2. Set LightingStyle, sun direction, ambient levels, Atmosphere; capture; fix value structure in greyscale.
3. Set post effects; re-capture.
4. Place local lights for nodes, thresholds and objectives; then mood lights.
5. Stage characters and projectiles; run the readability captures at both quality extremes.
6. Run `contrast` across the full capture set; resolve flags by rank in the contrast budget.
7. Human pass on desktop and phone; record what testers looked at and missed.
8. Store the preset as a theme JSON (or a project-owned preset the map loader applies); note chosen values' location, not copies, in the map notes.

## Review checklist
- [ ] Do route, objective and a staged character separate in a greyscale capture of every key view?
- [ ] Is there one clear, useful focal point per composed view, confirmed by the `contrast` proxy?
- [ ] Are neon, bloom-level brightness and particles limited to gameplay-ranked elements or clearly motivated sources?
- [ ] Are backdrops behind common fight positions and long sight lines calm and low-clutter?
- [ ] Do team colours differ in value as well as hue, with a non-colour cue, and does neither team blend into either base?
- [ ] Are hazard, interactable and team colours absent from decor and region palettes?
- [ ] Is `LightingStyle` (not the deprecated Technology) set deliberately, with Ambient above black?
- [ ] Does Atmosphere leave targets visible at sight.longest, equally from both teams' approaches?
- [ ] Are all local lights within the engine's Range cap (confirmed in Studio), each with a visible source, and shadow-casting ones few?
- [ ] Does every gameplay and navigation cue still work with shadows off at low quality?
- [ ] Do staged character and projectile captures pass the luminance-ratio heuristic at the worst backdrop and distance?
- [ ] Were captures compared at lowest and highest quality and from both sides?
- [ ] Has a human done a time-to-spot test on a phone?
- [ ] Is the lighting preset stored as a theme JSON or project preset, with the previous Lighting values recorded?
