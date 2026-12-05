# Validation record

What has actually been executed, with results. Anything not listed as run has not been run.

Last updated 2026-12-01. Environment: Windows 11, Python 3.14.3, Roblox Studio 0.748 with the built-in MCP server, an empty unsaved baseplate place (`Place1`), one local player, 60 FPS.

## Executed and passing

### Python test suite

`python -m unittest discover -s tests`: **47 tests, all pass.**

| Area | Tests | What is proven |
|---|---|---|
| Offline source scan | 7 | each of the 16 scored code rules fires on its deliberately broken fixture file; the 9 healthy control files produce zero findings; commented-out code is ignored; server-only rules do not fire on client files |
| Genre profiles | 6 | every genre's weights sum to 100 and cover all 13 categories; racing weights movement above shooters and combat at 0; overrides renormalise; a target can be switched off; every target names a metric that a tool's source really emits |
| Scoring | 14 | severity ordering; heuristic findings weigh less and are capped at 30 points; repeats diminish; measured and code-pattern counts are separate; a metric outside its target becomes a finding and one inside does not; the same measurement is judged differently by genre; suppression; bounded subjective adjustment; static-only and failed-tool handling |
| Before/after | 2 | lower-is-better metrics marked better or worse; design-choice metrics marked only "changed"; noise threshold; resolved findings and regressions listed |
| Charts | 3 | line, histogram and timeline render as well-formed SVG; baseline overlay; empty and non-finite data handled; axis ticks cover the data |
| Report | 3 | full CLI run with a baseline produces every required section, charts, `audit_results.json`; traversal export for level design; clear error when `raw/` is missing |
| Repository consistency | 4 | shared Luau blocks in all 14 tools match their sources; tool file structure; finding categories valid; schemas parse |
| Result collection | 3 | a result printed in pieces is reassembled from a log file and saved under the tool's or a given name; a missing piece or unknown id saves nothing and fails; the installer lists only tools that exist |
| Documentation | 5 | skill frontmatter meets the spec; every metric, finding id and file path named in the docs exists in the code; every guide is reachable from `SKILL.md` |

### What `execute_luau` allows, by datamodel

| | Edit | Client | Server |
|---|---|---|---|
| `loadstring` | works | `loadstring() is not available` | `loadstring() is not available` |
| HTTP to `127.0.0.1` | works | `Http requests can only be executed by game server` | `Assistant HTTP permissions are not configured` |

