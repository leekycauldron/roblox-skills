# Wayfinding

Load when: players get lost, routes or regions look alike, hazards or walkable surfaces are misread, or a map must be navigable at high speed or on a small mobile screen.

## Contents
- Source tags used here
- Goal and failure signs
- Lynch's five elements applied to a map
- Landmarks at three scales
- Route differentiation
- Colour-coded regions
- Lighting-guided navigation
- Affordances vs signifiers
- Walkable vs non-walkable readability
- Hazard visibility
- Navigation at high speed
- Small mobile screens
- Tool-checked vs human-checked
- Wayfinding audit procedure
- Review checklist

## Source tags used here
`[Lynch]` The Image of the City (via summary), `[Level Design Book]` wayfinding page, `[Shaver/Yang GDC 2018]`, `[Norman]`, `[Appleton]` (prospect-refuge, concept only), `[BotW CEDEC 2017]`, `[Blizzard]`, `[Roblox docs]`, `[Roblox curriculum]`, `[Hoober]`, `[WCAG]` - all in `sources.md`. `[convention]` = widely used practice. `[synthesis]` = this skill's judgment; tune the numbers.

## Goal and failure signs
Goal: at any moment a player can answer "where am I, where is the objective, which way is my side, what can I stand on, what will hurt me" from the 3D view alone, without a minimap or text [Level Design Book].

Failure signs: players stop and rotate the camera at junctions; new players follow others; routes are described by trial ("the other left"); `telemetry` shows idle clusters at junctions, repeated backtracking, or one route unused although `analyze` rates it viable.

## Lynch's five elements applied to a map
Lynch found that people build a mental image of a city from five element types [Lynch]. Give every map all five, deliberately.

| Element | In a Roblox map | Design action | Proxy check |
|---|---|---|---|
| Paths | routes, lanes, roads, corridors | make main paths continuous in floor material and width; minor paths visibly lesser | key routes in the `analyze` report; space.route_diversity_min |
| Edges | walls, cliffs, water, map boundary, team lines | make edges continuous and obviously impassable or obviously crossable | MapBoundary coverage (`boundary_check`); `player_trap`, `unreachable_marker` |
| Districts | regions with one identity (team base, mid, zone 3) | one palette + material + shape family per district; change all three at the border | region colour separation via `contrast` on captures |
| Nodes | junctions, plazas, objective rooms, hubs | make nodes larger, brighter and more distinct than the paths that feed them | regions in the `analyze` connectivity graph (space.regions); space.chokepoints |
| Landmarks | unique visible objects | place per "Landmarks at three scales" | raycast visibility from markers |

Legibility test [Lynch, adapted]: after two sessions, can a playtester sketch the map with its districts and landmarks in roughly the right relation? If not, an element type is missing or ambiguous. Human test only.

## Landmarks at three scales
| Scale | Seen from | Job | Example forms | Count guide [synthesis] |
|---|---|---|---|---|
| Global | most of the map, above the roofline | compass: which way is mid, which side is mine | tower, mountain, giant tree, beam of light, moon side | 1-3, mutually distinct and asymmetric |
| District | anywhere inside one region | "I am in region X" | a unique building, statue, coloured structure | 1 per district |
| Local | one room or junction | choose at this junction; call out positions | a crate stack colour, sign, broken wall, vehicle | 1 per junction or pocket |

Rules:
- Landmarks must be unique in outline, not only in colour (see silhouette in `architectural-design.md`).
- Place global landmarks off the axis of symmetry or make them asymmetric, so mirrored maps still give direction [synthesis].
- Skyline landmarks are the primary orientation aid on open maps and tracks [sources.md sections 7, 8]. Large shapes that partly hide what is behind them also create pull: players move to see around them, and one reveal can lead to the next [BotW CEDEC 2017].
- Streaming: a client only has instances inside its streamed radius (StreamingTargetRadius default 1024 studs) [Roblox docs]. A global landmark farther than that can be missing on the client; set its model's ModelStreamingMode to Persistent or bring it closer, and test on a client, not in Edit mode.
- Light as landmark: light Range is capped by the engine (documented as 120 studs in the Lighting docs; confirm the per-light maximum in Studio) [Roblox docs]; a "beacon" must be a large emissive or neon shape or a beam mesh, not a far light.

