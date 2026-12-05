# Scope management

## Priorities

| Priority | Meaning | Track 1 default |
|---|---|---|
| P0 | Without it the game is not playable or not commercially testable | Build |
| P1 | Valuable if time permits | Only after every P0 is done and tested |
| P2 | Improvement once the game has shown traction | Not built |
| P3 | Long-term expansion | Not built |

"Commercially testable" means: a new player can complete the loop, something is for sale and the
purchase works, progress saves, and the first-session funnel is measured. Those are P0 in every Track 1
plan, even though none is the fun part: persistence, at least one product, analytics events, a QA pass.
What is sold needs the founder's yes: if it is still PROPOSED when a plan is forced, it stays out of the
tasks, and the plan must say the build is not yet commercially testable.

Test for P0: if this were missing, would the experiment's result be meaningless or the game broken? If
the honest answer is "it would be less good", it is P1.

## Recording a feature

```json
{"op": "feature", "name": "Launch tower map", "priority": "P0", "status": "ASSUMED",
 "description": "One shared tower with a pad per player and visible height bands",
 "specialists": ["roblox-level-design"], "agent_hours": 0.75}
```

Status says who approved it (CONFIRMED needs the founder's words; ASSUMED is yours; PROPOSED is not in the
build). Priority says when it would be built. A DEFERRED feature drops to P2 automatically.

## Estimating

Estimate each P0 feature in agent hours (how long an agent works on it) and, separately, human hours
(time the founder must spend: creating passes and products, supplying or approving assets, publishing,
device testing). Consider:

- **Reuse**: an existing module turns hours into minutes. Check before estimating.
- **Assets**: anything that must be modelled, drawn or recorded by hand is expensive; prefer primitives,
  the free library and generated assets, and say which.
- **Agent capability**: code, config, UI from tokens and greybox maps are fast. Art quality, animation
  and "feel" need iteration and a human eye.
- **Integration**: each system that touches others adds lead time. Count the integration and fix waves.
- **Testing**: QA, a UI device audit and a static performance pass are part of the build.

Rough agent-time sizes for a simple game, to be corrected by what the repository already has: shared
foundation 0.5 h; a single core interaction with feedback 1 h; an economy with two upgrade tracks and
simulation 0.5 to 0.75 h; one small map 0.75 h; HUD plus two or three panels 1 h; persistence 0.25 to
0.5 h; passes and products 0.5 h; event catalog 0.4 h; QA and review 0.75 h. These are planning
heuristics, not measurements; replace them with the execution plan's task budgets once tasks exist.

## Three time figures

`planner.py scope` reports them separately; never merge them:

- **Agent execution time**: the sum of feature estimates.
- **Human intervention time**: the founder's own minutes.
- **Elapsed time**: a range. The high end is everything in sequence. The low end assumes up to three
  parallel lanes plus 30% for integration and review. Parallel execution does not remove integration,
  review, Studio contention or the founder's steps.

Verdict against `budgets.development.elapsed_hours`: `within` (even sequential fits), `at_risk` (fits
only with parallel execution), `over` (does not fit even in parallel; blocks readiness).

## When scope is too large

Propose cuts; do not propose more time. In order:

1. P1 items pretending to be P0.
2. Second instances of anything: a second map, currency, upgrade track, game mode.
3. Content volume: 12 pets instead of 40, 5 bands instead of 20.
4. Features that need other players to function.
5. Custom systems that a default Roblox behaviour could replace (default movement, default camera).
6. Polish beyond the core interaction: the one moment the ad will show gets the polish.

Say what each cut saves and what the experiment loses (usually nothing it was measuring). Apply with
`defer`. If the founder keeps an over-budget scope, set the budget to the real number with their
confirmation; do not leave a 5 h label on a 12 h plan.

## Scope creep during the conversation

New ideas arrive as PROPOSED features at P2 or P3 unless the founder says they are needed for launch. Ask
once: "essential for launch, or a later update?" Deferred ideas are kept in `deferred-ideas.md` and
listed in the plan as excluded, so they are not lost and not built.

## Reuse first

Before estimating or planning new systems, look for what exists, where the founder allows: this
repository, other game repositories the founder points to, shared modules, the place's existing
assets. Candidates: data persistence, currency, upgrades, inventory, shops, game passes and developer
products, notifications, onboarding, analytics module, personal plots, round management, movement, UI
components and tokens, effects, audio, modular environment kits.

Record each as a `reuse` entry with `decision`: `reuse`, `adapt`, `build_new` or `unknown`, and the
source. Ask the founder once where shared code lives if it is not obvious. Two cautions:

- Do not import a whole system when ten lines would do; a big dependency costs integration time.
- Note framework improvements you notice as P3 ideas. They do not spend the current game's budget.

The execution session re-verifies reuse against the real repository; the plan says so.
