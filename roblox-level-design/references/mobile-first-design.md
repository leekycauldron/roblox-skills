# Mobile-first map design

Load when: designing, auditing or tuning any map that phone players will use (the default assumption on Roblox), or when a finding mentions touch controls, small screens, jump precision, camera turns, readability or low-end devices.

## Contents
- Ground rules
- Touch control model and reserved screen zones
- Precision limits: jumps, aiming, steering
- Camera cost on touch
- Small-screen readability
- Map scale and session length
- Low-end performance and memory
- Geometry compensations (thresholds)
- Device test matrix
- Automatable proxies vs device tests
- Procedure
- Review checklist

## Ground rules
- Most Roblox users play on mobile, so the phone is the baseline device and desktop is the upgrade, not the reverse [Roblox cross-platform].
- Design the map so it is completable and readable on a phone first; add precision or spectacle for other inputs only where it does not gate the critical path [synthesis].
- All stud thresholds in this file are starting heuristics tagged `[synthesis]`. Express them as multiples of the project's MEASURED character size, walk speed and jump reach (run the `playtest_probe` tool, `scripts/analysis/playtest_probe.luau`, in Play mode), because default avatar dimensions are not published and custom movement changes everything [Roblox engine reference].
- Nothing here predicts enjoyment. Proxies narrow the search; a human on a real phone decides.

## Touch control model and reserved screen zones
| Zone | Occupied by | Consequence for the map |
|---|---|---|
| Bottom-left corner | Virtual thumbstick (reserved) [Roblox cross-platform] | Left thumb rests here and hides ground near the camera on the left side |
| Bottom-right corner | Jump button (reserved) [Roblox cross-platform] | Right thumb rests here and hides ground near the camera on the right side |
| Rest of the right half | Camera drag (same thumb as jump) | Turning the camera and jumping compete for one thumb [synthesis] |
| Top edge | Roblox top bar and experience HUD | Tall landmarks can be clipped by HUD; keep the key silhouette below the top bar [synthesis] |

Grip matters as well as layout. Observed phone grips were 49% one-handed, 36% cradled and 15% two-handed [Hoober 2013]. That study is about general phone use, not landscape gaming; use it only as evidence that grips vary and that thumbs do most of the work. In a landscape two-thumb grip both lower corners are covered by thumbs [synthesis].

Design consequences [synthesis]:
- Do not place information the player must see at the moment of action in the lower screen corners. With the default follow camera that means floor-level hazards, pickups and gap edges that are close to the camera and off to one side.
- Place the next goal in the upper-middle of the view when the player faces along the route: ahead and slightly above eye line, not at their feet.
- Any interact prompt or map-specific button the level adds must stay out of both reserved corners, and its touch target must be at least 24x24 CSS px, preferably 44x44 [WCAG 2.2]. Treat 44 as the floor for anything pressed during movement [synthesis].

## Precision limits: jumps, aiming, steering
Why touch is less precise [synthesis]:
- A virtual stick has no physical centre or edge, so direction drifts and fine angle corrections are coarse.
- The jump button has no tactile feedback, so timing is looser and the thumb must leave the camera to press it.
- Aiming by dragging puts the finger over part of the scene and has no resting anchor.
- Steering a vehicle with a thumbstick or tilt gives fewer effective steering steps than a wheel, pad or keyboard taps.

| Demand | Desktop-tolerable | Mobile-first limit on the critical path `[synthesis]` |
|---|---|---|
| Jump gap | up to ~90% of measured max reach | <= 70% of measured max reach; 70-85% only on optional routes |
| Landing surface depth along the jump axis | 1x character footprint | >= 3x character footprint |
| Consecutive precision jumps without a rest platform | many | <= 3, then a safe platform >= 2x normal size |
| Jump that needs a mid-air direction change | fine | optional routes only |
| Jump that needs a camera turn during takeoff or flight | fine | never on the critical path |
| Moving platform timing window | tight | window >= 1.5 s, platform dwell at each end |
| Narrow beam walk | 1 stud | >= 1.5x character width, or add invisible side rails |
| Aim target at typical engagement range | small | target subtends a large on-screen size; prefer body-height cover gaps to head-height slits |
| Corner radius for vehicles | per handling model | widen track by >= 25% over the desktop-tuned width at every corner entry |

