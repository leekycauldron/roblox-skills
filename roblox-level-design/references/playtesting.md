# Playtesting

Load when: planning how to validate a map, choosing which test to run next, writing a test plan, setting up telemetry, reading heatmaps, turning test results into changes, or checking a change for regressions.

## Contents
- What automation can and cannot claim
- The test ladder
- What each test needs (Edit, Play, server, clients)
- Writing a test plan
- Observation protocol
- Sample sizes
- Telemetry: schema, recording, privacy
- Reading heatmaps and their biases
- From findings to targeted changes
- Before / after comparison and regression checks
- Review checklist

## What automation can and cannot claim
- Static audits and probes verify geometry, reachability, timing and visibility. They are facts about the map.
- Bots and scripted characters follow routes they are given. They do not reproduce human decision-making, attention, confusion, risk appetite, social play or thumb error, and they do not predict enjoyment.
- `rld.py simulate` produces telemetry-format events from synthetic route-following bots so the pipeline (recorder format, heatmaps, summaries) can be tested. It is not a model of human choice; never present its heatmaps as predicted player behaviour.
- Human multiplayer playtesting remains necessary for any claim about balance, flow, fairness, readability in practice, or fun. Say so in every report that stops below rung 4.
- Label every result with its rung and method: "verified by script", "probed in Play mode", "one solo walk-through", "n=6 directed test", "telemetry, n sessions".

## The test ladder
Climb in order; each rung is cheaper than the next and removes problems that would waste the next rung's time [synthesis]. Playtest from the blockout stage onward rather than after art [Level Design Book].

| Rung | Test | Tools | Can tell you | Cannot tell you |
|---|---|---|---|---|
| 1 | Automated static audit | `python scripts/rld.py analyze`, `racing`, `obby`, `perf`, `score`, `contrast`; in Studio the read-only `sightlines`, `verify`, `boundary_check` tools | Unreachable areas, gaps beyond measured reach, dead ends, sightline lengths, exposure, spawn safety geometry, route time asymmetry, complexity vs heuristic budgets, contrast / clutter proxies | Anything about behaviour, runtime performance, or whether a legal route is one players find |
| 2 | Automated in-Studio probes | Studio MCP `execute_luau` + `scripts/analysis/playtest_probe.luau`, `start_stop_play`, `character_navigation`, `screen_capture`, `get_console_output` | Real walk speed, jump height, jump reach, point-to-point times under the real physics and scripts; script errors; what key views look like | Human pathfinding, skill variance, device performance, multiplayer interaction |
| 3 | Solo walk-through | A person (ideally not the builder) plays every route, on the baseline phone if mobile-first | Snags, camera problems, unclear turns, tedious stretches, exploits a person spots, feel of movement | Contested behaviour, balance, how strangers read the map (the builder knows too much) |
| 4 | Small directed multiplayer test | 4-12 testers, a facilitator, a test plan, optional Recorder | Big flow problems, spawn fights, dominant positions, where people get lost, whether hypotheses hold in the large | Small effects, win-rate balance to a few percent, retention |
| 5 | Open telemetry test | Recorder enabled on a published or private build; `rld.py telemetry` | Traffic, deaths, dwell, underused areas, checkpoint failure rates, differences between segments, at scale | Why players did it (pair with observation); anything not instrumented |

Stop rules [synthesis]: do not climb while the rung below has open blocking findings; drop back to rung 1 after any geometry change ("Before / after comparison and regression checks").

## What each test needs (Edit, Play, server, clients)
State the requirement plainly in every plan; do not imply a test was run in a mode it was not.

