# Implementation handoff

Produces three files in `planning/`: `execution-plan.json` (tasks), `implementation-plan.md` (the full
plan) and `execution-prompt.md` (the plan wrapped as a prompt, ready to paste into a new coding session).
The reader of these files has never seen the planning conversation.

## 1. Complete the state

Before writing tasks, make sure the state holds what the plan will need. In one `apply`:

- **Features**: every piece of the launch scope as a P0 `feature` with `specialists`, `agent_hours` and,
  where the founder must act (creating passes, publishing, supplying assets), `human_hours`. Ideas that
  were discussed and not chosen stay PROPOSED, DEFERRED or REJECTED; they still go in, so the plan can
  exclude them by name.
- **Reuse**: what exists already (`references/scope-management.md`, "Reuse first").
- **Risks** with mitigations, **dependencies** (tools, assets, access) with their status.
- **Assumptions**: remaining brief fields as ASSUMED; C-level detail as DELEGATED with a target.
- **Facts**: `facts.*` (genre, camera, avatar, players per server, session length, loop duration, intended
  feel, performance target) and `codebase.*` (path, Studio place, Rojo or not). Whatever is unknown about
  the codebase, say it is unknown.
- **Founder-only items, asked together in one message** (the one-question rule does not apply here):
  whether the build session may edit the repository, build in the development place, install the
  specialists' temporary tooling and save the place; where the project and any reusable project code
  live; and any priority A question still open. Record `granted`, `denied` or leave `ask`. Never record
  a grant or an answer they did not give.

Run `planner.py ready` and `planner.py scope`. If scope is over budget, propose cuts now.

## 2. Write the execution plan

Read `references/specialist-skill-registry.md` (what each skill needs and can run alongside) and
`references/multi-agent-orchestration.md` (waves, ownership, Studio contention). Then write
`planning/execution-plan.json`:

- `lead.owns`: shared architecture paths and instances.
- `shared_contracts`: remotes, data schema, config shape, map layout. Enough that two agents could build
  to them without talking.
- `tasks`: one work package each (`schemas/task-package.schema.json`). Give every task an objective a
  stranger could execute, exact ownership, measurable acceptance criteria, a time budget and explicit
  out-of-scope lines. "Make the UI better" and "build a good map" are not tasks.

For a new game with no repository yet, use the conventional layout (`src/server`, `src/client`,
`src/shared`, `planning/`, `qa/`) and say in `lead.notes` that paths are the intended layout.

Before validating, run the orphan check by hand; the validator cannot see these:

- Every piece of data that crosses between two tasks is in a contract (remote payloads, config fields,
  ids, function signatures). Walk the core loop once and name the contract for each hop.
- Every content row in section C and every behaviour in section B has exactly one owning task.
- No task needs the output of another task in its own wave. Either the lead fixes that value in wave 0,
  or the consumer gets a stub, or one of them moves.
- Each acceptance criterion can be judged by someone without the specialist skill's own tools, or there is
  at least one such criterion per task.
- A conditional approval's condition appears as an acceptance criterion.

Choose specialists by what the game needs, not to use all seven. A pure economy rebalance of a live game
may be two tasks. Combine small related jobs into one package instead of spawning an agent for each.

```
python <skill>/scripts/validate_execution_plan.py planning/execution-plan.json --state planning/project-state.json
```

Fix every error. Errors mean real problems: a launch feature nobody builds, a deferred feature somebody
does, two agents owning one file in the same wave, two playtests in one Studio at once, a cycle.

## 3. Write the plan

```
python <skill>/scripts/build_handoff.py scaffold --dir planning
```

This creates `implementation-plan.md` with sections A to I. The blocks between `<!-- AUTO:... -->`
markers are rendered from the state and the tasks; leave them alone. The rest is about 36 narrative
fields. Do not edit them one by one:

```
python <skill>/scripts/build_handoff.py fields --dir planning          # numbered list with guidance
# write planning/narrative.json: a JSON list of texts in that order (or {"7": "..."} for some of them)
python <skill>/scripts/build_handoff.py fill --dir planning --from planning/narrative.json
```

Multi-line values (tables, numbered lists) are placed in their own paragraph automatically. For each field:

- Write from the state. If a fact you want to write is not in the state, record it first (as ASSUMED if
  it is your default), then write it. This is what keeps the plan honest about who decided what.
- Be concrete: seconds, counts, names, which side computes what. The guidance inside each `{{FILL}}`
  says what belongs there.
- Where the game has none of something, write "none" and why; do not leave the field vague.
- Do not refer to the conversation ("as discussed"). The checker rejects it.
- Prices, benchmarks and thresholds are hypotheses or the founder's judgment; label them so.

After any later change to the state or tasks: `build_handoff.py refresh --dir planning`.

## 4. Check and generate

```
python <skill>/scripts/build_handoff.py check --dir planning     # must print OK
python <skill>/scripts/build_handoff.py prompt --dir planning    # writes execution-prompt.md
```

`check` fails on unfilled fields, stale AUTO blocks, missing sections, references to the conversation,
`TBD`/`TODO` in the narrative, and any execution-plan error. It warns, without failing, on a forced
handoff. `prompt` also marks the project `plan_generated`.

If subagents are available, give a fresh one only `execution-prompt.md` and ask what contradicts, what
nobody owns and what it would have to ask the founder. Fix what it finds, then `refresh` and `prompt`
again. This helps catch gaps that the automated checker cannot evaluate.

## 5. Tell the founder

Three or four lines: where `execution-prompt.md` is and that pasting it into a new coding session starts
the build; the scope and the time figures (parallel, sequential, their own time); what is ASSUMED or
unresolved that they may want to settle first; and the manual steps that will come back to them
(creating products, publishing, starting ads).

## What the receiving session is told

The plan's section I and the prompt wrapper instruct it to: inspect the real repository and Studio;
discover whether subagents, parallel sessions, worktrees or several Studio instances exist; read the
specialist skills; build the wave 0 foundation itself; delegate packages; review against acceptance
criteria; integrate; test; fix; and report. It may decide anything reversible inside the scope and must
stop for the founder only for missing critical requirements, conflicting confirmed requirements,
irreversible actions, material scope changes, missing tools or permissions, or changes to how the game
plays. If it has no subagents it runs the same packages in order and says so.