Engine reference values to sanity-check measurements: WalkSpeed 16, JumpPower 50, JumpHeight 7.2, Gravity 196.2 [Roblox engine reference]. A default place uses JumpPower (apex about 6.4 studs, flat reach about 8.2), not JumpHeight 7.2. Do not derive reach from these alone; measure, then apply the percentages above.

Aim-assist-friendly sightlines [synthesis]:
- Prefer engagements where the target crosses the view slowly: long approach lanes aligned with the view direction beat lateral crossing lanes.
- Give targets a clean backdrop (sky, plain wall) so both the player and any aim assist can separate them from clutter.
- Avoid forcing vertical aim changes greater than about 30 degrees during a fight; stacked floors with fights across levels are expensive on touch.
- Keep cover edges straight and readable; ragged cover produces partial-visibility targets that are hard to track by drag.

## Camera cost on touch
Camera rotation on touch costs a thumb, and it is the same thumb that jumps. Every forced camera turn is therefore a moment in which the player cannot jump and is steering half-blind [synthesis].

Rules [synthesis]:
- Count forced camera turns on the critical path: a turn is forced when the next goal or the next safe surface is outside the current view cone (FieldOfView default is 70 degrees vertical [Roblox engine reference]) after the player follows the path heading. Target: zero forced turns inside any hazard sequence, and no more than one per 10 s of travel elsewhere.
- Bend routes gently. Replace a 90-degree corner in a hazard section with two 45-degree bends or a curve, so the default follow camera keeps up without input.
- Never require looking straight down or straight up to find the route. Vertical connections (ladders, drops, lifts) need a visible approach from the side.
- Avoid low ceilings and tight interiors on the critical path: the camera collides and zooms in, shrinking the visible area exactly when the player needs it.
- Reveal the next objective before the turn, not after it: a landmark visible above the corner tells the player which way to drag.

## Small-screen readability
A phone shows the same field of view on a much smaller physical surface, so everything subtends less of the player's eye. Details that read on a monitor vanish [synthesis].

| Element | Rule `[synthesis]` unless cited |
|---|---|
| Landmarks | Must survive the downscale test: still identifiable when the screenshot is reduced to phone-sized width. Favour distinct silhouette and one saturated colour over fine detail. |
| Landmark visibility range | Do not rely on anything beyond about 500 studs `[synthesis]`: low quality levels shorten draw distance, and Automatic RenderFidelity lowers mesh detail beyond 250 and 500 studs [Roblox perf docs]. |
| Path vs hazard | Separate by luminance, not hue alone. Proxy: WCAG relative-luminance contrast ratio between walkable surface and hazard / background of at least 3:1, measured by `rld.py contrast --pair x,y,w,h:x,y,w,h` (subject box : background box). The WCAG formula is defined for UI, so this is a proxy, not a compliance claim [WCAG 2.2]. |
| Shadows as information | Never. Shadows are disabled below client quality level 4, so a low-end phone may show none [Roblox perf docs]. Do not use shadow to mark depth, landing spots or stealth zones without a non-shadow backup. |
| Text in the world | Avoid. Use shape, colour, arrows, lighting and icons; onboarding guidance favours visual teaching over text [Roblox onboarding]. If text is unavoidable: few words, huge, high contrast, never required mid-action. |
| Clutter | Decorative density near the route hides gap edges and interactables. Use the edge-density clutter proxy from `rld.py contrast` (visual.edge_density, and visual.edge_density_phone at 640 px width) and the clutter budget in `performance.md`. |
| Colour coding | Pair every colour code with a shape or position cue (team sides, checkpoint types) for colour-blind players and washed-out outdoor screens. |
| Interactables | Scale up relative to desktop taste; an object the player must tap or walk into should be at least as large as the character. |

