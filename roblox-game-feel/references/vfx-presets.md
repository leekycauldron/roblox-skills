# VFX presets: verified textures, recipes and the screenshot self-check

`modules/VfxPresets.luau` holds tuned, layered effects for bright cartoon games. The exact emitter values live in that file; this page explains which textures are safe, why the values are shaped the way they are, what each preset costs, and how to check an effect before calling it done.

## Why effects used to need many iterations

Reviewing earlier output (a rocket game's boost flame, hit burst, zone burst, landing confetti) showed the same causes every time:

| Cause | What it looked like | Rule now |
|---|---|---|
| `Texture` never set | every particle is the default 4-point sparkle, so flame, smoke and confetti all look like glitter | every layer names a texture from the table below |
| `LightEmission = 1` everywhere, Brightness 3, white-hot gradients | every burst turns into the same white blob on a bright sky; the tint is lost | ration additive light: flashes 0.7 at Brightness 1.5, rings 0.5, flame body 0.2, smoke/confetti/debris 0; gradients start pale-tint, not white |
| One emitter per effect | a flat blob; no punch, no detail | four layers: flash or core, shape (ring or streaks), accents (stars, sparks), body (smoke, debris) |
| Two-point linear Size and Transparency | particles shrink at constant speed and feel mushy | pop in over the first 10 to 15 %, hold, fall off at the end |
| Multi-colour `ColorSequence` for confetti | all pieces change colour together over their life | one emitter per confetti colour |
| Grey smoke with lighting on | dirty grey puffs in a bright game | near-white puffs, `LightInfluence` 0 to 0.2, slightly blue-grey at the end |
| No `ZOffset` | flash hidden behind smoke, smoke over the core | flash +2, core +1, accents +1, body 0, smoke -1 |
| Guessed counts and speeds | too sparse to read on a phone, or a wall of particles | preset counts, scaled by quality |
| Default sparkle texture at low LightEmission | dark navy spikes around every particle | never the default texture; the star texture only at LightEmission 0.25 or more |
| Never looked at | the first screenshot was the user's | render, freeze, screenshot, check (below) before reporting |

## Verified textures

All six are part of every Roblox client install (`content/textures/particles/`, checked in both the Player and Studio builds) and rendered in Studio. Built-in `rbxasset://` paths cannot be moderated, deleted or mis-typed as a Decal id. Prefer them; use an uploaded image only after you have rendered it yourself in this session, and give the Image id, not the Decal id.

| Key in `Vfx.textures` | Path | Looks like | Use for |
|---|---|---|---|
| `glow` | `rbxasset://textures/particles/explosion01_implosion_main.dds` | soft round white blob | cores, flashes, flame body, streaks (with `VelocityParallel` + `Squash`), glitter dots |
| `ring` | `rbxasset://textures/particles/explosion01_shockwave_main.dds` | soft white ring | shockwaves, pickup rings, level-up rings |
| `star` | `rbxasset://textures/particles/sparkles_main.dds` | 4+4 point star | sparkles, impact stars, firework stars |
| `puff` | `rbxasset://textures/particles/smoke_main.dds` | lumpy cloud | smoke, dust, steam |
| `square` | `rbxasset://textures/particles/SquareParticle.png` | solid square | confetti, debris chips |
| `fireball` | `rbxasset://textures/particles/explosion01_core_main.dds` | noisy orange fire | large explosions only; too realistic for small cartoon effects |

The other files in that folder (`fire_main`, `fire_sparks_main`, `forcefield_*`, the `*_color` and `*_alpha` strips) are lookup strips or noisy realistic textures: they look wrong as particle shapes.

## The presets

Peak live particles at quality 1 (the `budget` in the module; `Vfx.budget(name)` gives it at the current quality). The mobile ceiling to design to is about 100 particles per emitter per second and a few hundred on screen in total.

| Preset | Call | Use | Layers | Peak particles |
|---|---|---|---|---|
| `thruster` | `attach` + `SetLevel` | rocket, jetpack, boost, exhaust | core, flame, sparks, smoke, light | about 55 at level 1, 80 at boost |
| `impact` | `play` | hit, crash, damage, block | flash, ring, streaks, stars, puff, debris | 26 |
| `pickupPop` | `play` | coin, scrap, gem collected | glow, ring, sparkles | 9 |
| `levelUp` | `play` | zone reached, level up, upgrade bought | flash, two rings, star burst, rising glitter | 39 |
| `dustPuff` | `play` | landing, skid, footstep, ground hit | puffs, chips | 12 |
| `confetti` | `play` | win, record, landing celebration | five colour emitters | 60 |
| `firework` / `fireworks()` | `play` / helper | celebration in the sky | flash, stars, twinkles | 39 per shell |
| `speedLines` | `attach` to the camera | speed, falling, boosting | streaks | about 30 |
| `coinFly()` | helper | rewards fly to the counter | pooled parts + a pop on arrival | up to 12 parts |
| `flashModel()` | helper | hit confirmation on a model | one pooled Highlight | 1 Highlight |

## Fitting a preset to a game

- **One copy per game:** vendor the module once, into a client folder every feature can require (shared client code, not one feature's `Lib` folder), and have later features require that copy. Each copy has its own pool, effects folder, quality setting and palette, so a second copy doubles the pooled instances, ignores `setQuality` called on the first, and the two drift apart when one is tuned.
- **Colour:** pass `color` from the game's palette (`Vfx.palette` is a bright default). Tinted layers derive their whole gradient from that one colour (white-hot centre, lighter start, deeper end), so one colour is enough.
- **Size:** pass `scale` so the effect matches the object: `thruster` scale 1 is a 2-stud nozzle, `impact` 1 is about 8 studs across, `pickupPop` 1 suits a 2-stud pickup, `levelUp` 1 is about 26 studs. Scale multiplies size, speed and acceleration together, so the shape stays the same.
- **Hierarchy:** the size and duration should match what the moment is worth (`references/reward-feedback.md`): pickups are small and fast, zone and level moments are big, the win is the biggest.
- **Quality:** call `Vfx.setQuality(Vfx.autoQuality())` once on the client. Non-critical layers scale their counts; the flash, ring and core (the information) never drop.
- **Side-view speed lines:** `speedLines` is tuned for a forward camera. For streaks crossing a side view (a climbing rocket, a falling character), turn the target so +Z points along the travel, offset it back by 45 x scale, and set the Streaks emitter's Squash negative (-3); the comment above `PRESETS.speedLines` has the exact recipe.
- **New effect:** copy the nearest preset and keep its anatomy. Change one layer at a time, and re-run the self-check after each change.

## Recipe rules (why the numbers look like this)

- **Size curves:** bursts start at 0 or small, reach full size by 10 to 15 % of their life, then shrink to 0 at the end (`0, 0, 0.12, 1.5, 1, 0`). Glows and rings expand fast then slow (`0, 1, 0.35, 7, 1, 9`): ease-out reads as a punch. Smoke grows the whole time.
- **Transparency curves:** stay at 0 for most of the life and fade only in the last 20 to 30 % (`0, 0, 0.8, 0, 1, 1`). Linear fades make everything look weak on a phone.
- **Flashes are short:** 0.1 to 0.22 s. Long flashes look like a light bulb, not an impact.
- **Additive light is rationed.** Against a bright sky, LightEmission 1 with Brightness 3 turns any colour white. Verified values: flash and glow 0.7 at Brightness 1.5 (starting 15 % transparent), rings 0.5 at Brightness 2.5, stars 0.25 to 0.6, flame body 0.2, smoke, confetti and debris 0. The `hot` tint starts at the tint lightened 60 %, never at pure white.
- **Star texture fringes:** `sparkles_main` has dark rays; at LightEmission 0 they show as dark spikes (the old "navy starburst" look). Keep it at 0.25 or more.
- **Purple and blue on a blue sky** are low contrast by nature: lean on size and the ring shape, or pick gold, pink or green for sky moments.
- **Drag** (3 to 7) on burst layers gives a fast start and a soft stop: the cartoon "pop". Without drag, bursts look like explosions in space.
- **Streaks:** `Orientation = VelocityParallel` with `Squash` about 2 stretches the round glow into a speed line along its motion.
- **Confetti:** square texture, `Squash` oscillating between about 1.2 and -0.6 so pieces look like they tumble, `RotSpeed` ±320, gravity about -28 with drag 1.6 so they float down.
- **Thruster direction:** every thruster layer uses `EmissionDirection = Bottom`; the attachment's -Y must point out of the nozzle. Forgetting this sends the flame up through the vehicle.
- **Speed lines:** attached to the camera they stream towards the viewer. For a side-view climb, put the box beside the vehicle and set `EmissionDirection` to the world direction the scenery moves (usually Bottom) so streaks fall past.
- **Locked core:** the thruster core uses `LockedToPart = true` so the hot centre stays on the nozzle when the vehicle moves fast; the flame and smoke are not locked, so they trail behind.

## Verification record

Each preset was rendered in Studio in a temporary folder in Edit mode against the blue sky and a green ground, at 30 studs (small bursts) and 70 studs (level-up, confetti, fireworks), frozen at 0.1 s and 0.3 to 0.5 s. Values in the module are the ones that passed the checklist below after tuning. The old hand-written effects were rendered beside them for comparison: default sparkle texture, dark spikes, white blobs, confetti too small to read at 70 studs.

## Screenshot self-check (do this before reporting any effect as done)

1. In the Edit datamodel, make a temporary folder (for example `workspace.__VfxCheck`) away from the map, with a plain ground part. Never save the place; delete the folder when finished.
2. Load the module source into the session (`loadstring` of the file text) or require the project's copy, call `Vfx.setParent(folder)`.
3. For bursts, call `Vfx.preview(name, position, { color = ..., scale = ..., freezeAt = 0.1 })`: it plays the burst and freezes it (`TimeScale = 0`) at that moment, so the capture shows the effect, not an empty frame. Capture twice: `freezeAt` about 0.1 s (the impact frame) and about 0.4 s (follow-through).
4. For loops, `Vfx.attach(...)` on a stand-in part and capture after a second.
5. Move the real editor camera (`workspace.CurrentCamera.CFrame = CFrame.lookAt(...)`, saving the old CFrame first), wait about a second, then `screen_capture` with no camera arguments. Particles are only simulated near the real camera: a capture with `camera_position` set shows the parts but no particles. Use the game's real camera distance and angle and the background the effect will appear on (sky, ground, dark interior). Restore the camera afterwards.
6. Several previews can share one frame: start each with `task.spawn(Vfx.preview, ...)` so they freeze at their own times.
7. Judging effects in a playtest (emitters driven by the game's own code): first force full quality on the client, `settings().Rendering.QualityLevel = Enum.QualityLevel.Level21`. At Automatic quality a Studio window that is not focused, which it never is while an agent drives it, drops its quality level and throttles emitters, so trails and bursts look thin or missing when the code is right. Set it back to `Enum.QualityLevel.Automatic` when finished. This shows the effect at its best; what a low-end phone draws is the quality scaler's job (`setQuality`).
8. If the capture shows only GUI on black, the Studio window is minimized or hidden and 3D is not being drawn. Ask the user to bring Studio to the front; do not report the effect as checked.

Checklist, judged on the capture:

- [ ] Every layer has the intended texture (no default sparkle where a flame, puff or square was meant).
- [ ] At gameplay distance on a phone-sized view, the effect reads in one glance: you can say what happened.
- [ ] Colours stay saturated against the real background: no white-out on a bright sky, no grey mush on grey ground.
- [ ] There is one clear brightest moment (flash or core) and it sits in front of the smoke.
- [ ] Shapes are chunky and readable: no field of tiny dots, no huge transparent overdraw blob.
- [ ] The size matches the moment's value relative to the game's other effects.
- [ ] The character, vehicle or target is still visible through its own effect.
- [ ] `Vfx.budget(name)` is within the table above, and nothing loops forever by accident.

Record the outcome as an `assessments.visual` entry (subjective basis) if this is part of an audit.
