# Pre-release validation

The release result is computed by `scripts/generate_report.py` from the files in `qa/out`. It is a recommendation to the developer. **Never publish, and never call `save_place`, because tests passed.**

## Results

| Result | Meaning |
|---|---|
| **PASS** | No open confirmed P0–P2 defect, no failing test without a cause, and every required area has runtime evidence |
| **CONDITIONAL PASS** | Open confirmed P2s, suspected P0/P1s not yet resolved, unexplained failing tests, or waived findings. Each needs a named decision. |
| **BLOCKED** | An open confirmed P0, or an open confirmed P1 pending explicit review |
| **INSUFFICIENT TEST COVERAGE** | A required area has no executed test. Static inspection never satisfies a required runtime area. |

A PASS means the behaviours that were tested worked in Studio. It is not a statement that the game has no bugs.

## Default gate

| Area | Evidence required | Required |
|---|---|---|
| Core gameplay | `lifecycle`, `respawn` executed | always |
| Runtime errors | `lifecycle.boot_errors` executed; server and client logs reviewed | always |
| Static security review | `remote_audit.json` produced | always |
| Multiplayer | `multiplayer` suite executed in a run with 2 or more clients | when MaxPlayers > 1 |
| Persistence | `datastore` suite executed with the mock | when the game saves data |
| Monetization | `purchases` suite executed with mocked receipts | when the game sells anything |
| Mobile UI | `ui_audit.json` produced and not blocked | always |
| Static analysis | `static_analysis.json` produced | always |
| Economy, state machines, memory, project regression suite | Executed tests | optional by default |

Change the gate per project with `qa/release_gate.json` (copy `schemas/release_gate.json`) and `--gate`. Make `regression` required once a project has its own suite.

## Procedure

1. Record the build: place version or commit, Studio version, date.
2. `shared.RobloxQA.inspect()`; update `qa/game_profile.json` if systems or remotes changed since the last release.
3. Static pass: `static()`, `remotes()`, `ui()`, and `exportSources()` + `scripts/static_tools.py` when selene or luau-lsp is installed.
4. Runtime pass on a local copy, instrumented, with at least 2 clients. Run suites in separate sessions when the full run is long:
   `{ "lifecycle", "respawn" }`, `{ "economy", "physics", "purchases" }`, `{ "datastore", "multiplayer" }`, `{ "state", "memory" }`, then the project's own suites.
5. Rerun `multiplayer` and `state` once with `network = { delayMs = 150, jitterMs = 40 }`.
6. Triage every finding (`qa/triage.json`), confirm or dismiss the suspected ones by reading the code.
7. `QA.uninstall()`; confirm it reports 0 kit instances remaining and all instrumented scripts restored.
8. `python scripts/generate_report.py --qa-dir qa --baseline <last release results> --bugs`.
9. Give the developer the report, with the manual checklist below marked tested, failed or not tested.

## Manual checklist (not automated)

Player onboarding
- [ ] A new player with no save reaches the core loop without help; the tutorial cannot be skipped into a broken state.
- [ ] First-session rewards, starter items and default settings are present.

Core loop
- [ ] One full loop played by a human on desktop and on a phone device view.
- [ ] Win, lose, quit and idle paths each return the player to a playable state.

Data
- [ ] Session locking and `BindToClose` reviewed in code (not testable in Studio).
- [ ] Save format changes have a migration and a `saveFixtures` entry for the previous format.
- [ ] Autosave frequency stays inside DataStore budgets at MaxPlayers.

Monetization
- [ ] Product and pass ids and prices in code match the Creator Hub.
- [ ] One real test purchase of each new product in a private test place, by the developer.
- [ ] Purchase UI respects `PolicyService` restrictions.

Multiplayer and scale
- [ ] Behaviour above 8 players considered: anything that scales with player count (loops over players, per-player remotes, leaderboards).
- [ ] Cross-server features (teleports, messaging, matchmaking) exercised in a private server, or reported as not tested.

Platform
- [ ] Mobile checklist in `mobile-testing.md` completed for each enabled platform.
- [ ] Real-device check on at least one low-end phone, or reported as not done.

Release mechanics
- [ ] QA kit, fixtures and `ManualConfig` are not in the place being published (`QA.uninstall()` output).
- [ ] No debug commands, test remotes or admin backdoors left enabled.
- [ ] Rollback plan: previous place version noted; data changes are backward compatible with it.

## What to say when coverage is missing

List each untested area with the reason (blocked by environment, no profile data, out of time) and what would be needed to test it. If the developer chooses to ship anyway, record that as their decision; do not convert INSUFFICIENT TEST COVERAGE into PASS.
