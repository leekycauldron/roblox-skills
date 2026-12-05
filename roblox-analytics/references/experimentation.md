# Experimentation

Tool: `scripts/analyze_experiments.py` (`design`, `evaluate`). Spec format:
`schemas/experiment_schema.json`. Report template: `templates/experiment-report.md`.

## Choose the mechanism

| Change | Preferred mechanism (official, read 2026-11-30; re-verify) |
| --- | --- |
| A value the game reads from config (tutorial length, reward size, round time, difficulty, UI variant) | **Roblox Experiments** in Creator Dashboard: read with `ConfigService:GetConfigForPlayerAsync`; up to 2 variants plus control; 14–60 days; default metrics D1, D7, playtime, ARPU, ARPPU, payer conversion, session time; up to 3 custom metrics; one active experiment per config key; under ~1,000 DAU may be underpowered |
| Thumbnails | **Thumbnail personalization** (Roblox allocates traffic; you observe QPTR). It is a bandit, not a fixed-split test: read it as "which won", not as an unbiased effect size |
| Prices of passes / developer products | **Price Optimization** (Managed Pricing), where the experience qualifies |
| Icons, or anything the above cannot split | sequential test (before/after) with the caveats in `cohort-analysis.md` |
| Anything needing your own split or your own event data | `scripts/experiment_assignment.luau` + `ExperimentExposed` event, analysed with this tool |

Use the Roblox `rbx-configs-experimentation` Studio skill for ConfigService wiring.

## The spec (pre-registration)

Every experiment defines, before launch: hypothesis; control and treatment(s); randomization
unit; eligible population and exposure event; **one** primary metric with baseline and minimum
detectable effect (MDE); secondary metrics; guardrail metrics with a maximum tolerated harm;
alpha and power; expected eligible users per day; minimum and maximum duration; stopping
criteria; known confounders.

`design` returns users per arm, duration rounded to whole weeks (at least the minimum), the
achievable MDE if the cap is hit, and warnings for missing fields.

Choosing the MDE: the smallest change that would alter a decision, not the change you hope for.
Halving the MDE roughly quadruples the sample.

## Assignment and exposure

- Assign on the server from a stable hash of UserId and experiment id
  (`ExperimentAssignment.variant`). Same player, same variant, every server and session, no
  storage. The Python mirror (`ralib/assignment.py`) is tested against the Luau output.
- Randomize by player. Server- or session-level assignment makes players within a unit
  correlated and needs cluster-aware analysis this tool does not do (it warns).
- Log exposure once, when the player first meets the changed feature. Analyse exposed players
  only, in the variant they were assigned (not the one they experienced, if those can differ).
- Keep experiment configuration server-authoritative. The client never reports its own variant.

## Evaluation rules built into the tool

| Risk | Handling |
| --- | --- |
| Peeking / optional stopping | No winner before the planned sample and minimum duration. `--interim` allows one planned early look with an O'Brien-Fleming-style threshold (far stricter than 0.05 early on) |
| Sample imbalance | Sample-ratio-mismatch chi-square test; p < 0.001 makes the result `invalid` |
| Multiple treatments | Bonferroni on the primary metric |
| Multiple metrics | Secondary metrics Holm-adjusted and exploratory only |
| Guardrails | `breached` (significant harm beyond the limit) blocks shipping; `at_risk` means harm of that size cannot be ruled out |
| Novelty | Lift in the first vs second half of exposure dates; a fading lift is reported on wins |
| Heavy-tailed metrics | Bootstrap interval for means (revenue, session length) |
| Insufficient evidence | `inconclusive` / `inconclusive_keep_running`; `no_meaningful_effect` only when the interval excludes the MDE |

Inconsistent traffic: run whole weeks, do not change allocation mid-test, and record ad pushes
or updates that land during the test as confounders. If one happens, say so in the report.

## Reading a result

Report, in this order: validity (SRM, duration, sample), the primary metric's relative change
with its interval, the verdict, guardrails, then secondary metrics as context. A "win" on a
secondary metric with a flat primary is not a win. Statistical significance is not practical
importance: compare the interval with the MDE and with the cost of shipping.

## Ethics and policy

No experiment may test deceptive UI, artificial urgency, coercive prompts or undisclosed random
purchases. Price tests must stay inside Roblox's rules; prefer Roblox's own pricing tools.
Players in a treatment must not be left materially worse off without a guardrail that stops the
test. Record the check in `ethics_check`.