Automated visibility check: via `execute_luau`, cast rays from sample eye points (H above each MapSpawn, MapObjective and junction marker) to several points on each landmark; report the share of sample points with an unobstructed ray. Rays max 15,000 studs; exclude decor that does not block view [Roblox docs]. Target [synthesis]: every spawn exit sees at least one global landmark; every junction sees a local or district landmark.

## Route differentiation
Parallel routes that look the same are learned slowly and called out badly. Differentiate each route on at least two channels [synthesis]:

| Channel | Options |
|---|---|
| Enclosure | indoor / outdoor / covered / underground |
| Elevation | high / ground / low |
| Material and floor | metal / wood / grass / water edge |
| Colour temperature | warm lit / cool lit |
| Width and ceiling | tight / broad |
| Sound and motion | machinery, water, wind (not covered by tools) |
| Named local landmark | the thing players will call it |

- Mirrored team sides: keep geometry mirrored for fairness, differ in colour temperature, signage and landmark so a player knows which half they are in [Blizzard] [Roblox curriculum].
- At each junction the exits must look different from each other from the approach direction; check with a `screen_capture` from the approach marker.
- Main route reads as main: widest, best lit, continuous floor. Flanks read as secondary on purpose.

## Colour-coded regions
- One hue family per district or team, applied to large surfaces at low-to-medium saturation and to accents at high saturation [convention].
- Limit to what players can name: about 4-6 distinct region colours per map [synthesis].
- Do not encode meaning by hue alone. Pair colour with a value (lightness) difference and a shape or pattern, because a share of players have colour vision deficiency and phone screens vary [convention]. Red vs green of equal lightness is the classic failure.
- Reserve colours: one hazard colour, one interactable colour, team colours. Never reuse them for decor (see `lighting-and-composition.md` contrast budget).
- Team-coloured geometry belongs at decision points (junctions, spawn exits, objective frames), not everywhere.
- Proxy: `python scripts/rld.py contrast` on a capture of each region (compare visual.mean_luminance and visual.colourfulness), or `--pair x,y,w,h:x,y,w,h` for two patches inside one capture. Human: ask testers to name the region from a random screenshot.

## Lighting-guided navigation
- Players tend to move toward the brighter, higher-contrast part of the frame and toward framed openings [Shaver/Yang GDC 2018]. Light the destination and the next decision, not the dead end.
- Use a light pool at each node, a darker stretch along the path, and a visible bright target at the end of long corridors [convention].
- Motivated sources: place a visible fixture, window or opening wherever a guiding light is used.
- Do not depend on shadows for guidance or gameplay: shadows are disabled below graphics quality level 4 [Roblox docs]. Guidance must survive with shadows off; use surface colour, emissive materials and geometry too.
- Local light Range is capped by the engine (documented as 120 studs; confirm in Studio) [Roblox docs]; long-range pull must come from sky contrast, emissive surfaces or silhouettes.
- Refuge and prospect: people prefer positions with a view out and cover behind [Appleton]. Dim, enclosed pockets with a lit view read as safe waiting spots; use this for spawns and downtime pockets, avoid it where camping is unwanted [synthesis].
- Proxy: `contrast --pair` on a capture from the approach point (exit patch vs its surround; `local_contrast_grid` shows where contrast sits); the intended exit should be among the brightest / highest-contrast regions. Human: watch where first-time players go.

## Affordances vs signifiers
An affordance is what the player can actually do with an object; a signifier is the perceivable cue that tells them so. Designers mostly control signifiers [Norman].

