---
name: roblox-game-feel
description: Design, audit, measure, tune and validate the moment-to-moment feel of Roblox games - movement and character controllers, combat responsiveness, hit feedback, camera, animation, VFX, audio, physics interactions, input latency, mobile controls, reward presentation, pacing and networked responsiveness. Use whenever a Roblox game or mechanic should feel better, snappier, juicier, weightier, more responsive or more polished; when asked to audit or score game feel, find why controls feel laggy, floaty, stiff or unsatisfying, add screen shake, hit-stop, hit markers, damage numbers, input buffering, coyote time or camera effects; or to measure input latency, jump arcs, attack timing or frame time in Roblox Studio. Ships Luau measurement tools run through the Roblox Studio MCP, reusable feedback modules, and Python scoring and report tools. Works from source code alone when Studio is not connected.
license: Proprietary - internal use only
metadata:
  version: "1.1.2"
---

# Roblox game feel

Runtime measurement needs Roblox Studio with its built-in MCP server enabled. Report tools need Python 3.9+ (standard library only). Offline source analysis needs neither Studio nor network.

Game feel is what the player perceives between pressing a button and understanding what happened: how fast the game answers, how clearly it answers, and whether the answer matches the fantasy. This skill makes that measurable. It measures first, judges against the game's own intent second, and changes things last.

Paths below are relative to this skill's folder.

## Ground rules

These hold in every mode. Each one protects the players, the project or the credibility of the audit.

1. **Read-only unless told otherwise.** AUDIT and VALIDATE never edit the game's own content; the one thing they may add, with the user's OK, is the temporary tools folder described in step 3, removed when the audit ends. Only edit when the user has asked for changes in this conversation, and never publish or touch a live experience without explicit authorisation. Measurement tools run inside a playtest, whose state is discarded when it stops.
2. **Measured, static, heuristic and subjective are different kinds of claim.** Every finding carries a `basis`. Never present a code-pattern match or a design opinion as a measurement, and never report a test you did not run. If the environment cannot reproduce a condition (real phone, 200 ms ping, 20 players), say so in the report.
3. **Judge against this game's intent, not a universal standard.** Slow acceleration is a defect in a precision platformer and the whole point of a truck simulator. Build the profile (step 2) before judging anything.
4. **Server authority is not negotiable.** Responsiveness comes from predicting cosmetics locally (animation, sound, hit marker) and reconciling. Never make damage, cooldowns or hit validation client-authoritative, and never weaken a server check, to make something feel faster.
5. **Feedback must inform before it decorates.** An effect that hides the fight, shake that moves the aim point, or a flash with no meaning is negative polish. Respect `GuiService.ReducedMotionEnabled` and give shake and flash an intensity setting.
6. **No manipulative design.** Do not tune for compulsion, fake scarcity, deceptive reward presentation or purchase pressure, least of all for young players. Optimise for the player enjoying the game.
7. **One variable at a time when tuning,** with a baseline before and a re-measurement after, so the cause of an improvement is known and a regression can be reverted.

## Modes

| Mode | Use when | Edits the place? |
|---|---|---|
| DESIGN | Defining how a new mechanic should feel: timings, curves, feedback plan | No (produces a spec) |
| AUDIT | "What is wrong with the feel?" Default mode | No |
| IMPLEMENT | Applying approved improvements in the game's existing architecture | Yes, after approval |
| TUNE | Iterating parameters against measurements | Yes, after approval |
| VALIDATE | Confirming an improvement and checking for regressions | No |

If the request does not say, start in AUDIT. Moving from AUDIT to IMPLEMENT needs the user's go-ahead on a specific list of changes.

## Step 1: find out what you can do here

Do not assume tool names; discover them.

- List connected Studio instances (`list_roblox_studios` or equivalent). With several open, confirm which place is the target. If the place is in use by someone else or by another agent session, do not start playtests or edit it without checking.
- Note which Studio MCP tools exist: script reading and search, `execute_luau`, play control, console output, keyboard and mouse input, screen or video capture. `references/studio-mcp.md` maps each capability to what this skill uses it for, and what to do when one is missing.
- If the Studio MCP lists its own skills, load the relevant ones (performance profiling, device simulator, network simulator, debugging) when you reach those steps.
- **No Studio:** work from source. Run `python scripts/static_scan.py <source_dir> --out <run>/raw/static_scan.json`, read the code, and state plainly in the report that nothing was measured at runtime.

## Step 2: profile the game

Run `scripts/inspect_gameplay.luau` (Edit datamodel), read the main client and server scripts it points to, and write two files in the run folder:

- `game_profile.json` (`schemas/game_profile.json`): genre, audience, devices, camera, character size, movement mechanics, combat type, multiplayer setup, budgets. Every fact is tagged `intended`, `measured` or `inferred`.
- `feel_profile.json` (`schemas/feel_profile.json`): the genre key, intended experience in the team's words, any weight or target overrides, known-intentional behaviour to suppress.

The tool's genre guess is an inference from words in the code. Ask the user to confirm genre and intended feel if they have not said; that one answer changes what counts as a problem. Then read the matching guide in `genres/` (shooters, hero-shooters, battlegrounds, racing, platformers, simulators, incremental-games, survival). For a hybrid, read both and set weights by hand.

## Step 3: measure

Create a run folder (for example `feel-audit/2026-01-15-baseline/`). Each tool returns one JSON result, saved as `<run>/raw/<tool>.json`.

**Running a tool.** Start the bridge, which serves the tools to Studio and keeps results out of your context:

```
python scripts/bridge.py <run_dir>          # leave running; stop it by its process id when done
```

In the **Edit** datamodel, Studio fetches the tool and posts the result straight to disk:

```lua
local H = game:GetService("HttpService")
local B = "http://127.0.0.1:47615"
local json = loadstring(H:GetAsync(B .. "/tool/vfx_audit", true))({})
return H:PostAsync(B .. "/result/vfx_audit", json)
```

In the **Client and Server** datamodels `execute_luau` has neither `loadstring` nor HTTP. Before the playtest, install the tools as temporary ModuleScripts (this adds `ReplicatedStorage.__GameFeelTools` to the place, so ask the user first):

```lua
-- Edit datamodel
return loadstring(H:GetAsync(B .. "/install", true))({ confirm = true })
-- Client or Server datamodel, during the playtest
return require(game.ReplicatedStorage.__GameFeelTools.movement_audit)({ mode = "drive" })
```

The call returns a short summary with an id; save the full result from Studio's log with `python scripts/collect_results.py <run_dir> <id>`. Remove the folder afterwards with `{ action = "remove" }` in Edit.

The table passed in overrides the tool's `CONFIG`. If the place must not be edited at all, paste the tool file into `execute_luau` instead. Details: `references/studio-mcp.md`.

**The tools.** Read a tool's header comment before first use; it states exactly what it measures and what it cannot.

| Tool | Datamodel | While it records | Scores |
|---|---|---|---|
| `inspect_gameplay` | Edit | nothing | profile, pacing |
| `source_scan` | Edit | nothing (code heuristics) | several |
| `mobile_audit` | Edit or Client | set a phone viewport first | mobile |
| `vfx_audit` | Edit, then Client | trigger the heaviest effects | visual |
| `audio_audit` | Edit, then Client | walk, attack, collect, open menus | audio |
| `animation_audit` | Edit, then Client | move, jump, attack | animation |
| `physics_audit` | Edit, then Server | throw, push, destroy, drive | physics |
| `network_audit` | any; Server and Client for traffic and echo | play normally | network |
| `movement_audit` | Client | `drive` mode steers the character itself; `observe` records real input | movement |
| `input_latency_audit` | Client | press each action 10 to 20 times, spaced out | input |
| `combat_audit` | Client | attack a dummy or NPC repeatedly | combat |
| `camera_audit` | Client | sprint, land, attack, take damage; leave the mouse alone | camera |
| `performance_audit` | Client and Server | once idle, once during the busiest moment | performance |
| `gameplay_telemetry` | Client | start at spawn, play a real session | pacing |

Recorders (`input_latency_audit`, `combat_audit`, `camera_audit`, `animation_audit`, `audio_audit`, `gameplay_telemetry`, `movement_audit` in observe mode, `network_audit` traffic) take `action = "start"`, then you drive the game with the MCP keyboard and mouse tools or ask the user to play, then `action = "stop"`. Use `action = "run"` with a `duration` when inputs can be sent in the same step.

Pick tools by the request and the genre weights; a racing game does not need `combat_audit`. Run what matters, not everything.

**What tools cannot see.** Readability of effects, telegraph clarity, animation quality, audio mix, and whether it is fun. For those, capture screenshots or video through the MCP, and judge against the checklists in `references/`. Record such judgements as `assessments` in the feel profile so they are reported as subjective.

## Step 4: report

```
python scripts/generate_report.py <run_dir> [--baseline <earlier_run_dir>]
```

This merges results, applies genre weights and targets, scores 13 categories and writes `report.md`, `audit_results.json`, `charts/*.svg` and, when movement was measured, `traversal_capabilities.json` for level design. Scoring rules: `references/scoring-rubric.md`.

Before generating, write `<run_dir>/summary.md`: three to six sentences a producer could act on, leading with the highest-impact problems and what fixing them would change for the player. After generating, read the report and verify every heuristic finding you intend to stand behind by reading the flagged code; delete or suppress the false ones (with a reason) and regenerate. Recommendations must be specific: name the script, the value and the change. "Add more particles" or "make movement smoother" is not a recommendation.

