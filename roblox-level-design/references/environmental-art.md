# Environmental Art

Load when: running an art or polish pass on a frozen layout, defining a map's theme and materials, placing props, or auditing a map that looks generic, cluttered or hard to read.

## Contents
- Source tags used here
- Rules of the art pass
- Theme and identity statement
- Material hierarchy
- Prop clustering: purpose vs clutter
- Environmental storytelling
- Art pass order
- Keeping the gameplay layout frozen
- Separating gameplay and decor geometry
- What to avoid
- Using existing project assets
- Optional external tools
- Tool-checked vs human-checked
- Review checklist

## Source tags used here
`[Roblox curriculum]` (environmental art curriculum: greybox, polished assets, asset library, construct, optimize), `[Roblox docs]` (performance, modeling specifications, collisions, streaming), `[Level Design Book]`, `[Shaver/Yang GDC 2018]`, `[Blizzard]` are listed in `sources.md`. `[convention]` = standard environment-art practice. `[synthesis]` = this skill's judgment; tune any number so tagged.

## Rules of the art pass
1. Art starts after the layout freeze (see `design-fundamentals.md`). Greybox first, then assets, then assembly, then optimization, playtesting at each step [Roblox curriculum].
2. Art must not change collision, sight lines, travel times or reachability. Prove it with `analyze` + `compare` ("Keeping the gameplay layout frozen").
3. Gameplay readability outranks beauty (contrast budget in `lighting-and-composition.md`).
4. Reuse before create: project assets first, kit pieces second, new assets last ("Using existing project assets").
5. Roblox publishes no part, triangle-per-scene, draw-call or memory budgets [Roblox docs]. Measure with `python scripts/rld.py perf` and in-engine tools; treat any budget as a project heuristic.

## Theme and identity statement
Write this in the map notes before choosing a single material.

| Field | Content | Example form (illustrative) |
|---|---|---|
| Place | what and where, one line | "flooded rooftop market, monsoon evening" |
| History | what happened here recently | "evacuated in a hurry two days ago" |
| Mood | 2-3 adjectives | "humid, improvised, tense" |
| Hook | the one thing a screenshot is recognised by | "laundry lines and lanterns between water tanks" |
| Shape family | dominant forms | see `architectural-design.md` |
| Palette | neutral range, secondary, accents, reserved gameplay colours | see `lighting-and-composition.md` |
| Materials | primary, secondary, accent ("Material hierarchy") | |
| Region variants | how each district bends the theme | "market / tanks / stairwell" |
| Exclusions | what does not belong | "no sci-fi panels, no clean glass" |

Tests [synthesis]:
- Remove-the-name test: would a screenshot be told apart from the project's other maps?
- Every asset choice can be answered by the statement. If a prop needs an excuse, it is off-theme.
- One strong idea carried through beats several half ideas; a unified style also lets gameplay elements stand out against it [Blizzard].

## Material hierarchy
| Tier | Share of visible surface (guide) | Role | Rules |
|---|---|---|---|
| Primary | most | large walls and floors; calm, low texture contrast | 1-2 materials per district; this is the backdrop players are read against |
| Secondary | some | structure, trims, roofs, bases | contrasts with primary in value or roughness, not in saturation |
| Accent | little | doors, signage, region and team identity | saturated allowed; placed at decision points |
| Gameplay-reserved | minimal | hazards, interactables, objectives | never used by decor |

The shares are a guide in the spirit of the common 60/30/10 split [convention], not a measured rule.

- Floors vs walls: different material and value so the ground plane reads as one shape. Walkable and non-walkable tops differ (see `wayfinding.md`).
- Scale texture to the character: tiling that looks right on a building reads as noise under a W-wide character. Check at gameplay camera distance with `screen_capture`.
- Wear and variation belong at the secondary and small scale (edges, bases, stains), not as noise across primary surfaces.
- Name materials by slot (Primary_A, Trim, Accent_Team) through MaterialVariants or attributes so a palette change is one edit, and so identical MeshId + material instances still batch [Roblox docs].
- Textures usually need no more than 512 px on a side [Roblox docs]. Avoid partially transparent surfaces where an opaque or cut-out solution works [Roblox docs].
- Neon and glowing materials are accent or gameplay-reserved only ("What to avoid").

