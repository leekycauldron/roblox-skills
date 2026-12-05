---
name: roblox-economy
description: Design, simulate, balance, audit and forecast Roblox game economies with real numbers. Use for any Roblox work involving currencies, prices, upgrade or rebirth curves, progression pacing, sources and sinks, inflation, pets/eggs/rarity odds, gamepasses, developer products, subscriptions, Robux pricing, pay-to-win or competitive fairness, DevEx revenue, CCU/DAU break-even, ad spend and LTV/CAC, update or event impact, or economy exploits (remote, receipt, DataStore duplication). Triggers include "balance this", "is this too grindy", "simulate players", "audit the economy", "price this gamepass", "how much will this earn", "will this update cause inflation", "find economy exploits". Read-only unless the user authorizes changes.
metadata:
  version: "1.0.0"
---

# Roblox economy

Quantitative economy work for Roblox games: discover what the game actually does, describe it as a machine-readable profile, run that profile through simulators and analyzers, and report findings that point at a specific config value or line of code.

The goal is sustainable profitability through progression players enjoy. Revenue is never optimized by itself: a recommendation that raises short-term spend by frustrating free players, misleading buyers or selling competitive power is a defect, and the tools report it as one.

Everything runs on Python 3.9+ with the standard library only. Paths below are relative to this skill's folder. Every script has `--help`.

## Ground rules

These exist because economy work touches live players and real money.

- **Read-only by default.** Analysis never edits the game. Do not change scripts, config, DataStores, product prices, or publish anything until the user has said so explicitly for that specific change. The optimizer only writes a *proposed profile* to a separate file.
- **Inspect before advising.** Recommendations must come from the game's real configuration, not from genre habits. If the economy has not been discovered yet, discover it first.
- **Server code is the authority.** A price shown in a UI script is a claim. Trace each price, reward and multiplier to the server function that charges or grants it, and record `source_ref` (`path:line`).
- **Separate what you know from what you assume.** The references tag claims, and reports should keep the distinction: `[documented]` official platform docs, `[published]` a named source, `[observed]` a publicly visible listing (an asking price, never evidence of sales), `[heuristic]` a rule of thumb, `[assumption]` this skill's modelling choice. Measured numbers from the user's analytics outrank all of them. Simulated spending is an explicit assumption, never a purchase prediction. Forecasts are scenarios, never guarantees.
- **No invented data or tools.** If analytics are not available, say so and use clearly labelled hypothetical scenarios. Check which MCP tools exist before planning Studio work.
- **Platform numbers go stale.** Fees, DevEx rates and policy live in `templates/platform_rates.json` and `references/roblox-commerce.md` with a date. Re-verify against the Creator Hub before giving money figures or compliance advice.
- **Exploit work is defensive.** Audit the user's own code, test only in a development place they control, and report static matches as *potential* until the data flow has been read and confirmed.

## Modes

Identify the mode from the request, then follow the workflow. One request often needs two (AUDIT then OPTIMIZE).

| Mode | The user wants | Main tools | Read first |
|---|---|---|---|
| DESIGN | An economy for a new game | profile template, `progression_simulator.py`, `player_simulator.py` | `economy-fundamentals.md`, the genre file |
| BALANCE | Existing progression moved to stated targets | `progression_simulator.py`, `economy_optimizer.py` | `economy-balancing.md`, `progression-design.md` |
| AUDIT | Problems found, nothing changed | `economy_simulator.py` (runs everything) | `economic-audit-rubric.md` |
| SIMULATE | Virtual players run through the economy | `player_simulator.py`, `inflation_analyzer.py` | `player-segmentation.md` |
| MONETIZE | Products designed or judged | `pricing_analyzer.py`, `monetization_analyzer.py` | `monetization-design.md`, `roblox-commerce.md` |
| FORECAST | Revenue, profit, ad viability | `revenue_projector.py` | `roblox-commerce.md` |
| UPDATE | Consequences of an upcoming update or event | `update_impact_analyzer.py` | `live-operations.md` |
| OPTIMIZE | Changes recommended or applied with evidence | `economy_optimizer.py`, then re-run the audit | `economy-balancing.md` |

