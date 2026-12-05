# Project state management

`planning/project-state.json` is the single source of truth. Everything else in `planning/` is generated
from it or checked against it.

```
planning/
├── project-state.json      the state (schema: schemas/project-state.schema.json)
├── decisions.md            generated: brief, decisions by status, what changed
├── open-questions.md       generated: open by priority, and answered (do not re-ask)
├── deferred-ideas.md       generated: deferred, rejected, post-validation backlog
├── execution-plan.json     written at handoff (schema: schemas/execution-plan.schema.json)
├── implementation-plan.md  written at handoff from templates/implementation-plan.md
└── execution-prompt.md     generated: the paste-ready handoff
```

Put `planning/` at the root of the game's project. If the working directory is not a game project (no
source, no place), still create it there unless the founder names another location. One state per game;
for a second game use a second folder (`--dir planning/<game-id>`).

## Commands

| Command | Purpose |
|---|---|
| `planner.py init --dir planning --title "..." [--track track1] [--kind live_update]` | New state. Track 1 starts with a 5 h ASSUMED budget |
| `planner.py apply --dir planning` (ops on stdin, or `--ops-file`) | Record. All-or-nothing; prints ids, readiness and `next:` |
| `planner.py status --dir planning [--full]` | Short status, or everything |
| `planner.py scope --dir planning` | Hours by priority, elapsed range, budget verdict, cut candidates |
| `planner.py ready --dir planning` | Readiness gate; exit code 0 or 1 |
| `planner.py check --dir planning` | Validate after a manual edit and regenerate the views |
| `planner.py snapshot --dir planning [--out file]` | Portable copy of the whole state |
| `planner.py resume --dir planning [--from snapshot]` | Restore and print where planning stands |
| `validate_project_state.py planning/project-state.json [--ready]` | The same checks, standalone |

Editing the JSON by hand is allowed; run `check` afterwards. Prefer `apply`: it assigns ids, timestamps
and history for you.

## Ops

Every op is an object with `"op"`. Ids are assigned by the tool and printed back.

| Op | Required | Optional |
|---|---|---|
| `brief` | `key`, `value` | `status` (default PROPOSED), `founder_said`, `reason` |
| `decide` | `topic`, `statement` | `status`, `founder_said`, `rationale`, `delegate_to`, `conflicts_with` (list of decision ids), `condition`, `answers` (question id) |
| `change` | `id` plus any field to change | `reason`. Works on decisions, features, risks, questions, reuse, ... |
| `confirm` | `id`, `founder_said` | |
| `defer` | `id` | `reason`, `priority` (features default to P2) |
| `reject` | `id` | `reason` |
| `ask` | `text` | `priority` A, B or C (default B) |
| `answer` | `id`, `answer` | `status`: answered (default), assumed (asked, not answered, you chose a default), delegated, dropped (no longer relevant) |
| `feature` | `name`, `priority` | `description`, `status`, `founder_said`, `condition`, `specialists`, `agent_hours`, `human_hours`, `depends_on`, `reuse`, `note` |
| `add` | `to`, `item` | `to` is risks, reuse, competitors, research or dependencies |
| `set` | `path`, `value` | Paths: `project.working_title`, `project.track`, `project.kind`, `project.status`, `project.track2_authorization`, `budgets.*`, `codebase.*`, `facts.*`, `authorizations.*` |
| `note` | `summary` | History entry only |

**Brief keys:** `pitch`, `core_concept`, `target_audience`, `core_loop`, `satisfaction_hook`,
`immediate_reward`, `long_term_goal`, `differentiator`, `first_seconds_clarity`, `solo_viability`,
`progression`, `economy`, `monetization`, `multiplayer`, `visual_direction`, `ui_requirements`,
`platform_input`, `technical_constraints`, `commercial_hypothesis`, `success_criteria`.

**Decision topics:** concept, audience, competitors, core_loop, mechanics, progression, economy,
monetization, multiplayer, visual, ui, mobile, onboarding, content, technical, reuse, budget, validation,
scope, process, other.

**`add` items:** risks `{text, severity: high|medium|low, mitigation, status}`; reuse `{system, source,
decision: reuse|adapt|build_new|unknown, note}`; competitors `{name, relation: direct|adjacent, note,
evidence, source, as_of}`; research `{question, finding, evidence, source, as_of}`; dependencies `{text,
kind: tool|asset|access|system|human, status: available|unverified|missing, note}`. `evidence` is one of
verified, third_party_estimate, founder_observation, agent_hypothesis, unvalidated.

**Changing a brief field:** send `brief` again with the new value and a `reason`; the old value goes to
the history. Brief fields have no id.

**Conditional approval** ("fine if it's cheap"): CONFIRMED with `condition` set; the plan prints the
condition next to the item, and the task that builds it should carry it as an acceptance criterion.

**Ids** are sequential per collection (`D-001`, `D-002`, ...), so an op may refer to an item created
earlier in the same batch.

**Codebase:** `codebase.path`, `codebase.studio_place`, `codebase.sync` (Rojo or Studio-only),
`codebase.summary`.

**Facts** (`facts.*`, free text): the shared game facts every specialist needs. Suggested keys: `genre`,
`camera`, `avatar`, `max_players`, `session_length`, `loop_duration`, `intended_feel`,
`performance_target`. They render as a table in the plan's section E.

**Track:** `init` starts `undecided` unless `--track` is given. Setting `project.track` to `track1` adds
the 5 h ASSUMED development budget if none is set.

**Budgets:** `budgets.development.elapsed_hours`, `budgets.validation.ad_spend`, `.currency`,
`.window_days` (default 7), each group with a `status`.

**Authorizations** (`granted`, `denied` or `ask`): `edit_source`, `build_in_studio`,
`install_temp_tooling`, `save_place`. Publishing, spending, buying assets, production telemetry and
destructive operations cannot be granted here.

## Rules the tool enforces

- CONFIRMED (brief, decision, feature) needs `founder_said`.
- DELEGATED needs `delegate_to`.
- DEFERRED or REJECTED features cannot be P0 or P1; a launch feature cannot depend on one.
- Two CONFIRMED decisions linked by `conflicts_with` are refused. Record the newer one as UNRESOLVED with
  the link; readiness stays blocked until one of the pair is rejected or deferred.
- Changing a decision's statement updates the recorded answer of the question it closed.
- Track 2 needs `project.track2_authorization`.
- An already-asked question is not added twice; the tool prints the earlier answer instead.
- A failed `apply` saves nothing.

## Changing a decision

Use `change` on the item, with `reason`. The previous value goes into `history` and appears under "What
changed" in `decisions.md`. Then check what the change invalidates: features that depended on it,
estimates, decisions that now conflict. Tell the founder in one sentence if anything does.

## Without file access

Keep the same structure in your working memory for the conversation and tell the founder once that
nothing is saved outside this chat. On request, print a snapshot: a fenced `json` block holding the whole
state in the schema's shape. A later session with file access restores it with
`planner.py resume --dir planning --from <file containing the snapshot>`. Never claim a state file was
written when it was not.
