# Audio design

Measure structure and repetition with `scripts/audio_audit.luau`. Balance and character need ears: capture video with sound or ask a person to listen, and record conclusions as `assessments.audio`.

Sound is the cheapest strong feedback channel. It is processed faster than vision, works off-screen, and a good impact sound makes the same animation feel twice as heavy. It is also the channel most often left unfinished.

## Coverage: does every action have a sound?

Walk the list and note what is silent. `input_latency_audit` reports how many inputs were answered by a sound (`inputs_with_sound`).

| Event | Needs | Notes |
|---|---|---|
| UI press | click on press, not release | a separate dull sound for disabled or refused |
| Movement | footsteps by surface, jump, land, dash | cadence must match animation |
| Attack start | swoosh, shot, cast | begins with the animation, not the hit |
| Impact | hit on flesh, armour, world | the most important sound in combat games |
| Taking damage | hurt, shield break | plus direction where possible |
| Ability | charge, release, cooldown ready | "ready" cue lets players stop watching the icon |
| Reward | collect, sell, level up, purchase | scale by size; see `reward-feedback.md` |
| Elimination | distinct confirm | biggest combat cue |
| Ambience and music | bed, state changes | crossfade over 0.5 to 2 s; never hard cut |

## Layering

Build important sounds from parts that can be mixed and varied independently:

- **Transient:** the first few milliseconds; a click, crack or thump. Carries timing and punch.
- **Body:** the main character of the sound over the next 50 to 200 ms.
- **Texture:** material or element detail (metal ring, fire crackle).
- **Tail:** room and distance; where the sound sits in the world.

Weak impacts are usually missing the transient or drowned by a long tail. If one asset must do, pick one with a sharp start.

## Repetition

The ear spots an identical repeat within two or three plays. For anything that fires often:

- Vary `PlaybackSpeed` by plus or minus 5 to 10 percent and volume by a few percent each play.
- Rotate three to five variants and never play the same one twice in a row.
- Throttle: a minimum interval of 30 to 50 ms and a cap on concurrent copies, so twenty simultaneous hits do not become one distorted blast (AUDIO_STACKING).
- Scale pitch and volume slightly with intensity (damage dealt, fall speed).

`modules/AudioVariation.luau` does all four. `audio_audit` measures `repeat_identical_pct` and lists the worst offenders.

## Who hears what

- **Local-only feedback** (my UI, my hit marker, my footsteps at full volume): play on the owning client only. `SoundService:PlayLocalSound` or a Sound under `PlayerGui` or the camera.
- **World sounds others need** (gunfire, footsteps of enemies, abilities): positional, played on every client from a server event. Set `RollOffMinDistance` and `RollOffMaxDistance` deliberately; the default maximum of 10,000 studs makes a one-shot audible across the whole map (SOUND_3D_NO_ROLLOFF).
- In competitive games, what enemies can hear is a mechanic. Make it consistent: same sound, same distance, for everyone.
- Your own actions should be louder and drier than the same actions by others.

## Mix and categories

- Put every Sound in a `SoundGroup` (Music, SFX, UI, Ambience, Voice) and expose a slider per group. Ungrouped sounds ignore the player's settings (SOUNDS_UNGROUPED, NO_AUDIO_CATEGORIES).
- Keep `Volume` between about 0.3 and 1. Values far above 1 mean the asset needs normalising (SOUND_VERY_LOUD).
- Duck music and ambience briefly under the most important cues (elimination, level up) instead of making those cues louder.
- Limit simultaneous voices per category; past a couple of dozen, nothing is distinguishable (AUDIO_CONCURRENCY_HIGH).
- New work can use the audio graph (`AudioPlayer`, `AudioEmitter`, `AudioListener`, `Wire`), which Roblox now recommends over `Sound`. Do not migrate a working game just for this; `audio_audit` inspects `Sound` instances and only counts `AudioPlayer`s.

## Timing

Sound must land with the visual. Trigger it from the same event or animation marker, preload assets (`ContentProvider:PreloadAsync`) so the first play is not late, and avoid any yield between the event and `Play()`.

## Accessibility and licensing

- Never make sound the only carrier of critical information; pair it with a visual. Many mobile players have sound off.
- Provide separate volume controls and a mute for music.
- Use only audio the studio has rights to: Roblox-provided library audio under its terms, licensed packs with the licence on file, or original work. Do not pull assets from other games or unlicensed uploads. The tools never download or insert audio.