## Map scale and session length
- Assume short, interruptible sessions on phones. Structure the map so a meaningful unit (a round, a lap, a checkpoint stretch, a zone goal) completes in a few minutes, and so rejoining mid-way is cheap [synthesis].
- First-time experience should reach the core loop in under about 5 minutes [Roblox onboarding]; on a map this means spawn-to-first-meaningful-action travel is short and unambiguous.
- Scale by time, not studs: compute travel times from measured walk speed. Starting heuristics [synthesis]: spawn to first contact or first objective 5-15 s; no mandatory traversal longer than 20 s with nothing to do; checkpoint spacing so a failure costs <= 20 s of replay.
- Smaller maps are also cheaper to stream and render; see `performance.md`.
- Wide corridors help both touch steering and readability: the Roblox sample curriculum uses doors and halls of at least 10 studs [Roblox environmental-art curriculum]; treat that as a floor for critical-path corridors.

## Low-end performance and memory
- Roblox publishes no mobile budget for parts, triangles, draw calls or memory. Use the heuristic budgets in `performance.md` and replace them with numbers measured on the project's baseline device [synthesis].
- Low memory is the mobile-specific failure: the app is terminated rather than slowed. Texture count and resolution dominate; a 1024 px texture costs 4x the memory of a 512 px one, and 512 px or less is the normal target [Roblox perf docs].
- Keep StreamingEnabled on (default for new places) and design for it: client raycasts and pathfinding miss unstreamed regions, and far geometry may be absent on weak devices [Roblox streaming].
- Assume the lowest quality level when judging what a phone player sees: shorter draw distance, no shadows, lower mesh detail beyond 250 and 500 studs for Automatic RenderFidelity [Roblox perf docs].
- Heat and battery throttle long sessions on phones; a map that is borderline when cold will degrade. This cannot be seen in Studio; it needs a device test of 10+ minutes [synthesis].

## Geometry compensations (thresholds)
Apply to the critical path first, then to contested or high-traffic areas. All `[synthesis]`; record any override in the project's design notes.

| Problem on touch | Compensation | Check |
|---|---|---|
| Stick drift during run-up | Platforms and bridges wider than desktop taste (>= 1.5x character width minimum, 3x for landings) | `rld.py obby`: percent of reach, landing size in player widths, `obby_precision_stack` |
| Overshoot or undershoot | Forgiving ledges: extend collision 0.5-1 stud beyond the visual edge, or add an invisible lip; round outer corners so near-misses slide on rather than off | Probe jump reach with `playtest_probe`, compare to gap |
| Falling means a long replay | Catch floors, low fall heights, frequent checkpoints | `obby_checkpoint_gap`, `obby.checkpoint_gap_max_seconds`; `player_trap`; checkpoint spacing by time |
| Camera cannot keep up | Fewer forced turns, gentle bends, goal visible ahead | Forced-turn count along routes (heading change vs sightline to next node; by hand or a custom script, no shipped tool) |
| Thumb hides near-ground corners | Put hazards and pickups ahead of the player, not beside the feet | Solo walk-through on a phone |
| Coarse aiming | Larger targets, longer approach lanes, clean backdrops, limited vertical spread | `analyze` sightline lengths and exposure; human test |
| Coarse steering | Wider track, longer corner entry, soft barriers that redirect instead of stopping | `narrow_track`, `track.min_width_ratio` from `rld.py racing`; lap events in telemetry |
| Small screen | Bigger landmarks, luminance-separated paths, no required text | `rld.py contrast` on the capture; judge landmarks on a phone-width downscale by eye |
| Weak device | Lower density, fewer unique assets, streaming-safe layout | `rld.py perf`, then measured data |

Do not compensate by removing challenge everywhere. Keep difficulty in decisions (route choice, timing, positioning) and remove it from input precision [synthesis].

## Device test matrix
Fill in real device names from what the team owns; the rows are categories, not performance claims. Pick the weakest phone the project intends to support as the baseline device and record it in the project notes.

| Row | Device category | Input | What to verify |
|---|---|---|---|
| A | Baseline low-end phone (smallest screen, least memory supported) | Touch | Completes critical path; no crash in a 10+ min session; frame time acceptable; landmarks readable; streaming pop-in tolerable |
| B | Mid-range phone | Touch | Same as A plus comfort over a longer session; heat throttling |
| C | Small-screen phone of the other OS | Touch | Notch / safe-area clipping of HUD and prompts; thumb occlusion |
| D | Tablet | Touch | Larger travel distance for thumbs; map-added buttons reachable; framing at 4:3 |
| E | Desktop | Keyboard + mouse | Not trivially easy after mobile tuning; long sightlines not oppressive with mouse aim |
| F | Console or desktop with gamepad | Gamepad | Stick steering and camera; no touch-only or hover-only affordances |