## Prop clustering: purpose vs clutter
Every prop cluster has exactly one stated job. If none applies, delete it.

| Job | Placement rule |
|---|---|
| Sell the place | where players pause or first see the space (spawn, vistas), out of fight lines |
| Guide | lines and diagonals pointing along the route; denser toward the destination [Shaver/Yang GDC 2018] |
| Mark a landmark or district | unique cluster at a junction; never duplicated elsewhere |
| Soften a junction or hide a seam | corners, wall-floor joins, terrain edges |
| Dress existing cover | sits inside the cover's collider volume; does not enlarge it |
| Tell a story beat | "Environmental storytelling" |
| Block a non-route | makes a closed opening look closed |

Cluster construction [convention]:
- Group in odd numbers with a size hierarchy: one large anchor, a few medium, several small; overlap them and lean them on walls or the anchor.
- Leave empty floor between clusters. Clusters with gaps read as designed; even scatter reads as generated.
- Vary rotation, scale within a narrow range and variant choice so repeats are not adjacent.
- Keep clusters out of: door openings and their approach, the centre of routes, jump take-off and landing zones, spawn exits, and the backdrop of main sight lines (use the `analyze` sight heatmap and `long_sightline` findings to see where those are).
- Nothing at character scale and character colours inside fight spaces (false targets).

Clutter test: remove the cluster and capture again. If the view is no worse and no job is lost, it was clutter. `python scripts/rld.py contrast` gives a clutter proxy (visual.edge_density) to compare before/after captures; a human decides whether it reads.

## Environmental storytelling
- Tell what happened through arrangement of objects, not text: cause and effect pairs (broken pipe + water stain + bucket), traces of use (worn path, scorch, repair), interrupted activity (overturned chair, open crate) [Level Design Book] [convention].
- Three levels, all optional except the first [synthesis]:
  1. **Whole-map premise**: readable from any view (the theme statement).
  2. **District beat**: one clear situation per region that also serves as its landmark.
  3. **Small vignettes**: rewards for looking, placed in downtime pockets and dead ends that hold rewards.
- Story supports navigation: damage reveals a route, a trail of objects leads somewhere real. A trail that leads to nothing teaches players to ignore cues.
- Do not place vignettes where they stall traffic or draw the eye away from threats.
- Keep it light: a few strong beats per district beat dozens of weak ones. Mobile players see less detail; tell beats with big shapes first.
- Text and signs: large, few, and never required to play (onboarding guidance favours visual over text) [Roblox curriculum].

## Art pass order
Work large to small, whole map at each level before going deeper, so the map is always shippable-looking at a consistent level [convention] [Roblox curriculum].

| Pass | Work | Exit check |
|---|---|---|
| 0. Freeze | layout frozen; baseline `analyze` and captures saved | zero blocking findings |
| 1. Theme | identity statement, palette, material slots, kit list | statement answers the tests in "Theme and identity statement" |
| 2. Primary surfaces | apply primary/secondary materials and region colours to greybox | value structure reads in greyscale |
| 3. Architecture | kit skins greybox masses; silhouettes and landmarks | `compare` vs baseline unchanged |
| 4. First lighting | sun, ambient, Atmosphere, key lights | routes and objectives are focal |
| 5. Large props and landmark dressing | anchors, district beats | landmarks pass raycast visibility |
| 6. Medium props and clusters | cover dressing, junction clusters, blockers | no cluster on the exclusion list in "Prop clustering: purpose vs clutter" |
| 7. Small detail and decals | trims, wear, vignettes | clutter proxy on sight-line views not worse |
| 8. Effects and audio emitters | sparing particles, beams | hazards and projectiles still top of contrast budget |
| 9. Final lighting and post | balance, readability captures | `lighting-and-composition.md` checklist |
| 10. Optimize | instancing, collision fidelity, streaming, `perf` | `perf` within the project's heuristic budgets |
| 11. Regression | `export`, `analyze`, `compare`, `score`; human playtest | no new findings; human sign-off |

