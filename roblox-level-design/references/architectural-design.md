# Architectural Design

Load when: turning a frozen greybox into believable buildings and structures, defining a modular kit, or sizing doors, stairs, ramps and ceilings for the measured character.

## Contents
- Source tags used here
- Ground rules
- Proportion systems
- Character-relative metrics
- Modular kits on a stud grid
- Structural plausibility
- Shape language
- Silhouette
- Thresholds, doors, stairs and ramps
- Greybox mass to architecture without changing the footprint
- Tool-checked vs human-checked
- Review checklist

## Source tags used here
`[Roblox docs]`, `[Roblox curriculum]`, `[Level Design Book]`, `[Bauer]`, `[Shaver/Yang GDC 2018]`, `[Blizzard]` are listed in `sources.md`. `[convention]` = widely used architectural or level-art practice (including material commonly taught from Totten's architectural approach, which was not opened and is not quoted). `[synthesis]` = this skill's practitioner judgment; numbers so tagged are starting points to tune.

## Ground rules
1. Architecture serves the layout. The collision and sight-blocking footprint was tested in greybox; the architecture pass must not move it ("Greybox mass to architecture without changing the footprint").
2. Dimension from the measured character, never from real-world metres. Real doors are too small for a third-person camera [convention].
3. Build with a kit, not with one-off parts. A kit makes the space consistent, cheap to render (identical MeshId + material instances batch [Roblox docs]) and quick to change.
4. Everything that looks solid collides; everything that looks open is passable. A mismatch is a bug, not a style [synthesis].

## Proportion systems
Pick one system per map and write it in the map's notes.

| System | Rule | Use |
|---|---|---|
| Base module M | All plan dimensions are multiples of M; M = grid step. Roblox's sample uses a 5-stud grid [Roblox curriculum] | Everything; makes kits snap |
| Storey height S | One fixed floor-to-floor height, a multiple of M (example: S = 15 = 3H when H = 5) [synthesis] | Stairs, ramps and wall pieces become reusable |
| Bay rhythm | Facades divided into repeating bays of 1-3 M with a pillar, pilaster or seam at each boundary [convention] | Long walls, breaks repetition into readable beats |
| Tripartite elevation | Base / body / cap: heavier darker base, plain body, distinct top line [convention] | Any wall taller than about 2H |
| Simple ratios | Openings and masses at 1:1, 1:2, 2:3, 3:5 rather than arbitrary values [convention] | Windows, doors, tower widths |
| Hierarchy of scale | Large (building mass), medium (bays, openings, roofs), small (trim, fixtures). Roughly three steps, each several times smaller than the last [convention] | Avoids both blank boxes and noise |

Check: squint at a `screen_capture` from gameplay distance. Large forms must still read; if only small detail is visible the hierarchy is inverted [convention].

## Character-relative metrics
Measure W (collider width), H (standing height) and jump apex J from the real character with the `playtest_probe` tool in Play mode; default avatar size is not published. A default place uses JumpPower 50 (CharacterUseJumpPower true), so J is about 6.4 studs; 7.2 applies only when JumpHeight drives the jump [Roblox docs]. Probe it. `python scripts/rld.py metrics` prints the derived values for the game profile; prefer its output to this table.

| Element | As multiple | Example W=2, H=5, J=6.4 | Basis |
|---|---|---|---|
| Combat door / hall width | >= 5W | >= 10 studs | [Roblox curriculum] |
| Wall height (blocks movement) | >= 2H and > J | >= 10 studs | [Roblox curriculum] |
| Full sight block vs jump peeks | > H + J plus margin | > 11.4 studs | [synthesis] from engine values |
| Squeeze passage (non-combat, single file) | 1.5-2W | 3-4 studs | [synthesis] |
| Two players passing | >= 3W | >= 6 studs | [synthesis] |
| Door height | >= 1.5H; taller if players jump through | >= 7.5 studs | [synthesis] |
| Interior ceiling, third-person camera | >= 2H; 3H for combat rooms | 10 / 15 studs | [synthesis] |
| Low cover (blocks movement, not view) | 0.4-0.6H | 2-3 studs | [synthesis] |
| Full cover (hides standing character) | >= 1.2H | >= 6 studs | [synthesis] |
| Railing / lip that should not be vaulted by accident | below auto step-up it is ignored; above J it is a wall - measure both | project-specific | [synthesis] |
| Vehicle route width | multiple of vehicle width, reworked per handling model | see `racing` | [sources.md section 7] |

Notes:
- Roblox has no default crouch or mantle. Do not design cover heights or ledges that assume them unless the project implements them.
- The Humanoid auto-climbs small steps; the exact step-up height is not in the verified facts. Measure it in Play mode before choosing kerb, stair riser and trim heights.
- Keep a buffer either side of J and of maximum jump reach; never leave a ledge "about" jump height [synthesis].

## Modular kits on a stud grid
**Kit definition** (write it before building):

| Field | Decision |
|---|---|
| Grid | M (5 studs unless the project differs), sub-grid M/5 for trim |
| Storey | S, constant |
| Wall thickness | constant t (example 1 stud); walls sit on one consistent side of the grid line or centred - pick one, never mix |
| Pivot | bottom corner or bottom centre on a grid node, same for every piece; place with `PivotTo` |
| Pieces | floor M x M, wall M x S, wall+door, wall+window, half wall / rail, inner corner, outer corner, pillar, stair or ramp (1 storey), roof edge, roof flat, trim strip, end cap |
| Variants | 2-3 visual variants of the most used pieces (clean, damaged, patched) with identical bounds |
| Materials | named slots (primary, secondary, accent), not per-piece colours |

Rules:
- All variants of a piece share exact outer bounds so swapping never changes collision.
- Corners and end caps exist as pieces; do not let walls z-fight or overlap at junctions.
- Width of door pieces is a multiple of M and >= the door metric above; a 10-stud door in a 5-stud grid is a 2M opening.
- Prefer one MeshPart or a small number of Parts per piece over many tiny parts; identical meshes with identical material batch [Roblox docs].
- Collision fidelity: Box or Hull for kit pieces wherever the shape allows; precise decomposition is the most expensive option [Roblox docs]. Give complex visuals a separate simple collider in `Gameplay`.
- Keep an instance of the kit in a palette area (or ServerStorage) and clone from it; parent clones last.
- Verify with `python scripts/rld.py perf` after the first assembled building, not after the whole map.

Breaking the grid on purpose: rotate a whole block, add one off-grid landmark, or tilt wreckage. Do it at the scale of a district or landmark, not per wall [synthesis].

## Structural plausibility
Players do not check engineering, but they notice when it is absent [convention]. Cheap checks:

- **Load path**: every roof, floor and bridge visibly rests on walls, columns, beams, brackets or cables that reach the ground.
- **Spans**: wide openings get a lintel or arch; long floors and bridges get beams or trusses at a regular spacing (use the bay rhythm).
- **Thickness**: walls, floors and roofs have visible thickness at every edge and opening. Zero-thickness planes read as placeholder.
- **Base**: buildings meet the ground with a plinth, foundation strip or skirting; it also hides terrain seams.
- **Cantilevers and overhangs** have brackets, struts or an obvious counterweight.
- **Stairs and platforms** attach to something: stringers, posts, hangers.
- **Openings align** vertically across storeys unless the fiction says otherwise.
- **Function**: each building can answer "what is this for, how do people get in, where does water or power go" with at least one visible element.

Stylised or fantastical maps still need internal consistency: decide the rule (floating rock held by chains, magic keystones) and apply it everywhere [synthesis].

All structural additions go in `Decor` with collision off unless they were already part of the greybox footprint ("Greybox mass to architecture without changing the footprint").

## Shape language
Primitive shapes carry associations that players read before detail [convention]:

| Shape family | Reads as | Use for |
|---|---|---|
| Round, soft, low | safe, friendly, organic | spawn areas, shops, hubs, allied structures |
| Square, horizontal, heavy | stable, defensive, civic | cover, objectives to hold, walls |
| Triangular, diagonal, sharp | danger, speed, aggression | hazards, enemy territory, boost and jump direction cues |
| Tall, thin, vertical | importance, aspiration | landmarks, objective markers |

Rules:
- Pick one dominant family per region or team and repeat it in roofs, openings and props; this separates mirrored halves without relying on colour alone [Blizzard] [synthesis].
- Diagonals point. Angle roof lines, beams and floor patterns toward the intended route, never toward a dead end [Shaver/Yang GDC 2018].
- Reserve the sharpest, highest-contrast shapes for hazards so they stay meaningful (see `wayfinding.md`).
- Shape cues are suggestions to perception, not guarantees: confirm with playtests.

## Silhouette
- Design the skyline first: block building masses at three height classes (low, mid, tall) and make the tallest the landmarks.
- A good silhouette is identifiable from its outline alone. Test: `screen_capture` toward the mass against the sky, then judge the outline only (threshold the image, or view with a flat dark material). If two landmarks have the same outline, change the top third of one [convention].
- Vary the roofline: steps, towers, antennas, chimneys, a cut corner. A flat-topped box of constant height is the default failure.
- Asymmetric silhouettes give direction: a player can tell which side of the landmark they are on [synthesis].
- Keep silhouettes of cover and walkable ledges simple. Decorative spikes on a ledge edge hide where the collision really ends.
- Gameplay silhouettes matter more than building ones: ensure a character on top of a structure is outlined against sky or a plain surface, not lost in roof clutter (see `lighting-and-composition.md`).

## Thresholds, doors, stairs and ramps
**Thresholds** mark a change of space type. Signal them with at least two of: narrowing, a frame or arch, a floor material change, a step, a light change [Shaver/Yang GDC 2018] [convention]. Important thresholds (objective room, team territory) get the strongest frame.

**Doors**
- Combat doors >= 5W (10 studs in the example) [Roblox curriculum]. Frame them with a contrasting surround so the opening reads at range.
- An opening that is decor only (cannot be entered) must look blocked: boarded, barred, rubble-filled, dark and recessed without a lit interior [convention].
- Count entrances: <= 3 per combat pocket in the Roblox sample; 1-2 per defended objective [Roblox curriculum] [sources.md section 5].

**Stairs**
- Collide as a ramp: put a smooth wedge or sloped part in `Gameplay` and visual steps in `Decor` with collision off, so characters, camera and vehicles do not stutter [convention].
- Width follows the hall metric they connect; a stair narrower than its door is a hidden chokepoint.
- A straight run should not double as an unintended sight line: add a landing or turn if `long_sightline` appears after adding it.

**Ramps**
- MaxSlopeAngle defaults to 89 deg, so the engine will not stop players on steep faces [Roblox docs]. Choose ramp angle for readability and camera comfort, roughly 20-35 deg for main routes, and make non-routes obviously vertical or fenced [synthesis].
- Rise per storey S and the chosen angle fix the ramp length: length = S / tan(angle). Make it a whole number of M and add it to the kit.
- Ramps are exposed transit; give the top or bottom a piece of cover or a turn if `exposed_crossing` flags them.

**Ladders, jumps, drops**: only where the project supports them; gaps from `metrics`, with buffers. Mark one-way drops visually (see `wayfinding.md`).

## Greybox mass to architecture without changing the footprint
Preconditions: layout frozen, baseline `analyze` output saved, map under `Workspace/<Parent>/<MapName>/{Gameplay, Decor, Markers, Boundary}`.

1. **Baseline**: keep the frozen analysis.json and a set of `screen_capture` views (each spawn, each objective, each landmark).
2. **Classify each greybox mass**: building, wall, cover, platform, terrain, boundary. Decide its fiction and which kit pieces skin it.
3. **Keep the collider**: leave the greybox part in `Gameplay` as the collision and sight-blocking volume. Either make it the visible core (give it the primary material) or set it fully invisible (Transparency 1, not partial) and keep CanCollide/CanQuery on.
4. **Skin without adding volume**: visual pieces go in `Decor`, tagged MapDecor, CanCollide false, CanTouch false, CanQuery false, anchored. They may project past the collider only where players cannot reach or by less than a trim depth (example <= 0.5 stud) [synthesis].
5. **Never let decor change what is visible**: a decor piece that blocks a tested sight line, or a window cut that opens a new one, changes gameplay. If it must block or open, change `Gameplay` deliberately and re-test.
6. **Add in scale order**: large (roof forms, towers, base plinths) -> medium (bays, door frames, windows, beams) -> small (trim, fixtures). Stop when the read is clear at gameplay distance.
7. **Insets instead of holes**: fake depth with recessed panels, dark window meshes and frames rather than real openings, unless the opening is a designed route or view.
8. **Verify**: re-run the `export` tool, run `analyze`, then `compare` against the baseline. Expected: no change in sight.*, space.* and trav.* beyond noise; no new findings. Walk every edge that got trim to check for snagging.
9. **Verify visually**: repeat the baseline captures; run `contrast` on them to confirm routes and characters still separate from the new surfaces.

If a metric moved, the art changed the footprint: find the piece (usually a collider left on, or a thick trim on a doorway) and fix the art, not the baseline.

## Tool-checked vs human-checked
| Automated proxy | Needs human judgment |
|---|---|
| Door, hall, wall dimensions vs `metrics` output (script over `Gameplay` parts) | Whether a room feels cramped with the real camera |
| Grid and storey conformity (positions and sizes are multiples of M, S) | Whether proportions look right |
| Footprint unchanged: `analyze` + `compare` vs baseline | Whether the structure looks like it could stand |
| Decor flags: every MapDecor part has collision and query off | Whether shape language communicates the intended mood |
| Instance reuse and collision fidelity via `perf` | Whether silhouettes are distinct and memorable |
| Entrance counts per pocket from the route graph | Whether thresholds are noticed in play |

## Review checklist
- [ ] Were W, H, jump height and step-up measured in this project, and `metrics` output used for dimensions?
- [ ] Are all combat doors and halls >= 5W (>= 10 studs in the common case) and movement-blocking walls >= 2H and above jump height?
- [ ] Is one grid module M and one storey height S used throughout, with deliberate exceptions listed?
- [ ] Does the kit define pivot, wall thickness, corner and end-cap pieces, and do variants share identical bounds?
- [ ] Does every roof, floor, bridge and overhang have a visible support reaching the ground?
- [ ] Do walls, floors and openings show thickness, and do buildings have a base where they meet the ground?
- [ ] Is a dominant shape family assigned per region or team and applied consistently?
- [ ] Are landmark silhouettes distinguishable by outline alone in a screenshot?
- [ ] Do stairs collide as ramps, and are ramp lengths whole multiples of M?
- [ ] Do non-enterable openings look blocked, and do enterable ones have contrasting frames?
- [ ] Is every visual addition in `Decor` with CanCollide, CanTouch and CanQuery off, and every collider in `Gameplay`?
- [ ] Does `compare` against the frozen baseline show no new findings and no meaningful change in sight, space or traversal metrics?
- [ ] Has a human walked the skinned map checking for snagging trim, camera clipping indoors and misleading openings?
