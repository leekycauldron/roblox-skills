# Readiness evaluation

Planning is done when a competent execution session could start without asking the founder anything
that changes the game. It is not done when every detail is decided.

```
python <skill>/scripts/planner.py ready --dir planning
```

Exit code 0 means ready. The output has three lists: blockers (must clear), warnings (state them, do not
block on them) and what is safe to delegate.

## What the gate checks

| Check | Passes when | Typical fix |
|---|---|---|
| Track | `project.track` is track1, or track2 with the founder's authorization | Ask once |
| Core loop, satisfaction hook, immediate reward, long-term goal | Each brief field is CONFIRMED, ASSUMED or DELEGATED | Ask the loop and the reward; you may assume the hook and state it |
| Differentiator, solo viability, progression | Same | Usually assumable once the loop is known; say them aloud |
| Monetization | Same | Propose two or three products; get a yes |
| Platform and input | Same | Default is phone first; confirm in passing |
| Success criteria (Track 1) | Same | Only the founder can give this: spend, and what result means continue or stop |
| Priority A questions | None open | Answer, or downgrade if it does not really block |
| Launch scope | At least one P0 feature, none merely PROPOSED | Confirm, mark ASSUMED, or defer |
| Budget | The low end of the elapsed estimate is inside the budget | Cut or defer (`planner.py scope`), do not stretch the budget |
| Conflicts | No pair of live decisions linked by `conflicts_with` | Ask which stands; reject or defer the other |
| High risks | Each has a mitigation, or is accepted | Add the mitigation or have the founder accept it |

Warnings that do not block: scope fits only with parallel execution; P0 features without estimates; no
ad budget recorded; authorizations still `ask`; no repository path or Studio place recorded.

To stop a priority A question from blocking when it does not really block, lower it:
`{"op": "change", "id": "Q-00n", "priority": "B"}`.

## Clearing blockers fast

Blockers are your remaining question list, already ordered. Fields you can reasonably default, set as
ASSUMED in one `apply` and mention the two or three that matter. Ask the founder only for what the table
marks as theirs. Three or four exchanges should take a state with a confirmed loop to ready.

## When it passes

Say:

> Planning is sufficient for implementation. Remaining decisions can be delegated to the execution agents.

Add one line with the counts (confirmed, assumed, delegated) and any warning worth hearing, then offer
the plan. Stop asking questions. If the founder keeps brainstorming, keep recording; readiness is
re-evaluated on every `apply`.

## Forced generation

The founder may ask for the plan while blockers remain. Do it. Do not argue and do not fill the gaps with
invented answers:

- Record what you can as ASSUMED where a default is honestly reasonable, and say which. This never
  covers what only the founder can decide: what is for sale, budgets, the track, the success criteria and
  permissions. If they were asked and did not answer, those stay PROPOSED or UNRESOLVED.
- Leave the rest as it is. `build_handoff.py` prints a "Forced handoff" block at the top of the plan with
  every blocker, and the ledger lists PROPOSED and UNRESOLVED items as not decided.
- In your message, name the two or three open items most likely to cost rework.

A feature that is only PROPOSED cannot be assigned to a task; the plan validator refuses it. Leave it
without a task: the validator then only warns, and the plan lists it under "Awaiting the founder's
approval" with an instruction not to build it. If that leaves the build without something a Track 1 test
needs (typically a product), say so plainly in the release-scope field and record it as a risk, and
reserve what makes adding it later cheap (a save field, a config entry) only if that is free.
