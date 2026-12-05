# Scoring rubric

How `scripts/generate_report.py` turns tool results into scores (implementation in `scripts/feel_lib.py`), and how to use and explain them.

## What the score is

A weighted checklist of known feel problems, scaled 0 to 100. It is good for tracking one game across changes and for ranking what to fix. It is a heuristic. It has not been validated against enjoyment, retention or revenue, and reports must not imply otherwise; the generated report says so in its summary. Two different games' scores are not comparable unless the same tools were run in the same way.

## Categories

Thirteen, each scored 0 to 100:

input, movement, combat, animation, camera, visual, audio, physics, mobile, network, pacing, performance, coherence.

The first twelve have a primary tool. **Coherence** (do the channels agree in timing and weight; does the feel match the fantasy) has none: it is only scored if a reviewer supplies a score with a rationale.

## From findings to a category score

A category starts at 100 and loses points for each finding in it:

| Severity | Points | Meaning |
|---|---|---|
| critical | 30 | breaks play or security |
| major | 14 | most players will feel it |
| minor | 5 | polish |
| info | 0 | context; never scored |

Adjustments:

- **Confidence:** high x1, medium x0.75, low x0.5.
- **Basis:** code-pattern (`heuristic`) findings count x0.7, and all heuristic findings together can remove at most 30 points from a category. A pattern match is a lead to verify, so it cannot sink a category on its own.
- **Repeats:** the second occurrence of the same finding id counts half, the third a quarter, and so on. Twenty scripts with the same mistake is one problem with a large fix, not twenty problems.
- **Suppressed** findings (marked intentional in the feel profile, with a reason) are listed but cost nothing.

## Basis: keeping kinds of evidence apart

Every finding has one:

| Basis | Source | Treat as |
|---|---|---|
| `measured` | runtime samples from a playtest | evidence, within the stated limitations |
| `static` | read directly from instance properties | fact about the place as built |
| `target` | a measured metric outside the profile's range | evidence that it differs from the genre convention; whether that is a problem depends on intent |
| `heuristic` | substring pattern near a line of code | a lead: read the code before repeating it |
| `subjective` | a reviewer's judgement | opinion, labelled as such |

The report's score table shows measured and code-pattern counts in separate columns and says, per category, whether the evidence was runtime measurement, static inspection only, or reviewer judgement.

## Targets

`schemas/genre_profiles.json` holds default ranges per genre for some metrics, plus universal ones (for example first feedback within 100 ms at p95). A measured metric outside its range becomes a `target` finding. A feel profile can change a range or set it to `null` to switch it off, which is the right move when the "violation" is the intended feel. Never leave a target finding in a report without checking it against the stated intent.

## Subjective assessments

In `feel_profile.json`:

```json
"assessments": {
  "camera":    { "adjust": -8, "rationale": "Follow is rigid; sprint has no camera response.", "assessor": "agent" },
  "coherence": { "score": 60,  "rationale": "Impact sounds are heavy but animations are light and fast." }
}
```

`adjust` moves a tool-derived score by at most 15 points either way. `score` sets a category outright and is how coherence, or a category no tool covered, gets a value. Both appear in the report under reviewer notes. Use them for what tools cannot see (readability, telegraphs, animation quality, mix) and always give the reason.

## Coverage and the overall score

A category is **assessed** when its primary tool ran, a code scan (`source_scan` or `static_scan`) covered it, a finding landed in it, or a reviewer scored it. The score table labels the evidence for each category: runtime measurement, static inspection only, code scan only, or reviewer judgement. "Code scan only" is the weakest: a clean scan means none of the known bad patterns were found, and the category can score no lower than 70 on scan evidence alone. Unassessed categories are left out, and the overall score is the weighted mean of the assessed ones:

overall = sum(weight x score) / sum(weight), over assessed categories

`coverage_pct` is the share of total genre weight that was assessed. Always quote the two together: "71 with 64% coverage". A high score with low coverage means little was looked at, not that the game is good. A run with no runtime tools is labelled as static-only in the limitations.

## Weights

Weights per genre sum to 100 (`genre_profiles.json`). They encode what dominates the experience: movement is 24 in platformers and 20 in racing; combat is 16 to 17 in shooters and battlegrounds and 0 in racing and incremental games; pacing is 22 in incremental games. Override per game in the feel profile's `weights` (set a category to 0 when it does not apply); the result is renormalised.

## Before and after

With `--baseline`, metrics present in both runs are compared. Changes inside 5 percent are "same" (run-to-run noise). Metrics where lower is plainly better (latency, frame time, hitches, traffic, repeats, missing-feedback rates) are marked better or worse. Everything else, including speeds, jump height, acceleration time, FOV and attack timing, is marked only "changed": whether it improved depends on the intended feel, and that call is yours and the designer's. Findings resolved and introduced are listed, and any metric that got worse is listed under regressions.

## Severity guidance when writing findings by hand

- **Critical:** exploitable or game-breaking (client-trusted damage, inputs frequently dropped, flinging characters).
- **Major:** a typical player would notice within a minute (late or missing hit feedback, feedback waiting on the server, excessive shake, inconsistent jumps, touch targets too small).
- **Minor:** noticed over a session or by experienced players (repetitive audio, missing variation, no FOV response to speed).
- **Info:** worth knowing, not a problem by itself.

Every finding should carry evidence, the affected system, a specific fix, the expected effect and an effort estimate (S under an hour, M a few hours, L a day or more or needs design decisions).
