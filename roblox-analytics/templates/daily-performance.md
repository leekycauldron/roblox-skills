# Daily performance check: {experience} — {date, UTC}

<!-- generate_report.py --kind daily compares the last complete day with the same weekday last
     week. A daily check is for catching breakage, not for strategy: one day is a small sample.
     Sections 1-14 match weekly-performance.md; on a normal day most are one line. -->

## 1. Executive summary
- Anything broken or unusual? (from `detect_anomalies.py`: severity, confidence, classification)
- Action needed today: none | investigate … | roll back …

## 2. Reporting period
Day reported; compared with the same weekday last week; last fully observed date. Yesterday's
platform figures may still be provisional.

## 3. Data sources
## 4. Data quality assessment
Is the day complete? Any event that stopped firing?

## 5. Key performance indicators
| KPI | Yesterday | Same weekday last week | Change | Within normal range? |
| --- | --- | --- | --- | --- |
| DAU | | | | |
| New users | | | | |
| Median session | | | | |
| Revenue (state basis) | | | | |
| Payer conversion | | | | |
| Ad spend / CPP | | | | |
| Errors per session | | | | |

## 6. Comparison with the previous period
## 7. Identified bottlenecks
Only if something changed.

## 8. Diagnostic hypotheses
For each anomaly: instrumentation fault, platform incident, known event (update / ad change), or
unexplained. One day rarely supports more than "investigate".

## 9. Financial implications
## 10. Prioritised recommendations
## 11. Proposed experiments
Usually none from a daily check.

## 12. Confidence levels
## 13. Missing information
## 14. Limitations
A single day is noisy; D1 for yesterday's cohort is not observable until tomorrow.
