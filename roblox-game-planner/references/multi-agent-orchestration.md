# Multi-agent orchestration

How to turn a launch scope into `planning/execution-plan.json`. The receiving session is the lead; it
may have subagents, parallel sessions, worktrees and several Studio instances, or none of them. The plan
must work either way.

## Model

- A **task** is one work package for one skill (or the lead).
- A **wave** is a set of tasks that may run at the same time. Wave n starts when wave n-1 is integrated.
  `depends_on` must point to earlier waves.
- With no parallel capability, the lead runs tasks in wave order, one at a time. Nothing else changes.
  The validator prints both timings: parallel (the longest task of each wave, summed) and sequential.

Parallelism saves elapsed time only where tasks are truly independent, and it adds integration and
review time. Report agent time, the founder's own time and elapsed time as three separate figures.

## Task kinds

| Kind | Owner | Purpose |
|---|---|---|
| `foundation` | lead | Structure, shared contracts, data, before any parallel work |
| `build` | specialist or lead | Produces part of the game |
| `integration` | lead | Connects the parts; resolves interface mismatches |
| `review` | specialist | QA, performance, UI audit, feel validation, economy re-check |
| `fix` | lead (may call a specialist) | Resolves critical findings and re-tests them |
| `release_check` | lead | Final regression, persistence, monetization, mobile check, founder handover |

The validator requires a foundation task when any wave has two or more tasks, an integration task when
there are two or more build tasks, and at least one review task.

## A typical shape (adapt it)

| Wave | Tasks |
|---|---|
| 0 | Lead: project structure, config, data schema, remotes, service interfaces, naming, ownership |
| 1 | In parallel: core interaction (game-feel), map (level-design), numbers (economy), UI (ui-design), event catalog (analytics) |
| 2 | Lead: gameplay to economy, UI to state, analytics call sites, map and assets, mismatches |
| 3+ | Review: QA in the Studio; static performance Guard alongside from files; then UI device audit, feel validation, each in its own wave if they share one Studio |
| next | Lead: fix critical findings, re-test |
| last | Lead: release check and handover |

If the project uses Rojo, start sync in wave 0. On Windows, use the
[roblox-rojo skill](../../roblox-rojo/SKILL.md) and run `rojo.ps1 up` to keep the server available
across build sessions. On other platforms, follow the project's sync instructions. For new games,
assign join safety to the wave 0 foundation using the companion `roblox-level-design` skill's
JoinGuard and JoinCover modules. Route spawn moves through `JoinGuard.teleport` when using these
modules.

Shrink it. A two-specialist update may be: lead foundation is skipped (nothing shared changes), one
build wave, lead integration, one QA wave. Do not add agents to look parallel.

## Ownership

Every task lists `owns.files` and `owns.studio_instances`: the only things it may create or modify.

- Two tasks in the same wave must not own overlapping paths (a folder overlaps everything under it).
  The validator rejects it.
- The lead owns shared architecture (`lead.owns`): contracts, data layer, entry-point scripts, project
  file. A specialist task that claims a lead-owned path is rejected. A specialist needing a contract
  change asks the lead.
- Give a specialist a leaf: its own folder, or one config file (for example the economy config module
  whose shape the lead fixed).
- Reports and scratch output need an owner too (`qa/`, `perf-out/`, `planning/economy/`).
- The same path may pass from one task to a later wave's task; that is a hand-over, not a conflict.
- With no repository yet, use `src/server`, `src/client`, `src/shared`, `planning/`, `qa/` and note in
  `lead.notes` that paths are the intended layout. The plan tells the lead what to do when source does
  not reach Studio from files: then no task is file-only and writers run one at a time.

## Shared contracts

Fixed by the lead in wave 0 and listed in `shared_contracts`: remote names, direction and payloads; the
saved data schema; the shape of config modules; the map layout and tags. Write each `spec` so two agents
who never talk produce compatible code. State what the client may never send.

## Studio contention

Git worktrees isolate files. They do not isolate a Roblox Studio place.

| `studio_access` | Meaning | Same wave, same Studio |
|---|---|---|
| `none` | Works from files (or from exported data) | Always fine |
| `read` | Inspects the place in Edit mode | Fine |
| `write` | Creates or changes instances in Edit mode | Allowed with disjoint instance ownership; the lead applies writes one at a time (validator warns) |
| `playtest` | Starts a play session, or needs Edit mode undisturbed | Exclusive: no other playtest or write task in that wave (validator errors) |

So the review phase is serial per Studio: QA, UI device audit and feel measurement each need the play
session. Put them in consecutive waves, and run file-only work (performance Guard, economy re-simulation,
report writing) alongside. If the founder has several Studio instances open on copies of the place, give
tasks different `studio_slot` values and they may share a wave.

Prefer packages that produce isolated scripts, modules or asset packages from files, integrated by the
lead, over several agents editing the place at once. Each specialist removes its temporary tooling
(`ReplicatedStorage.__...`) and stops its bridge before returning.

## Work package fields

Required by `schemas/task-package.schema.json`; rendered into the plan with `templates/specialist-task.md`.

| Field | Write it so that |
|---|---|
| `id`, `title`, `kind`, `skill`, `mode` | `mode` names the skill's own mode ("DESIGN then BUILD") |
| `objective` | A stranger knows what done looks like; one or two sentences |
| `inputs` | Names the files, contracts and facts it needs; no "see plan" |
| `decisions`, `features` | Ids from the state; the renderer inlines their text |
| `contracts` | Contract ids it must build against |
| `owns`, `studio_access`, `studio_slot` | Exact and minimal |
| `depends_on`, `wave` | Real dependencies only; do not serialize independent work |
| `outputs` | Files, instances, reports by name |
| `acceptance` | Checkable statements, with numbers where the design has them |
| `time_budget_minutes`, `human_minutes` | Honest; a task that needs the founder says so |
| `out_of_scope` | The adjacent things this agent will be tempted to do |
| `integration` | What the lead or a neighbour needs from it, and stubs to use meanwhile |

Every package returns: work completed; files and instances modified; tests executed and results
(executed, static-only, skipped or blocked); known limitations; unresolved blockers; integration notes.

## Autonomy and stop conditions

The plan authorizes the lead to make reasonable, reversible decisions inside the approved scope and to
record them. It asks the founder only when: a critical requirement is missing; two confirmed
requirements conflict; an irreversible action is needed; the scope must change materially; an essential
tool or permission is unavailable; or the decision significantly changes the gameplay.

Never pre-authorized: publishing, spending money or Robux, purchasing assets, enabling production
telemetry or ads, writing to production DataStores, destructive operations.

## What the validator checks

`validate_execution_plan.py plan.json --state project-state.json`:

- schema; unknown, self and cyclic dependencies; dependencies in the same or a later wave
- overlapping ownership in a wave; specialists claiming lead-owned paths
- two playtests, or a playtest with a write, in one Studio in one wave
- missing foundation, integration or review tasks; foundation or integration not owned by the lead
- unknown contracts, features or decisions
- launch features no task delivers; tasks building DEFERRED, REJECTED, PROPOSED or P2/P3 features
- warnings: unapproved P1 work in a Track 1 plan, a PROPOSED launch feature with no task, no analytics
  task in a Track 1 plan, task budgets over the development budget (in parallel, or only in sequence),
  a task listing an input from a task in its own wave, concurrent Studio writers

It cannot see meaning: a behaviour nobody owns, a contract missing a field, an acceptance criterion that
only a specialist's tool can judge. Do the orphan check in `workflows/implementation-handoff.md`.

`validate_dependencies.py` runs the graph checks alone and prints the waves.