| Case | Result | Fix |
|---|---|---|
| Affordance + signifier (climbable and looks climbable) | correct | keep consistent everywhere |
| Affordance, no signifier (hidden route) | unused, or a "secret" | add a cue, or accept as secret on purpose |
| Signifier, no affordance (door frame that does not open, ledge that looks reachable) | frustration, perceived bug | remove the cue: board it, raise it, fence it |
| Inconsistent signifier (same cue, different behaviour) | distrust of all cues | one cue = one meaning, map-wide |

Build a **signifier table** per map and keep it in the map notes: jumpable ledge, climbable surface, breakable, interactable, one-way drop, bounce pad, boost, kill surface, safe zone - each with one colour/material/shape rule. Apply it with tags and attributes on `Gameplay` parts so a script can audit that every tagged instance uses its assigned look.

## Walkable vs non-walkable readability
- Floors that are routes share a small set of materials and a value range; non-walkable tops (roofs, decor ledges) use a different material, slope or a visible barrier [convention].
- MaxSlopeAngle defaults to 89 deg, so steep faces are physically walkable unless the project changes it [Roblox docs]. If a slope should not be a route, block it (MapBoundary volume, overhang, height above jump reach) rather than trusting the angle.
- Edges of walkable surfaces get a contrasting lip or trim so gaps and drops read from above and at speed [synthesis].
- Reachable-looking places must be reachable or visibly blocked. `mobility_shortcut` lists key routes one archetype covers far faster than the base archetype (often an unintended jump or ability line); `unreachable_marker` / `archetype_blocked` list intended places that cannot be reached; `boundary_check` (Studio) lists escapes from the intended bounds.
- Out-of-bounds must look out-of-bounds before the player hits the invisible wall: fence, cliff, water, density change. Invisible walls across apparently open ground are a readability failure [Level Design Book].
- Decor must not look like cover or a platform if it does not collide (and the reverse). Audit: every MapDecor part has collision off; every colliding part is under `Gameplay`.
- Jump gaps: makeable and non-makeable gaps should differ clearly in size, with a buffer around the reach from `metrics` [synthesis].

## Hazard visibility
- One reserved hazard language (colour + pattern + shape + motion or glow), used for nothing else [convention].
- Visible before commitment: the hazard must be on screen for at least the reaction window before contact. Required preview distance = approach speed x chosen reaction time. Example at WalkSpeed 16 with a 1.5 s window: 24 studs [synthesis].
- Contrast against its own background, in the worst lighting state of the map, with shadows off. Proxy: `contrast` on a capture from the approach point, hazard region vs surround. The WCAG contrast-ratio formula is a usable luminance proxy for comparing two patches; it was defined for text and UI, so treat any threshold borrowed from it as a heuristic [WCAG] [synthesis].
- Lethal, damaging and harmless-fall drops look different from each other ("Walkable vs non-walkable readability", and fall classes in `design-fundamentals.md`).
- Do not hide hazards with particles, bloom or fog. Timed hazards telegraph their state by shape or position, not colour alone.

## Navigation at high speed
Applies to vehicles, sprint/dash movement, slides, launch pads.

- **Preview distance scales with speed**: distance = speed x preview time. Pick the preview time from playtests (start around 1.5-2 s for a turn decision) [synthesis]. At 16 studs/s that is 24-32 studs; at 100 studs/s it is 150-200 studs, beyond the engine's cap on light Range (documented as 120 studs; confirm in Studio), so use large shapes, emissive chevrons and skyline cues [Roblox docs].
- **Scale cues up and simplify**: fewer, larger signs; repeat direction cues in a rhythm before a turn; the cue sequence tightening signals a sharper corner [convention].
- **Edges must be continuous** at speed: barriers, kerbs or colour bands along both sides; a gap in the edge reads as an exit.
- **Sight line through the turn**: avoid blind crests followed immediately by a decision; if a `screen_capture` from the approach marker at eye height cannot see the next cue, add a taller cue.
- **Streaming**: fast movers outrun stream-in; keep route-defining geometry simple and consider Persistent models for cues that must exist [Roblox docs].
- Track width, corner radius and racing line: `python scripts/rld.py racing`.

