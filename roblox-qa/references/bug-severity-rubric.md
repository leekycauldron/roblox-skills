# Bug severity and reporting rubric

The tools emit a `severityHint`. The agent sets the real severity during triage, using this rubric, and records it in `qa/triage.json`. Do not raise a severity to make an audit look thorough, and do not lower one to get a release through.

## Severity

| Level | Definition | Typical examples |
|---|---|---|
| **P0 Critical** | Data loss; purchases charged without the item, or granted twice; a severe exploit; widespread crashes; the game cannot be played | Failed load overwrites saved data. Duplicate receipt fulfilment. Client sets its own currency. Round machine softlocks the whole server. |
| **P1 High** | A major system is broken; progression is corrupted; a serious multiplayer defect; a crash that reproduces | Server error on every join. Laps counted without checkpoints. Temporary buff becomes permanent. Double-spend under concurrent requests. |
| **P2 Medium** | Important behaviour is wrong but play continues | A button unreachable on phones while another route exists. Missing rate limit on a cheap action. Instances leak per respawn. |
| **P3 Low** | Minor functional defect, visual inconsistency, rare edge case | Handler throws on malformed input with no state impact. Small touch target. |
| **P4 Improvement** | Not a defect: quality or technical debt | Deprecated API. Missing type annotations. |

Choose by impact on players and the business, not by how the bug was found. A static-only finding keeps its severity estimate but is listed as suspected until reproduced.

## Report these alongside severity

| Field | Values and meaning |
|---|---|
| Reproduction confidence | **high**: reproduced by an automated test, or every time by hand. **medium**: reproduced more than once, not every time. **low**: seen once, or inferred from code. |
| Expected frequency | How often real players hit it: every session, common action, specific sequence, rare race. Say what the estimate rests on. |
| Affected players | Everyone, one platform, purchasers, players who rejoin quickly, and so on. |
| Business impact | Revenue, refunds and moderation load, retention, trust. "None known" is a valid answer. |
| Blocks release | Yes for open P0. Yes pending explicit review for open P1. P2 case by case. P3 and P4 normally no. |

## Confidence labels used by the tools

- **confirmed**: an invariant was violated in a running server and the evidence is in the results file.
- **suspected**: evidence that needs the code to be read (a state change after a malformed request, a missing retry).
- **info**: an observation with no judgement.
- **static-only**: found by reading or pattern matching; nothing was executed.

Confirmed means the behaviour happened. It does not mean the root cause is known.

## Root cause

State it as one of:

- **confirmed**: you read the cause in the source, and an experiment or the fix proved it (the regression test fails before and passes after).
- **hypothesis**: consistent with the evidence, not yet proven. Say what would prove it.
- **unconfirmed**: not investigated.

Fix causes, not symptoms. Wrapping the failing line in `pcall`, adding a nil check that hides a broken initialization order, or raising a timeout are symptom suppressions; recommend them only when the cause is outside the project's control, and say so.

## Triage file

`qa/triage.json` is a list of rules matched against finding titles (substring, case-insensitive):

```json
[
  { "match": "Duplicate developer product fulfilment", "severity": "P0", "status": "open" },
  { "match": "No server-side rate limit observed on ReplicatedStorage.Remotes.Emote", "severity": "P4", "status": "not-a-bug", "note": "Emotes are intentionally unlimited" },
  { "match": "ScreenGui \"Shop\" is duplicated", "severity": "P2", "status": "waived", "note": "Accepted for this release by <name>, <date>" }
]
```

`status`: `open`, `fixed` (only after a rerun shows the test passing), `waived` (a named person accepted the risk), `not-a-bug`. A waiver turns the release result into CONDITIONAL PASS at best and is printed in the report.

## Bug report contents

Every confirmed bug gets a report matching `schemas/bug_report.json` (`generate_report.py --bugs` drafts them): id, title, severity, affected system, environment, preconditions, exact reproduction steps, expected and actual behaviour, evidence, errors and stack traces, file and line references, root cause with its status, recommended fix, regression test, verification status. See `examples/bug_report_example.json`.

Never set `verificationStatus` to `fix-verified` until the regression test has been executed and passed after the fix.
