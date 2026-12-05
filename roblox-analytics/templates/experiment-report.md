# Experiment report: {id}

<!-- Part A is written BEFORE launch (the spec, schemas/experiment_schema.json;
     analyze_experiments.py design). Part B is filled from analyze_experiments.py evaluate.
     Report the tool's verdict; do not upgrade "inconclusive" to a win. -->

## A. Plan (pre-registered on {date})

- **Hypothesis:** If we change {X} for {population}, {primary metric} will move by about {D} because {reason}.
- **Control / treatment(s):** …
- **Randomization unit:** player (stable hash of UserId + experiment id, server-side)
- **Eligible population and exposure event:** …
- **Mechanism:** Roblox Experiments | thumbnail personalization | Price Optimization | custom assignment
- **Primary metric:** {name}, baseline {value}, minimum detectable effect {±x% relative}
- **Secondary metrics (exploratory):** …
- **Guardrail metrics and maximum tolerated harm:** …
- **Alpha / power:** 0.05 / 0.8
- **Required sample:** {n} users per arm · **Expected duration:** {days} (whole weeks, minimum 14)
- **Stopping criteria:** planned sample and minimum duration reached; or a guardrail breach
- **Known confounders:** scheduled updates, ad changes, events, holidays
- **Ethics check:** no deceptive UI, artificial urgency, coercive prompts or undisclosed random purchases

## B. Result (analysed on {date})

- **Validity:** sample-ratio check {ok | MISMATCH}; days run {n}; users per arm {n} of {planned}
- **Verdict:** treatment_wins | treatment_loses | no_meaningful_effect | inconclusive | inconclusive_keep_running | do_not_ship | invalid

| Metric | Role | Control | Treatment | Relative change | 95% CI | p (adjusted for secondary) | Status |
| --- | --- | --- | --- | --- | --- | --- | --- |

- **Guardrails:** ok | at_risk | breached — details
- **Novelty check:** lift early vs late
- **Confounders that occurred during the test:** …

## C. Decision

- Ship | do not ship | extend | redesign — and why, in one paragraph
- Expected effect at full rollout, as a range (the confidence interval), and its money value if computable
- Follow-up measurement: which cohorts, which date, which acceptance criterion

## D. What we learned
One or two sentences that would change how the next experiment is designed.
