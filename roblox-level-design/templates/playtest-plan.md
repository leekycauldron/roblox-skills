# Playtest plan: <map name> v<N>

Date: <...> | Build: <place version / commit> | Facilitator: <...> | Players: <count, skill mix, devices>

## What the automated checks already say
- Audit: <critical/major findings open, or "none">; engine verification: <done / not done>
- Not covered by tools: fun, perceived fairness, clarity, comfort, real device performance.

## Hypotheses (one row each; no hypothesis, no test)
| # | Hypothesis | Evidence that prompted it | Measure | Pass | Fail |
|---|---|---|---|---|---|
| 1 | Players spawning at A are not killed before they can act | `exposed_spawn` F03 fixed in v2 | deaths within 5 s of spawn | < 10% of deaths | >= 15% |
| 2 | <...> | | | | |

## Setup
- Mode, team sizes, round length, number of rounds, side swaps (always swap sides for fairness questions).
- Devices: at least one phone on the lowest graphics level.
- Telemetry: <off | on, opt-in recorder, in memory only, random session ids, no personal data>.
  Players told recording is on: <yes>. Events hooked: <kill, objective, checkpoint, ...>.
- What testers are told: the task only. Not the hypotheses.

## Observation protocol
- Watch silently; note where players hesitate, turn around, get lost, die repeatedly, never go.
- Time to first contact; first route chosen from each spawn; where fights actually happen.
- For racing/obby: where runs end, retries per checkpoint, missed checkpoints, off-track moments.
- After play: three questions - where did you feel lost? what felt unfair? what would you do again?

## Sample-size honesty
With n sessions you will reliably see only problems that affect a large share of players.
n = 5 catches a problem affecting 30% of players about 83% of the time; one affecting 10% only about 41%.
Treat everything else as a lead, not a result.

## After the session
1. `python scripts/rld.py telemetry all events.json --layout map.json --analysis vN/analysis.json --out vN/telemetry`
2. Fill results per hypothesis: measure, pass/fail, notes.
3. For each fail: one smallest change (`templates/change-proposal.md`), then re-audit and `compare`.

## Which checks need what
| Check | Needs |
|---|---|
| Offline audit, racing, obby, perf, scoring, compare | Files only |
| Export, engine sightlines, verify, boundary, pathfinding, census | Studio, Edit mode |
| Character probe, timed legs, jump tests | Studio, Play mode (server) |
| Telemetry of real play, fairness by side | A running server and several real clients |
| Device performance | Real devices |