| Test | Needs | Notes |
|---|---|---|
| `rld.py analyze / racing / obby / perf / score / compare / contrast / simulate / telemetry` | Nothing running: offline Python on exported JSON, PNG or JSONL (`contrast` needs Pillow) | Results are only as fresh as the export |
| Read-only Studio tools: `probe`, `export`, `perf_census`, `sightlines`, `verify`, `boundary_check` (`python scripts/rld.py luau --list`) | Studio open in Edit mode, Studio MCP `execute_luau` | Read the DataModel; no simulation. The localhost bridge (`rld.py bridge`) worked from the Edit datamodel in the tested session |
| `pathfinding` tool (PathfindingService route lengths and times) | Edit mode worked in the tested Studio session, but Roblox does not document Edit-mode behaviour [Roblox engine reference]: probe it | If every status is NoPath, run it in Play mode (Server datamodel) or use the skill's own nav analysis |
| `playtest_probe` tool (size, walk speed, jump apex, reach, timed legs) | Studio Play mode (`start_stop_play`), Server datamodel, a spawned character | Physics and character scripts must be running. HTTP to localhost was refused in Play-mode datamodels in the tested session: return results through `execute_luau`, not the bridge |
| `character_navigation`, in-play `screen_capture`, `get_console_output` | Studio Play mode | One simulated client on the dev machine |
| Solo walk-through | Play mode in Studio, or a published / private place on a real device | Device required for any mobile claim |
| Streaming behaviour | Play mode with StreamingEnabled, ideally a real device | Client view differs from server view [Roblox streaming] |
| `scripts/telemetry/Recorder.luau` (installed by the `install_recorder` tool, WRITES) | A running server: Studio Play (server side), a Studio local server test, or a live server; must be explicitly enabled | Server module; off by default; events are pulled with the `telemetry_dump` tool (Play mode, Server datamodel) |
| Multiplayer interaction on one machine | Studio local server with multiple clients | One PC: no real network, no real devices, one operator |
| Directed multiplayer test | A running Roblox server and multiple real clients (several people, their own devices) | Private or unlisted place recommended |
| Open telemetry test | Live servers, many clients, Recorder enabled, data export path working | Verify the pipeline first with `rld.py simulate` |
| Device performance | A real device on a running server | Never from Studio emulation (`performance.md`) |

## Writing a test plan
One page, written before the test. Template:

| Field | Content |
|---|---|
| Build | Place / version identifier, date, what changed since the last test |
| Rung and mode | From "The test ladder" and "What each test needs (Edit, Play, server, clients)" |
| Goal | One sentence: the decision this test informs |
| Hypotheses | 3-6, each falsifiable, each tied to a design intent |
| Measures | For each hypothesis: the metric, how it is collected, the pass / fail threshold set in advance |
| Testers | Number, how recruited, experience level, devices |
| Tasks / scenario | What testers are asked to do, in neutral wording |
| Instrumentation | Recorder on or off, which event types, screen recording, notes template |
| Not testing | Explicit exclusions so the session is not derailed |
| Exit | What result leads to which action |

Hypothesis pattern: "If [design intent holds], then [observable] will be [threshold] among [who] in [condition]."

