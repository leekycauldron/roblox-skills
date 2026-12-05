---
name: roblox-qa
description: Tests, audits and debugs Roblox experiences through Roblox Studio's MCP server with static analysis, real multi-client playtests, static RemoteEvent audits, mocked DataStore and purchase-receipt tests, regression suites and a release gate. Use when asked to QA or audit a Roblox game, find or reproduce a bug, review RemoteEvent handlers, test saving, purchases, multiplayer, respawn, rounds or mobile UI, run regression tests, fix a bug and prove the fix, or decide whether a build is ready to release.
metadata:
  version: "1.0.0"
---

# Roblox QA

The local bridge and report generator require Python 3.10 or later. Studio tests require a connected Roblox Studio MCP server. Selene, luau-lsp, and StyLua are optional static analysis tools.

Find real bugs in a Roblox experience with evidence, and keep fixed bugs fixed. The skill is a kit of Luau modules that runs inside Studio plus two Python tools. Scripts live in `scripts/`; read a reference file only when its topic comes up.

## Ground rules

1. **Read-only by default.** Audits and test runs do not change game code. Edit game scripts only when the user has asked for a fix (mode 7).
2. **Never claim what did not run.** Every result is labelled: executed (with how many real clients), static-only, skipped, or blocked. A static finding is never "tested". A 1-client run says nothing about multiplayer.
3. **Never touch production.** No real DataStore writes, no real purchases, no Creator Hub changes, no `save_place`, no publishing. Persistence and purchase tests use mocks or report `blocked`.
4. **Review client-server security in source.** Identify the handlers that control game state and verify their validation and ownership checks.
5. **Evidence over opinion.** Report what was measured. Separate confirmed defects, suspected defects and style notes. Do not inflate severity, and do not rewrite working code because it is not how you would write it.
6. **One agent per Studio.** If the place shows another tool's instances or sessions stop unexpectedly, another agent is using it: ask for a dedicated Studio instance.
7. **Always uninstall.** Finish every session with `QA.uninstall()` and report its output.

## Setup (every session)

1. `list_roblox_studios`; pick the Studio (confirm with the user if several). It must be in Edit mode.
2. Start the bridge in the background, pointing at the game's project directory (results go to `<project>/qa/out`):
   `python <skill>/scripts/qa_bridge.py --project <project dir>`
3. Load the kit, `execute_luau` in the **Edit** datamodel:
   ```lua
   return loadstring(game:GetService("HttpService"):GetAsync("http://127.0.0.1:38917/bundle.luau", true))()("http://127.0.0.1:38917")
   ```
   The kit is now `shared.RobloxQA` (called `QA` below). Each call returns a short summary and saves full JSON to `qa/out`; read the JSON with file tools.

No Python, another port, or tool limits: see `references/studio-mcp.md`.

## Workflow

**1. Discover.** `QA.inspect()` writes `profile_draft.json`: scripts, services, remotes with handlers, systems detected, test infrastructure. Its genre and system guesses are keyword counts. Read the core scripts, then write `<project>/qa/game_profile.json` with a `confirmed` block (format: `schemas/game_profile.json`). The profile is what turns generic probes into game-specific tests: valid gameplay requests per remote, transactions, temporary effects, state machines, products, racing checkpoints. Do not invent systems the game does not have.

**2. Plan.** Choose suites from the systems that exist. State the plan, what each part needs (profile data, instrumentation, client count), and what will not be covered.

**3. Static pass** (nothing executes): `QA.static()`, `QA.remotes()`, `QA.ui()`. Optional: `QA.exportSources()` then `python scripts/static_tools.py --src <project>/qa/out/src`. Rules and their false-positive patterns: `references/static-analysis.md`.

**4. Runtime pass.**
```lua
QA.install{ instrument = true }   -- instrument: mocks for DataStore and Marketplace. Local copies only.
QA.run{ players = 2, suites = { "lifecycle", "respawn" } }   -- returns at once
QA.wait(25)                       -- repeat until it reports finished (keep each call under 30 s)
```
Run suites in groups, one session each, so a failure in one cannot disturb the next: `{"lifecycle","respawn"}`, `{"economy","physics","purchases"}`, `{"datastore","multiplayer"}`, `{"state","memory"}`, then project suites. Options: `tests`, `exclude`, `seed`, `timeout`, `network = { delayMs, jitterMs, lossPercent }`.