So the bridge loader is Edit-only. Runtime tools were run through the install route (`scripts/_install.luau`: ModuleScripts in `ReplicatedStorage.__GameFeelTools`, results printed and collected from Studio's log by `scripts/collect_results.py`). Studio's log cuts lines at about 1,020 characters; 700-character pieces came through intact for every result (up to 8 pieces).

### Fixture self-test in a playtest

Procedure in `tests/studio/README.md`, both variants, final tool code.

- **Broken variant: `check_expected.py` 23 passed, 0 failed.**
- **Healthy variant: `check_expected.py` 32 passed, 0 failed.**

| Tool | Datamodel | Broken variant | Healthy variant |
|---|---|---|---|
| `inspect_gameplay` | Edit | RESPAWN_DELAY_LONG (15 s) | no findings |
| `source_scan` | Edit | 8 rules hit, the 7 expected among them | KEYBOARD_ONLY_ACTION only (true of the fixture) |
| `movement_audit` (drive) | Client | JUMP_INCONSISTENT (14% and 26% in two runs); 1.37 s to full speed | jump height varies 1.5%; full speed in one frame |
| `input_latency_audit` | Client | 266 ms to first feedback, 12 of 12 inputs | 0.1 ms, 12 of 12 inputs |
| `combat_audit` | Client | HIT_NO_FEEDBACK, ATTACK_ANIM_LOW_PRIORITY; damage 900 ms after input | no findings; damage at 66 ms; feedback on 23 of 23 hits |
| `camera_audit` | Client | CAMERA_SHAKE_EXCESSIVE (peaks 12 and 32 degrees in two runs) | peak 0.48 degrees |
| `audio_audit` | Client | AUDIO_REPETITIVE (19 identical repeats in 20 plays) | no findings |
| `gameplay_telemetry` | Client | REWARD_NO_FEEDBACK (6 of 6 rewards) | no findings |
| `vfx_audit` | Edit, Client | PARTICLES_EXCESSIVE, EMITTER_RATE_OVER_CAP | no findings |
| `mobile_audit` | Edit, Client | TOUCH_TARGET_SMALL, BUTTON_OVER_JUMP_AREA, TEXT_TOO_SMALL | no findings |
| `animation_audit` | Edit, Client | ran, no findings | ran, no findings |
| `network_audit` (traffic) | Server | REMOTE_SPAM (60 messages a second) | 10 a second, no finding |
| `network_audit` (echo install, measure, remove) | Server, Client | ran once: 40 sent, 0 lost, 34 ms median round trip; remote removed afterwards | not run |
| `physics_audit` | Edit, Server | PHYSICS_FLING (3 events) | no findings |
| `performance_audit` | Client, Server | ran, no findings | ran (client only), no findings |

Also verified in the same session:

- **Module unit tests** (`tests/studio/module_tests.luau`, Edit): 31 passed, 0 failed.
- **Fixture build and removal:** built and removed three times (broken, healthy, broken). After each removal no instance with `GameFeel` in its name remained and `Players.RespawnTime` was back to 3.
- **Tool cleanup:** after stopping all recorders and `echo_remove`, no `__GameFeel` object other than the installed tools folder remained in the Client or Server datamodel.
- **Repeatability:** `movement_audit` drive run twice on the healthy variant. Top speed, time to full speed, air time and jump distance were identical; jump height differed 2.9% and time to apex 5% (one frame). `generate_report.py --baseline` reported no regressions between the two.
- **Driving input:** the MCP keyboard tool's key presses reached `UserInputService.InputBegan` and were timed by the recorders; three recorders ran over the same presses.

### Defects found by this run and fixed

| Where | Defect | Fix |
|---|---|---|
| `movement_audit` | no jumps measured: `Humanoid.FloorMaterial` reports the floor for several frames after takeoff | airborne is read from the humanoid state |
| `_watch.luau` (combat, latency, telemetry) | `Sound.Played` does not fire when `Play()` restarts a sound that is still playing, so hits sharing a Sound with another event looked silent | playing sounds are polled for a backwards `TimePosition` |
| `audio_audit` | default character sounds counted as ungrouped project sounds; random pitch occasionally landing on equal values flagged as repetitive | character sounds excluded; repetitive needs at least half of back-to-back plays identical |
| `animation_audit` | the default facial "mood" animation (length 0 on avatars without an animatable head) reported as failed to load | mood tracks excluded |
| `performance_audit` | Studio's own memory (3.3 GB on an empty place) reported as high client memory | total memory is not judged in Studio |
| `feel_lib.compare` | sub-frame changes in ping and near-zero percentages reported as regressions | absolute noise floors of 5 ms and 1 percentage point |
| `tests/studio/expected.json` | expected PHYSICS_JITTER, which the fixture never plants | expectation removed for the broken variant |
| Bridge loader | assumed to work in play datamodels | install and collect route added |

## Not executed

- `movement_audit` observe mode, `network_audit` echo modes on the healthy variant, and `performance_audit` on the healthy server.
- `HitFeedback` at runtime (compiled and loaded only). The other five modules were unit-tested, not used inside a running game.
- `collect_results.py` against a macOS Studio log (the path is from documentation).
- The paste fallback (sending a whole tool file as `execute_luau` code in a play datamodel).
- Server-side HTTP with `127.0.0.1` added to the Assistant HTTP allow list.
- Any real game: every runtime result above is from the skill's own fixture on a baseplate.
- The skill driven end to end by an agent from a user prompt (no eval runs were done).
- The `roblox-level-design` hand-off.

## Known measurement limits seen in this run

- Times are quantised to the frame. `movement_audit` reported `input_to_motion_ms` of 0 and a stop distance of 0 on the default character, which really does start and stop within one to two frames (confirmed with a per-frame trace); treat sub-frame values as "under one frame".
- `frame_ms_max` is a single worst frame and varied between identical runs (18 to 26 ms); the before/after comparison can list it as a regression.
- Shake peaks from an unbounded random shake vary run to run by design (12 to 32 degrees).

## Not testable in this environment

- Physical touch-to-display latency, real phones, thermal behaviour.
- Realistic network conditions (no simulation was applied) and multiple clients.
- Whether effects are readable or the game is enjoyable.