Tell the user where the report is, the overall score with its coverage, the top three to five findings, and what was not tested.

## IMPLEMENT and TUNE

1. Baseline first: a complete run folder for the mechanic in question.
2. Read how the game already does it. Extend the existing input, effect and networking code where it works; replace only what is broken. `modules/` holds optional reference implementations (`FeedbackController`, `CameraFeedback`, `HitFeedback`, `InputBuffer`, `EffectPool`, `AudioVariation`, `VfxPresets`): adapt them to the project's conventions, do not bolt on a parallel architecture.
3. Put every tunable in one place (a config module or attributes), with the original values recorded, so presets and rollback are one edit.
4. Change one thing, re-run the same tools in the same way into a new run folder, and compare with `--baseline`. Keep what measurably helps and matches the intended feel; revert what does not.
5. Measurements say whether it is faster or more consistent, not whether it feels right. Ask for a human playtest before calling a feel change done, on a phone if the game is mobile-first.

## Visual effects: start from the presets

Particles, flames, bursts, hit flashes, pickup pops, celebrations and speed lines are where guessing costs the most iterations. Do not write ParticleEmitter values from scratch.

1. Start from `modules/VfxPresets.luau`: `thruster`, `impact`, `pickupPop`, `levelUp`, `dustPuff`, `confetti`, `firework` / `fireworks()`, `speedLines`, `coinFly()`, `flashModel()`. Copy it once per game into client code every feature can require (not one feature's folder) and call it from the existing feedback code; keep its API.
2. Fit it to the game with `color` (one colour from the game's palette; each layer derives its gradient) and `scale` (object size). Call `setQuality(autoQuality())` once. Change the preset's layer values only when a screenshot shows a problem, one layer at a time.
3. An effect no preset covers: copy the nearest preset's layer anatomy (flash or core, ring or streaks, accents, body) and follow the rules in `references/vfx-presets.md`: only its listed textures (verified to load), curves not constants, rationed LightEmission (white-out on bright skies is the usual failure), ZOffset ordering, mobile counts.
4. **Self-check before reporting.** Render each new or changed effect in Studio (temporary folder in Edit, `Vfx.preview` freezes a burst mid-flight), move the real editor camera to the game's camera distance (a `screen_capture` with its own camera position shows no particles), capture against the real background, and go through the checklist in `references/vfx-presets.md`. Fix and re-capture until it passes. In a playtest, force `settings().Rendering.QualityLevel = Enum.QualityLevel.Level21` on the client first; at Automatic an unfocused Studio throttles emitters and effects look missing. If captures show no 3D (GUI on black), Studio is minimized: ask the user, and do not call the effect checked. Delete the temporary folder; never save the place.
5. Special cases recorded from shipped games: trails in a treadmill view, the per-game Highlight budget table (`references/vfx-design.md`); world machines timed by one server event (`references/network-responsiveness.md`); distance-scaled shake and presentation scale when progression multiplies speed (`references/camera-design.md`); the personal reward beat on a shared impact (`references/reward-feedback.md`).

Technique and numbers by domain: `references/movement-design.md`, `combat-design.md`, `camera-design.md`, `animation-design.md`, `vfx-design.md`, `audio-design.md`, `physics-interactions.md`, `network-responsiveness.md`, `reward-feedback.md`, `mobile-controls.md`, `accessibility.md`. Start with `references/game-feel-fundamentals.md` if the problem is vague ("it just feels off").

## VALIDATE

Re-run the baseline's tools the same way, generate with `--baseline`, and check: target metrics moved as intended, nothing listed under regressions (frame time, latency, traffic), no new findings. For the skill's own self-test on a scratch place, see `tests/studio/README.md`.

## Clean up

- Stop any recorder you started (`action = "stop"`), remove the echo remote (`network_audit` mode `echo_remove`), stop the playtest, remove the installed tools (`/install` with `action = "remove"`, in Edit), stop the bridge.
- Restore any Studio setting you changed (network simulation, device emulation).
- Search the place for `__GameFeel` and confirm nothing remains. Apart from the installed tools folder, the tools create only temporary objects inside a running playtest.
- If you edited the game, list every changed script and value in your final message so the change can be reviewed or reverted.

## Working with other skills

`traversal_capabilities.json` and `game_profile.json` are the hand-off to `roblox-level-design` (measured speeds, jump height and distance, character size, ability ranges). Interfaces for UI, economy, QA, performance and analytics skills are in `references/integration.md`. None of them is required.

Where the principles and platform facts in this skill come from, and what could not be verified: `references/research-notes.md`.