Genre files: `incremental-economies.md` (simulators, tycoons, idle), `collection-economies.md` (pets, eggs, rarity, trading), `competitive-economies.md` (PvP, hero shooters, skill-first games).

## Workflow

1. **Identify the mode** and what a finished answer looks like (a report, a number, a proposed config).
2. **Inspect the project.** Rojo project or loose Luau files on disk, a live Studio session through MCP, or both.
3. **Discover the economy** (next section). Produce `discovery.json`.
4. **List what is missing.** Untraceable values go in `meta.unknowns`; ask the user for what only they have (analytics, intended pacing, product ids, live prices).
5. **Set measurable objectives.** Either accept the genre defaults in `templates/targets.json` (heuristics) or write the user's numbers into `profile.targets`.
6. **Build the profile** (`schemas/economy_profile.json`) and, if there are products, a catalog (`schemas/monetization_catalog.json`). Validate both.
7. **Simulate** the reference player, then the relevant archetypes.
8. **Analyze** progression, flows, collectibles, monetization, exploits as the mode requires.
9. **Read the findings critically.** Open the cited config or code for anything Critical or High before repeating it. Drop or downgrade what the code disproves and say why.
10. **Propose prioritized changes**, each tied to a location.
11. **Quantify them** by editing a *copy* of the profile (or with the optimizer) and re-simulating. Report measured before/after, not expectations.
12. **Get authorization** before touching the project. State exactly which files and values will change.
13. **Apply approved changes** to the game's config, in a development place.
14. **Re-inspect and re-simulate** from the changed code, not from the proposed profile.
15. **Compare before and after** with the same seeds.
16. **Write the final report** (section list below).

For a quick question ("how long until the first rebirth?") steps 3-8 can be one profile and one script; do not skip step 3. Answer at the size of the question: a user who asks three things gets those three answers with numbers and locations, and the full report only as an attachment if it helps.

## Discovering the economy

**From source on disk** (Rojo project, synced folder):

```
python scripts/economy_inspector.py --code <project dir> --out discovery.json --draft-profile draft_profile.json
```

It reports currencies, config tables with prices/rewards/multipliers/chances, cost formulas, MarketplaceService calls and product ids, remotes, DataStores, data templates and which systems exist, each with `file:line`. The draft profile is a skeleton with detected currencies and a to-do list; it is incomplete on purpose.

**From a live Studio session** (Roblox Studio MCP): first list the connected Studio instances and the tools actually exposed; tool names differ between Studio versions. Several agents or people may share one Studio, so do not start or stop playtests you did not start, and prefer Edit mode. Run `scripts/economy_inspector.luau` through the server's Luau execution tool:

- `CONFIG.mode = "summary"`: economy-related scripts (matching lines only), remotes, value objects, DataStore names, candidate product ids.
- `CONFIG.mode = "values"`: prices kept in Value objects or attributes.
- `CONFIG.mode = "sources"`: full source of economy scripts in chunks. Save the JSON and pass it to `economy_inspector.py --code dump.json` and `exploit_analyzer.py --code dump.json`.

The Luau script only reads. Details and tool mapping: `references/studio-mcp.md`.

**Configured is not implemented.** Games often carry config tables that no server code uses yet (upgrades with no purchase handler, an offline cap that is never applied). The inspector lists these under "Defined but unused by other scripts". Build the main profile from what the server code actually does. If the unused config matters to the user, model it as a second "as configured" profile and say plainly which numbers come from which; the two can differ by hours of content.

**Then read the code the evidence points to.** The inspectors find where the economy lives; the profile comes from reading those places. Look specifically for: every currency and where it is saved; each source (what action, how much, how often); each sink; upgrade cost and effect formulas; rebirth/prestige rules and what resets; XP requirements; rarity tables and drop odds; inventory limits; trading; offline income (rate, cap, where the elapsed time comes from); gamepasses, developer products, subscriptions and what each grants on the server; event and boost multipliers and how they stack; premium currency flows.

## Building the profile

Start from `templates/economy_profile.template.json`; the schema file documents every field. Conventions that matter:

