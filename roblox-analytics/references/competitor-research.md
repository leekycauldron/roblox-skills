# Competitor intelligence and market research

A repeatable workflow. The output is a ranked list of opportunities in which every statistic
carries a source, a date and a reliability label.

## Reliability labels

| Label | Meaning | Examples |
| --- | --- | --- |
| `official` | Roblox's own data, read directly | public game endpoints (CCU, visits, favourites, votes, pass prices), your Creator Dashboard, Roblox Charts |
| `third_party_sampled` | a tracker's periodic samples of public data | historical CCU from a tracker; your manual review of Charts |
| `modelled_estimate` | a figure produced by a model | any third-party "revenue" number |
| `anecdotal` | opinion, a single post, an internal guess | DevForum comment, your own time estimate |

**Public CCU, visits and product catalogs are not revenue.** No public source has another
experience's revenue. Trackers that show revenue derive it from CCU with assumed spend rates.

## Sources (status checked 2026-11-30)

| Source | Status | Provides | Notes |
| --- | --- | --- | --- |
| `scripts/competitor_snapshot.py` | works (tested against live endpoints) | point-in-time CCU, visits, favourites, votes, genre, created/updated dates, pass prices | public Roblox endpoints, not a documented stable API; unpublished rate limits; build history by running it on a schedule |
| Roblox Charts / Home | official | what is currently surfaced, by sort and genre | manual review; record the date |
| Rolimon's (rolimons.com/games) | live | game table for tracked games (playing, visits, votes), genre filter | games are added on request; no documented API found; terms not reviewed |
| SpawnRadar (spawnradar.com) | live | sampled CCU history, change events (thumbnail, name, price), trending charts, comparison | revenue shown is a low/high band modelled from CCU only; paid tiers; API and MCP server on the Pro tier |
| RoMonitor Stats (romonitorstats.com) | partially verified (site reachable, docs behind login) | general experience stats, milestones, update logs | data sources undocumented; no API or revenue confirmed |
| PlaySurge (playsurge.gg) | partially verified (page rate-limited during check) | rankings, live counts, "tracked peaks" | money figures are estimates unless owner-verified, by its own description |
| RoUtility | **not verified**: no working site found | — | do not cite |
| "Atlas" | **not verified**: no Roblox analytics product by this name identified | — | ask the user for a URL |
| GameAnalytics Roblox SDK | real | analytics for your own game | not competitor data |

Before using any third-party site: confirm it loads today, read its methodology and terms, do
not scrape against its terms, do not bypass logins or rate limits, and do not upload private
studio data to it.

## Workflow

1. **Frame the question.** Genre or formula, target audience, the studio's constraints
   (development time, team skills, and any funding criteria).
2. **Build the watchlist** (15–40 experiences): current leaders, recent launches (created in the
   last 90 days), fast risers, **and decliners and dead experiences** in the same formula.
   Without the failures the sample only shows survivors. Find failures through older chart
   snapshots, tracker history, low CCU with high lifetime visits, and long gaps since `updated`.
3. **Snapshot** with `competitor_snapshot.py --ids-file watchlist.txt --passes --out research/snapshots.csv`,
   repeated (daily or weekly) so you have your own history. One snapshot is not a trend.
4. **Classify** each: growing, stable, declining, failed, from at least 3–4 weeks of snapshots or
   a tracker's sampled history. Note update frequency (`days_since_update`), pass price ladders,
   visible monetization products, session-length estimates where a tracker provides them
   (label as sampled).
5. **Assess saturation and differentiation.** How many near-identical experiences, how
   concentrated the CCU is, what the leaders do that the failures did not (hypotheses).
6. **Score** in an opportunities file (`templates/opportunities.example.json`), 1–5 per
   criterion where 5 is most favourable: market demand, monetization potential, development
   time, retention potential, competitive opportunity, maintenance cost, advertising potential.
   Attach evidence to every score.
7. **Rank**: `score_opportunities.py --in opportunities.json --out research/`. Read the evidence
   gaps and the robustness line: if the leader changes when one weight moves by half, the
   ranking is a preference, not a finding.
8. **Report** using `templates/competitor-profile.md` for each key competitor.

## Rules

- Every statistic: value, source, date, reliability.
- Evidence older than 90 days is down-weighted and flagged.
- Do not call a niche unoccupied unless the search is shown (terms used, sorts checked, number
  of experiences reviewed). The scorer flags the claim when fewer than five comparables are listed.
- A viral leader proves demand existed at one moment; check the clones that launched after it.
- Development time and maintenance cost come from the studio's own estimates: label them
  anecdotal and revisit after a prototype.
- Include financing constraints in any recommendation when the user has supplied funding
  criteria for longer-term projects.