| Suite | Covers | Needs |
|---|---|---|
| `lifecycle` | startup errors, spawn, late join, leave cleanup | nothing |
| `respawn` | duplicated GUIs and characters, effects surviving death, multiplying handlers | profile for the last two |
| `economy` | impossible balances, transaction exactness, double-spend races | profile |
| `datastore` | failed load overwriting data, failed saves, invalid values, old save formats | instrumentation |
| `purchases` | duplicate, concurrent, unknown and orphaned receipts | instrumentation, product ids |
| `multiplayer` | simultaneous joins and leaves, concurrent actions, full server | 2+ clients |
| `physics` | network ownership, racing checkpoint order | profile |
| `state` | softlocks, stranded rounds after a leave, invalid transitions | profile |
| `memory` | instance and memory growth per respawn and per join/leave | nothing |

**5. Triage.** For each finding: read the code, decide confirmed bug / not a bug / needs more evidence, set severity with `references/bug-severity-rubric.md`, record it in `qa/triage.json`. Suspected findings must be resolved by reading, not forwarded as bugs.

**6. Report.** `QA.uninstall()`, then `python scripts/generate_report.py --qa-dir <project>/qa --bugs` writes `qa_report.md`, the release recommendation and draft bug reports. Complete the drafts (`schemas/bug_report.json`). Give the user the report with coverage limits stated plainly.

## Modes

| Request | Do |
|---|---|
| **1 Full audit** | Workflow 1–6, all applicable suites |
| **2 Targeted debugging** | Reproduce first. Narrow with `QA.run{ tests = {...} }` or a Play session with `QA.manual(true)` and live `execute_luau` (`references/studio-mcp.md`). State the root cause as confirmed or hypothesis. |
| **3 Regression** | Run project suites plus the suites for systems the change touched; compare with `--baseline` |
| **4 Security audit** | `QA.remotes()`, read each state-changing handler and check its server-side validation (`references/client-server-security.md`) |
| **5 Multiplayer** | `players >= 2`; `multiplayer`, `lifecycle`, `state`, then again with `network` (`references/multiplayer-testing.md`) |
| **6 Pre-release** | `references/release-checklist.md`; the report's PASS / CONDITIONAL PASS / BLOCKED / INSUFFICIENT TEST COVERAGE is a recommendation. Never publish. |
| **7 Fix and verify** | Only when the user authorizes changes. Below. |

## Fix and verify

1. Reproduce the bug with a test that fails. If no built-in test shows it, write a project test first (`references/regression-testing.md`).
2. Read the implementation; identify the root cause, not the symptom.
3. Make the smallest change that removes the cause. No unrelated refactoring; no change to design, balance, prices or player-facing behaviour beyond the request.
4. Rerun the failing test, then the suites for the touched system.
5. Report the diff, before and after results (`--baseline`), and anything not re-verified. Say "fixed" only when the test that failed now passes in an executed run. Keep the test in the project's suite.

## Working with other skills

QA verifies that systems work as designed; these decide the design. Consult one when a finding is really a design question, and continue without it (saying so) when it is not installed: `roblox-economy` (balance, pricing), `roblox-game-feel` (responsiveness, combat feel), `roblox-level-design` (geometry, spatial fairness), `roblox-ui-design` (visual quality, layout), `roblox-performance` (frame time, memory optimisation), `roblox-analytics` (instrumentation, funnels). Roblox's own Studio skills (`get_roblox_skill`): `rbx-unit-test`, `rbx-debug`, `rbx-device-simulator-lua`, `rbx-network-simulator`, `rbx-perf-profiling`.

## References

| Read | When |
|---|---|
| `references/studio-mcp.md` | Kit API, MCP limits, recovery from a stuck session, no-bridge fallback |
| `references/roblox-testing.md` | What can run in which datamodel; determinism; unit tests vs these suites |
| `references/static-analysis.md` | Rule list, tool integration, known false positives |
| `references/client-server-security.md` | Static remote audits and server-side validation |
| `references/datastore-reliability.md` | Mock controls, persistence tests, what Studio cannot test |
| `references/monetization-testing.md` | Receipt tests, game passes, the fulfilment contract |
| `references/multiplayer-testing.md` | Multi-client scenarios, latency simulation, limits |
| `references/mobile-testing.md` | UI sweep, input checklist |
| `references/gameplay-systems.md` | Economy, combat, racing, rounds, memory |
| `references/regression-testing.md` | Writing project tests; test and context API |
| `references/bug-severity-rubric.md` | Severity, confidence, triage file, bug report fields |
| `references/release-checklist.md` | Release gate and manual checklist |

## Always tell the user

What was executed and with how many clients; what was only read; what was skipped or blocked and why; that tests ran in Studio, with at most 8 clients, one server, mocked persistence and purchases, and no real devices; and that a passing run is not proof of a bug-free game.