Per row, per build: critical-path completion (yes/no), time to complete, deaths per checkpoint, places where the tester rotated the camera, anything they said they could not see, measured frame time and memory (see `performance.md`).

## Automatable proxies vs device tests
| Question | Automatable proxy (offline or Studio) | Still needs a real device and a human |
|---|---|---|
| Are jumps within touch tolerance? | Gap as % of reach and landing size (`rld.py obby`), measured reach (`playtest_probe`); consecutive-jump count by hand | Whether real thumbs make them under pressure |
| Too many camera turns? | Heading-change and sightline-to-next-goal count along routes (custom script; no shipped tool) | Whether players actually turn, get lost or give up |
| Readable on a small screen? | `rld.py contrast screenshot.png`: luminance contrast, colourfulness, edge-density clutter (full size and phone width), on `screen_capture` images | Sunlight glare, real pixel density, real viewing distance |
| Anything hidden by thumbs? | Overlay reserved corners on a screenshot and check what falls under them | Actual grip and hand size |
| Touch targets big enough? | Measure map-added UI against 24 / 44 CSS px [WCAG 2.2] in Studio device emulation | Mis-taps while moving |
| Will it run? | `rld.py perf` census vs heuristic budgets | Frame time, memory, heat, crashes on the baseline device |
| Is the layout right on the screen shape? | Studio device emulation (resolution, aspect, touch UI) | Emulation does not reproduce device CPU, GPU, memory or thermals [synthesis] |
| Is it fun on a phone? | None | Always |

Automated agents and bots (`rld.py simulate`, `character_navigation`) follow routes; they do not reproduce human hesitation, misreads or thumb error and must not be reported as evidence of mobile playability.

## Procedure
1. Measure movement in Play mode with `playtest_probe`; store walk speed, jump height and reach in the profile.
2. Run `python scripts/rld.py analyze` (and `obby` for jump sequences) and filter findings to the critical path; apply the thresholds in "Precision limits: jumps, aiming, steering" and "Geometry compensations (thresholds)".
3. Count forced camera turns along each route; fix those inside hazard sequences first.
4. Capture screenshots at spawn, each decision point and each hazard start (`screen_capture`), then run `python scripts/rld.py contrast` on each, including the downscale test.
5. Run `python scripts/rld.py perf` on the `perf_census` output; resolve over-budget rows (`performance.md`).
6. Emulate a phone in Studio to check framing, HUD overlap and reserved corners.
7. Hand off to device tests (matrix rows A-C minimum) and record results as a test plan (`playtesting.md`).
8. After changes, `python scripts/rld.py compare before.json after.json --out dir` and re-test row A.

## Review checklist
- [ ] Baseline device named; thresholds expressed against measured movement, not defaults.
- [ ] Critical-path gaps <= 70% of measured reach; landings >= 3x footprint; <= 3 precision jumps in a row.
- [ ] No jump on the critical path needs a camera turn or mid-air direction change.
- [ ] Zero forced camera turns inside hazard sequences; next goal visible before each bend.
- [ ] No required information in the lower screen corners; map-added buttons outside reserved zones and >= 44 px.
- [ ] Path vs hazard separated by luminance (proxy >= 3:1); landmarks pass the downscale test; nothing depends on shadows or on objects beyond ~500 studs.
- [ ] No required world text; colour codes paired with shape or position.
- [ ] Travel and checkpoint spacing set by time; first meaningful action within seconds of spawn.
- [ ] `rld.py perf` within budgets or overrides justified; StreamingEnabled on and layout streaming-safe.
- [ ] Device matrix rows A-C run by humans; results recorded; proxies not reported as device results.
- [ ] Every heuristic number used is tagged `[synthesis]` in project notes or replaced by a measured value.