## Small mobile screens
Most Roblox users play on mobile, and the bottom corners of the screen are reserved for the thumbstick and jump button [Roblox docs]. Thumbs also cover part of the screen in common grips [Hoober].

- Assume the lower-left and lower-right of the view are hidden. Critical cues (next route, hazard, objective) must read in the upper two-thirds and centre.
- Size cues by screen share, not studs: capture at a phone aspect ratio and downscale to a phone-sized image; a cue that disappears in the downscale fails. Proxy: `contrast` on the downscaled capture. Human: test on a real phone outdoors or at low brightness.
- Prefer value contrast and big shapes over thin lines, small text and subtle hue shifts.
- Do not rely on camera control to find the way: touch players rotate the camera less. The correct exit should be visible from the default follow camera on approach [synthesis].
- Low graphics levels remove shadows and reduce draw distance and effects [Roblox docs]; run the audit at low quality as well as high.

## Tool-checked vs human-checked
| Automated proxy | Needs human perception testing |
|---|---|
| Landmark visibility share by raycast from markers (custom `execute_luau` script; no shipped tool) | Whether the landmark is noticed and remembered |
| Reachability, traps, dead ends, mobility shortcuts (`analyze` findings) | Whether a surface looks walkable or not |
| Luminance / contrast / clutter proxies from screenshots (`contrast`) | Whether the eye is actually drawn to the exit |
| Signifier consistency: tagged instances use the assigned colour/material (script) | Whether the signifier is understood without teaching |
| Hazard preview distance by raycast along approach paths | Whether hazards are seen in the heat of play |
| Region palette separation between captures | Whether players can name where they are |
| Idle / backtrack clusters from `telemetry` | Why players hesitated there |

A passing proxy means "not obviously broken", never "players will find their way".

## Wayfinding audit procedure
1. List districts, nodes, landmarks and the signifier table from the map notes; create missing ones.
2. Script the landmark raycast check from all MapSpawn, MapObjective and junction markers.
3. `screen_capture` from each spawn exit and each junction approach at eye height, at high and low quality, plus a phone-aspect downscale.
4. Run `contrast` on the captures; flag views where the intended exit, hazard or objective is not among the high-contrast regions.
5. Run `analyze`; resolve `dead_end`, `player_trap`, `unreachable_marker`, `mobility_shortcut` or dress them so the look matches the behaviour.
6. Human pass: a fresh player finds each objective from each spawn without help; record every stop-and-look.
7. After launch, confirm with `telemetry`.

## Review checklist
- [ ] Does the map have identifiable paths, edges, districts, nodes and landmarks, each listed in the map notes?
- [ ] Is there at least one global landmark visible from every spawn exit (raycast check), unique in outline and asymmetric?
- [ ] Does every district have its own landmark and every junction a local one?
- [ ] Are far landmarks guaranteed to exist on the client (within streaming radius or Persistent)?
- [ ] Do parallel routes differ on at least two channels, and do junction exits look different from the approach?
- [ ] Do mirrored halves differ in colour temperature or landmark while staying geometrically fair?
- [ ] Is every colour code backed by a value and shape difference, with hazard and interactable colours reserved?
- [ ] Does guidance still work with shadows off and at low graphics quality?
- [ ] Is there a written signifier table, and does a script confirm tagged instances follow it?
- [ ] Do all reachable-looking places match actual reachability (`mobility_shortcut`, `unreachable_marker` clear or dressed)?
- [ ] Do boundaries look impassable before the player reaches them?
- [ ] Is every hazard visible for the chosen reaction window at approach speed and distinct in the `contrast` proxy?
- [ ] For fast movement, is preview distance computed from speed and are cues large, repeated and not dependent on local lights?
- [ ] Do critical cues avoid the bottom corners and survive a phone-sized downscale?
- [ ] Has a first-time human player navigated spawn-to-objective unaided on a phone?