Do not finish one room to final quality while the rest is grey; it hides whole-map problems and wastes work when the room changes.

## Keeping the gameplay layout frozen
- The frozen set is everything under `Workspace/<Parent>/<MapName>/Gameplay`, `Markers` and `Boundary`. During art passes, scripts and agents write only to `Decor` and the Lighting service. The `polish_pass` tool edits only Color / Material / Reflectance of gameplay parts, adds non-colliding parts under `Decor`, and compares a collision signature before and after.
- Before the first art edit: record a manifest of `Gameplay` parts (name, size, CFrame, CanCollide) via `execute_luau`. After each pass, diff it. Any difference is either reverted or treated as a layout change.
- Allowed on `Gameplay` parts without a layout change: Material, Color, and visual-only properties, plus swapping a block for a mesh whose collision bounds are identical.
- A layout change during art is legitimate when a playtest demands it. Then: make it in `Gameplay`, re-run `analyze`, `compare` to the baseline, update the baseline, and re-dress. Never fix a gameplay problem with a decor prop.
- After each pass, expected `compare` result: sight.*, space.*, trav.* and spawn.* unchanged beyond sampling noise, and no new findings. Typical art-caused regressions: `long_sightline` or `exposed_spawn` from a removed wall section, `player_trap` or `unreachable_marker` from a prop with collision on, changed trav.* times from a climbable decor stack, a new `chokepoint` from door trim.

## Separating gameplay and decor geometry
| Aspect | Gameplay geometry | Decor geometry |
|---|---|---|
| Folder | `Gameplay` | `Decor` |
| Tags | MapCover, MapBoundary, etc. per the skill's convention | MapDecor |
| CanCollide / CanQuery / CanTouch | on as needed | all off |
| Shape | simple: blocks, wedges, low-cost collision fidelity (Box or Hull) | any; collision fidelity irrelevant when collision is off, set Box |
| Visible | may be the visible core, or fully invisible under a decor skin | yes |
| Changes | only by layout change procedure | freely |
| Streaming | default | background sets can be grouped as models; far landmarks may need Persistent [Roblox docs] |

Rules:
- If it blocks movement or view, it is gameplay geometry, even if it looks like a prop. If it does neither, it is decor, even if it looks like a wall.
- Looks solid = collides; looks passable = passable. Decor must not create false cover, false platforms or false openings.
- Foliage and cloth that players can walk through must also be see-through enough not to hide a character, or be kept out of fight spaces [synthesis].
- Audit script (`execute_luau` + `search_game_tree`): every descendant of `Decor` has collision, touch and query off and is anchored; no part under `Gameplay` is tagged MapDecor; no colliding part exists outside `Gameplay`.
- Imported meshes: stay within 20,000 triangles per mesh [Roblox docs]; reuse the same MeshId + material for batching [Roblox docs].

## What to avoid
| Anti-pattern | Why it fails | Fix |
|---|---|---|
| Generic boxes | no identity, no scale cue, reads as unfinished | kit skin, base/body/cap, silhouette break, thickness at edges |
| Visible repetition | identical props or bays in a row expose the kit | variants with identical bounds, rotate/mirror, break rhythm on purpose |
| Flat lighting | no value structure, no focal point, no depth | sun direction, ambient balance, light pools at nodes |
| Unmotivated neon | spends the contrast budget, bloom hides gameplay, no source logic | neon only for gameplay-reserved cues or a visible, themed source |
| Particle overuse | hides hazards and projectiles, costs performance, noise on mobile | a few large, slow effects away from sight lines; none in the hazard colour |
| Detail that hides gameplay | busy backdrops, foliage at character height, props in routes | negative space behind fight positions, exclusion zones in "Prop clustering: purpose vs clutter" |
| Decor that changes collision or view | silently breaks a tested layout | audits in "Keeping the gameplay layout frozen" and "Separating gameplay and decor geometry" |
| Theme soup | every prop from a different style | exclusions list in the identity statement |
| Uniform scatter | reads as procedural noise | clusters with gaps |
| Noisy primary textures | characters vanish against them | calm primary, detail in secondary and trim |
| Reserved colours in decor | cues lose meaning | recolour decor |
| Polishing one corner first | hides whole-map issues | pass order in "Art pass order" |
| Copying a known commercial map's look or layout | derivative and legally risky | work from the identity statement and transferable principles only |