- `meta.genre` selects the default pacing targets and rubric weights, so set it deliberately.
- Time is minutes; rates are per minute of play. A click worth 5 coins at about two clicks a second is `rate: 600`. There is no clicks-per-second field: choose the action rate, convert, and record the choice in `meta.assumptions` (a short playtest gives a better number than a guess). When the client chooses the amount, model the honest-client rate and report the trust problem as an exploit.
- Ids share one namespace across the profile and the catalog. A product that sells an unlock or an egg needs its own id (`royal_egg_product`) and points at the content with `unlocks` or `gacha`.
- Daily, per-session and one-off grants pay at minute 0, which can make the first purchase look instant. The progression output also gives the first purchase from income alone; quote that when the question is about the core loop.
- Items that can be bought any number of times (consumables, stackable gear) are `sinks` of kind `optional`; one-time content is an `unlock`.
- A catalog may leave `price_robux` out when the price is unknown; the product is then analysed for what it does and flagged as unpriced.
- A curve maps level `n` (0-based) to a value. Costs: `n` = current level. Effects: total contribution at level `n >= 1`. Types: constant, linear, exponential, polynomial, logarithmic, table, piecewise, and `expr` for a Luau formula copied from code (`"math.floor(25 * 1.15 ^ n)"`).
- Multipliers in the same `group` add (`1 + sum of bonuses`); different groups multiply. Copy the game's actual stacking rule.
- `active` sources scale with player skill and stop while AFK; `passive` sources do not.
- Gate content with `requires` (`"area_2"`, `"pickaxe:10"`, `"level:20"`). Events count as owned while active, so event-only sources and eggs just require the event id.
- Session-based progression (runs, matches): `scope: "session"` on the currency or upgrade.
- Numbers past 1e308 are fine: write them as strings (`"1e400"`); the tools switch to arbitrary-magnitude arithmetic automatically.
- Put anything you could not trace in `meta.unknowns` and every modelling shortcut in `meta.assumptions`. Bump `meta.profile_version` whenever the economy changes.

```
python scripts/validate_profile.py --profile P.json [--catalog C.json]
```

When designing from scratch, justify each mechanic before adding it: why it exists, how the player interacts with it, what it does to pacing, how it touches the other systems, whether it adds complexity a phone player will not follow, and whether it supports fair monetization. A currency that does no job an existing one could do should not exist.

## Tools

| Need | Command |
|---|---|
| Everything, with a report | `python scripts/economy_simulator.py --profile P.json [--catalog C.json] [--code src/] [--forecast F.json] [--ads A.json] [--compare-spending] --out-dir out/` (defaults: 600 reference minutes, 1,000 players, 30 days, seed 1; `--players 0` skips the population run) |
| Pacing, cliffs, upgrade value | `python scripts/progression_simulator.py --profile P.json --minutes 600 --out prog.json` |
| One curve as a table | `python scripts/progression_simulator.py --curve @curve.json --levels 25` |
| Player distributions | `python scripts/player_simulator.py --profile P.json --players 10000 --days 30 --seed 42 --out sim.json` |
| First 15 minutes only | add `--max-play-minutes 15 --days 1` |
| Sources, sinks, inflation | `python scripts/inflation_analyzer.py --profile P.json --sim sim.json` |
| Rarity, odds, collection time | `python scripts/collection_analyzer.py --profile P.json` |
| Price tiers, bundles, USD per sale | `python scripts/pricing_analyzer.py --catalog C.json [--profile P.json]` |
| Product value, fairness, free vs paying | `python scripts/monetization_analyzer.py --profile P.json --catalog C.json [--compare-spending]` |
| Revenue scenarios | `python scripts/revenue_projector.py forecast --inputs F.json [--currency CAD]` |
| Ad unit economics | `python scripts/revenue_projector.py ads --inputs A.json` |
| CCU needed for an ad budget | `python scripts/revenue_projector.py ccu-for-ads --inputs F.json --ad-spend 100` |
| Economy exploits | `python scripts/exploit_analyzer.py --code src/ [--profile P.json]` |
| Update or event impact | `python scripts/update_impact_analyzer.py --before P.json --after P2.json` (events: `--after P.json --strip-events`) |
| Hit pacing targets | `python scripts/economy_optimizer.py --profile P.json --auto --out-profile proposed.json` |
| Charts / report from saved JSON | `python scripts/generate_charts.py ...`, `python scripts/generate_report.py ...` |