Examples (thresholds are starting points, `[synthesis]`; set them from the project's own intent):
| Hypothesis | Measure | Pass / fail |
|---|---|---|
| New players find the first objective without help | Time from first `spawn` to first `objective` event; facilitator notes on wrong turns | Pass if at least 5 of 6 arrive within 2x the probed walking time, unaided |
| Both teams reach mid at the same time | First cross-team `damage` position and time per round | Pass if contact point is within one cell of the intended line in most rounds |
| Jump 7 is hard but fair on touch | `checkpoint` failure table from `rld.py telemetry summary`; device noted | Fail if failure rate is far above neighbouring checkpoints or testers quit there |
| The flank route is a real option | Share of `pos` traffic by route in the heatmap | Fail if the route carries almost no traffic across the session |
| No spawn trapping | `death` events within N seconds of `spawn`, by spawn | Fail if one spawn collects a clear majority of early deaths |

Rules [synthesis]: set thresholds before looking at data; prefer a few sharp hypotheses to a general "see how it plays"; write down the prediction so a surprise is recognisable.

## Observation protocol
Before:
- Verify the build boots, Recorder writes events, and screen recording works. Run rungs 1-2 on the exact build.
- Prepare a notes sheet: timestamp, tester id (not name), location, what happened, quote, severity guess.
- Brief neutrally: what to do, not how or where. Ask testers to think aloud if co-located.

During:
- Do not explain, hint, defend or fix. If a tester is stuck, note the time and wait; intervene only after a set limit (for example 2 minutes) and record that you did.
- Record behaviour first, opinion second: where they went, where they stopped, where they turned the camera, where they died, what they ignored.
- Note the first minute carefully: first-contact confusion cannot be re-observed with the same person.
- Capture devices and input method per tester; touch and mouse findings are different findings.

After:
- Ask open, non-leading questions: what were you trying to do there, what did you expect, where did you feel lost or cheated, what would you tell a friend about this map. Avoid "did you like X".
- Debrief within the team the same day; separate observations (what happened) from interpretations (why) and from proposals (what to change).
- Give each finding: evidence, count of testers affected out of n, rung, severity, confidence.

## Sample sizes
Small samples only find big problems. If a problem affects a fraction p of players, the chance that at least one of n independent testers hits it is 1 - (1 - p)^n (arithmetic, not a cited study):

| Problem affects | n = 5 | n = 10 | n = 20 | n = 50 |
|---|---|---|---|---|
| 30% of players | 83% | 97% | ~100% | ~100% |
| 10% of players | 41% | 65% | 88% | 99% |
| 5% of players | 23% | 40% | 64% | 92% |
| 1% of players | 5% | 10% | 18% | 39% |

Consequences:
- A 5-8 person test is good at finding problems that hit a large share of players (lost at spawn, impossible jump, broken route) and nearly blind to rare ones.
- Seeing a problem once in a small test does not measure its frequency; not seeing one does not show it is absent.
- Small tests cannot support balance claims. A win-rate or route-share difference of a few points needs hundreds of rounds or sessions; compute an interval before claiming a difference, and treat rounds on the same server as correlated, not independent [synthesis].
- Testers are not a random sample: friends, developers and Discord regulars are more skilled and more forgiving than new mobile players [synthesis]. State who they were.
- Use rung 4 for discovery (what is wrong) and rung 5 for measurement (how much).

## Telemetry: schema, recording, privacy
One JSON object per line (`events.jsonl`):

```json
{"t": 132.4, "type": "death", "p": [104.2, 12.0, -88.5], "id": "a3f9c1", "team": "red", "arch": "runner", "data": {"cause": "fall"}}
```

| Field | Meaning |
|---|---|
| `t` | Seconds since the recording / round started |
| `type` | One of `pos`, `death`, `kill`, `damage`, `spawn`, `objective`, `ability`, `checkpoint`, `fall`, `lap`, `collision` |
| `p` | World position `[x, y, z]` in studs |
| `id` | Random per-session id generated by the Recorder; changes every session; never a username or UserId |
| `team` | Team label, if any |
| `arch` | Archetype / class / vehicle label, if any |
| `data` | Small event-specific payload (checkpoint index, cause, lap time, objective name) |

Recording: `scripts/telemetry/Recorder.luau` is an opt-in server module that samples positions on an interval and logs events. It is installed by the `install_recorder` tool (WRITES scripts into ServerScriptService: explicit authorization only) and records only while the attribute `RLD_TelemetryEnabled` is true on its loader Script; enabling it is a project decision the user must make, not the agent. Events live in server memory only (no DataStore) and are pulled page by page with the `telemetry_dump` tool, then merged with `rld.py ingest`. Clear the attribute and remove the scripts afterwards.

Privacy rules [synthesis]:
- Collect only what a hypothesis needs: positions and gameplay events. No usernames, UserIds, chat, device identifiers or anything that links sessions to a person.
- Ids are random per session so sessions cannot be joined across days. Do not add fields that defeat this (for example a persistent player key in `data`).
- Tell testers in directed tests that movement and events are recorded. For open tests, follow Roblox's current terms and policies and the project owner's decision; check them rather than assuming.
- Keep raw files out of the repo (media / data in `.gitignore`), keep them only as long as needed, and share aggregates (heatmaps, tables), not raw traces.
- Validate the pipeline with `python scripts/rld.py simulate` output before collecting from people, so no human session is wasted on a broken recorder.

Commands: `python scripts/rld.py telemetry heatmap events.jsonl --layout layout.json --out dir` (`telemetry_traffic.svg`, `_deaths`, `_kills`, `_combat`, `_objectives`, `_falls`, `_dwell`, per-archetype traffic), `telemetry summary` (counts, per-archetype and per-checkpoint failure tables, `telemetry.spawn_death_share`), `telemetry explain --analysis analysis.json` (`telemetry_avoided.svg`, `telemetry.used_area_share`; correlates avoided areas with exposure, distance from routes, dead ends and death rate), or `telemetry all`.

## Reading heatmaps and their biases
| Map | Shows | Read it for | Main biases |
|---|---|---|---|
| Traffic (`pos` density) | Where players are over time | Used vs unused routes, lane share, whether the intended path is the real path | Spawn areas and chokes are always hot; slow areas look busier than fast ones; streaks follow the sample interval |
| Deaths | Where players die | Killing fields, unfair hazards, spawn traps, difficulty spikes | Shows where victims stood, not where the threat was; high traffic inflates counts, so read deaths per visit, not raw deaths |
| Kills | Where killers stood | Power positions, dominant sightlines | Skilled players and long-range archetypes dominate; pair with deaths to get lines of fire |
| Dwell | Where players stay still or linger | Camping spots, confusion points, AFK spots, puzzle or shop stops | Cannot tell camping from being lost from being idle; check with observation |
| Underused areas (`telemetry explain`) | Cells with little or no traffic | Wasted build effort, unknown routes, unattractive or scary spaces | Could be undiscovered, unrewarding, too exposed, too far, or simply closed in that mode |

General cautions [synthesis]:
- Survivorship: late parts of a linear map only contain players who got that far; low traffic there is partly drop-off, not avoidance. Normalise by players who reached the preceding checkpoint.
- Normalise by sessions, rounds and time: one long session can paint the map.
- Segment before concluding: by team, archetype, device / input if recorded as a label, first session vs experienced, early vs late round.
- Cell size hides or invents features; view at two resolutions and confirm narrow features against the layout.
- Vertical overlap: multi-floor maps need per-level heatmaps or the floors merge.
- Bots and developers pollute data; filter test accounts by time window, and never mix `simulate` output with human data.
- A heatmap is a what, not a why. Use `telemetry explain` to generate candidate reasons (too exposed, far from any route, dead end, lethal), then confirm by watching players.

## From findings to targeted changes
1. Write the finding as evidence -> interpretation -> hypothesis, with rung and n.
2. Rank by severity x share of players affected x confidence. Blockers (cannot progress, crash, spawn trap) first.
3. Choose the smallest change that tests the interpretation. One cause, one change; avoid bundles that make the result unreadable.
4. Predict the measurable effect before building it.

| Finding | Candidate causes | Targeted change (pick one) |
|---|---|---|
| Area unused | Not visible from routes; too exposed; dead end; no reward | Open a sightline or add a landmark; add cover on the approach; connect it through; place an objective or pickup |
| Death cluster at one spot | Long sightline onto a forced path; hazard unreadable; spawn exit watched | Break the sightline with cover; raise hazard contrast; add a second exit or shift the spawn |
| Checkpoint failure spike | Gap too close to max reach; forced camera turn; timing too tight | Shorten the gap or enlarge the landing; straighten the approach; widen the window |
| Players lost at a junction | Options look equal; goal not visible | Differentiate by light, width or landmark; reveal the goal before the turn |
| One route carries almost all traffic | Others slower, riskier or hidden | Equalise travel time; add cover; improve the entrance's visibility |
| Dwell cluster in a strong position | Position too safe with too much view | Add a second approach, lower the cover, or cut the view |
| First contact off the intended line | Route time asymmetry | Adjust one team's path length; re-probe times |

Re-run rung 1 after the change, then the lowest rung able to show the predicted effect.

## Before / after comparison and regression checks
- Snapshot before changing: `analysis.json`, census, score, key screenshots, telemetry summary. Name them by build.
- After: re-export, re-analyse and run `python scripts/rld.py compare before/analysis.json after/analysis.json --out dir` (`compare.md`, `compare.json`). Read metric deltas, resolved findings, new findings and regressions. A change is not done while it introduces a new blocking finding elsewhere.
- Keep conditions equal: same measured movement profile, same thresholds and budgets, same routes, same screenshot viewpoints, same device and spots for performance.
- Geometry fixes commonly break something else [synthesis]: added cover blocks a route or creates a new camping spot; a widened path opens a long sightline; a moved spawn changes first-contact timing; thinning decor removes a landmark. Check routes, sightlines, spawns and timing after every change, not only the metric that was targeted.
- Telemetry before / after: compare rates (deaths per visit, failures per attempt, route share), over similar player mixes and session counts; a difference inside session-to-session noise is not a result. Do not compare a developer test with a public test.
- Keep a short regression list per map (critical path completable, each spawn has a safe exit, no gap above the reach limit, travel-time symmetry within tolerance, perf census within budgets) and run it on every build before any human test.

## Review checklist
- [ ] Each result labelled with rung, mode (Edit / Play / server / clients), build and n.
- [ ] Rungs 1-2 clean on the exact build before human time is spent.
- [ ] Test plan written first: goal, falsifiable hypotheses, measures, thresholds set in advance, exclusions.
- [ ] Observers did not help; observations separated from interpretations and proposals.
- [ ] Sample-size limits stated; no balance or frequency claims from small tests; tester population described.
- [ ] Recorder enabled only by explicit decision; schema respected; no usernames or persistent ids; testers informed; raw data kept out of the repo.
- [ ] Heatmaps normalised (per visit, per session), segmented, checked for survivorship and vertical overlap.
- [ ] `simulate` output used only for pipeline testing and never reported as human behaviour.
- [ ] Each change targets one interpreted cause and has a predicted effect.
- [ ] `rld.py compare` run; regressions resolved; regression list passed.
- [ ] Report states plainly that automation does not predict enjoyment and which human tests are still outstanding.