## Using existing project assets
1. Inventory first: `search_game_tree` / `inspect_instance` over ReplicatedStorage, ServerStorage and any asset folders for existing kits, props, MaterialVariants, lighting presets and palettes. List them with bounds and style notes.
2. Match the established style (stylised vs realistic, texel density, palette) before adding anything; a new asset that outshines the old ones is as wrong as one that undershoots.
3. Build an asset library area or folder with one instance of each approved piece, and clone from it [Roblox curriculum].
4. Fill gaps in this order: recolour or re-material an existing asset -> compose from kit pieces and primitives -> create a new mesh.
5. Do not insert third-party marketplace assets without the user's approval; they can carry scripts, mismatched style and unknown licences. Inspect any inserted model for scripts before use.
6. Record where kits and palettes live in the project notes (location, not copied values).

## Optional external tools
Blender, AI mesh/texture/material generators and other asset-generation tools can speed up unique landmark meshes or materials. They are never required: every step in this file is achievable with Studio parts, existing project assets and the Studio MCP. Rules when they are used: ask the user first, respect the triangle and texture limits above, match the identity statement, keep gameplay collision in simple `Gameplay` parts, and re-run the audits after import. If a tool is unavailable, continue with primitives and kit pieces instead of blocking. For Blender-script models (generate, preview, export, upload, rebuild in Studio with colours, pivots and colliders), use the `roblox-blender` skill.

## Tool-checked vs human-checked
| Automated proxy | Needs human judgment |
|---|---|
| Layout unchanged: manifest diff, `analyze` + `compare` | Whether the map has identity and mood |
| Decor/gameplay separation audit script | Whether props look purposeful or cluttered |
| Clutter and contrast proxies on before/after captures (`contrast`) | Whether a story beat is understood |
| Reserved colours and neon usage scan over `Decor` | Whether materials look right together |
| Repetition count: identical prop instances within a radius (script) | Whether repetition is actually noticeable |
| Instancing, estimated-triangle and collision-fidelity counts (`perf_census` + `perf`) | Whether the style matches existing project assets |
| Landmark visibility raycasts after dressing | Whether detail distracts in live play |

## Review checklist
- [ ] Was the layout frozen with a saved `analyze` baseline and `Gameplay` manifest before any art edit?
- [ ] Is there a written identity statement with place, mood, hook, palette, materials and exclusions?
- [ ] Are materials assigned by tier, with calm primary surfaces and gameplay-reserved looks unused by decor?
- [ ] Does every prop cluster have one stated job, and are doorways, routes, landings, spawn exits and sight-line backdrops clear?
- [ ] Do story beats support real routes and sit outside traffic and fight lines?
- [ ] Was the pass order followed across the whole map rather than room by room?
- [ ] Is every visual-only part under `Decor`, tagged MapDecor, with CanCollide, CanTouch and CanQuery off?
- [ ] Does everything that looks solid collide and everything that looks open let players through?
- [ ] Does `compare` against the baseline show no new findings and no meaningful metric change after the latest pass?
- [ ] Are neon, particles and glow limited to gameplay cues or visibly motivated sources?
- [ ] Is visible repetition broken with variants that share identical bounds?
- [ ] Were existing project assets inventoried and reused before new ones were made, with no unapproved third-party inserts?
- [ ] Did `perf` run after dressing, with meshes within 20,000 triangles and repeated pieces sharing MeshId and material?
- [ ] Has a human confirmed characters, hazards and routes are still easy to read in the dressed map, including on a phone?