Input templates for forecasts, ads, objectives and archetypes are in `templates/`. Fictional inputs are in `examples/`. Generate reports with `scripts/economy_simulator.py`.

Simulations are seeded: the same seed gives identical output for any `--workers` value. Report the seed, player count and horizon with every result. Shorten the horizon before cutting players when testing deep incremental profiles.

## Reading results

- **Reference player** (progression tools): efficiency 1.0, continuous play, always buys the best payback, never spends Robux. It shows the economy's own pacing. Real players are slower and less optimal; that spread is what `player_simulator.py` adds.
- **Distributions.** Quote p10/p25/median/p75/p90, not just a mean. The slow tail is where players quit.
- **Finding status.** `confirmed` follows from the profile or arithmetic; `potential` is a static code match that needs reading; `hypothetical` depends on simulated behaviour or forecast inputs. Carry the status into the report.
- **Severity.** Critical: money, data integrity, policy or dead progression. High: most players hit it or it distorts the economy. Medium: noticeable, fixable by tuning. Low: polish.
- **Inflation.** A growing balance is not inflation while the wait for the next purchase is stable. Look at balance-as-minutes-of-income, the sink/source ratio and the share of players with nothing to buy. Trading economies are different: there, faucet-over-sink surplus is real inflation.
- **Scores.** The rubric is 100 minus finding penalties per category, weighted by genre. It ranks design risk. It has not been validated against retention or revenue; say so when quoting it.

If a result looks wrong, suspect the profile first: re-read the cited code, fix the profile, re-run.

## Final report

Use `economy_simulator.py` or `generate_report.py`; both write Markdown, self-contained HTML, charts, CSV and JSON. A substantive audit contains, in this order:

1. Executive summary
2. Current economy assessment
3. Economic flow diagram
4. Progression analysis
5. Monetization assessment
6. Simulation results
7. Major risks
8. Exploit findings
9. Prioritized recommendations
10. Expected benefits
11. Supporting calculations
12. Relevant source references
13. Confidence levels
14. Assumptions
15. Limitations

The generated report is a draft. Before handing it over: remove or correct findings the code disproved, add what only reading the code revealed, make every recommendation name the config, script or system to change, and replace generic advice with something that can be implemented and tested. Two things the tools cannot do for you: connect findings that are one bug (a missing cap in a handler and an unused cap constant in config), and notice when a finding rests on one of your own assumptions. A flag such as `odds_disclosed` that you set by guesswork produces a finding that is only as good as the guess, so say so next to it.

## Monetization and younger players

Roblox's audience includes many children. Do not recommend, and flag when found: odds that are hidden or misstated, fabricated discounts, false scarcity or countdowns, repeated purchase interruptions, free progression made deliberately painful to sell the cure, paid competitive power, or anything that depends on a buyer not understanding what they are paying for. Paid random items have platform rules (odds disclosure, regional restriction flags); see `references/roblox-commerce.md`.

## References

Load only what the task needs.

| File | Read when |
|---|---|
| `references/economy-fundamentals.md` | Modelling sources, sinks, currencies; deciding whether a mechanic or currency is justified |
| `references/progression-design.md` | Choosing curves, pacing goals, interpreting progression findings |
| `references/economy-balancing.md` | Tuning with the optimizer, explaining how the simulator decides |
| `references/incremental-economies.md` | Simulators, tycoons, idle games, rebirths, offline income, huge numbers |
| `references/collection-economies.md` | Pets, eggs, rarity tables, duplicates, trading supply |
| `references/competitive-economies.md` | Skill-first games, horizontal progression, pay-to-win checks |
| `references/monetization-design.md` | Designing or judging products and prices |
| `references/roblox-commerce.md` | Platform rules, fees, DevEx, subscriptions, ads, analytics, required APIs |
| `references/player-segmentation.md` | Archetypes, fitting them to analytics, spending assumptions |
| `references/live-operations.md` | Events, updates, migrations, what needs sign-off |
| `references/economic-audit-rubric.md` | Scoring, severity, what each category measures |
| `references/studio-mcp.md` | Working through Roblox Studio MCP |
| `README.md` | Installation, file map, validation results, known limitations |
