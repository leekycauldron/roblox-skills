# roblox-economy

An agent skill for designing, simulating, balancing, auditing and forecasting Roblox game economies. It gives a coding agent a workflow (`SKILL.md`), working analysis tools (`scripts/`), a machine-readable economy format (`schemas/`), reference material (`references/`) and tested examples.

It is game-agnostic: incremental simulators, tycoons, collection games, competitive games and hero shooters, survival games, roguelikes, and persistent or session-based progression.

Requirements: Python 3.9 or newer. No third-party packages. Charts are dependency-free SVG.

## Install

The skill is the `roblox-economy/` folder. Its name must stay `roblox-economy`.

**Claude Code**, by hand: copy the folder to `~/.claude/skills/roblox-economy` (Windows: `%USERPROFILE%\.claude\skills\roblox-economy`) for every project, or to `<project>/.claude/skills/roblox-economy` for one project. Start a new session; `/roblox-economy` invokes it explicitly, and it also triggers from the description.

**Codex**, by hand: copy the folder to `~/.agents/skills/roblox-economy` for every project, or `<repo>/.agents/skills/roblox-economy` for one repo. Restart Codex; invoke with `$roblox-economy` or through `/skills`. `agents/openai.yaml` supplies the display name and declares the optional Studio MCP dependency.

The frontmatter uses only fields from the open Agent Skills specification (`name`, `description`, `metadata`), so the same folder works in both tools (it has not been run through the spec's `skills-ref validate` tool). Install paths and field rules were checked against the official docs on 2026-11-30; if a tool does not list the skill, check its current skills documentation for the directory it scans.

**Check the install:**

```
python <install path>/scripts/validate_profile.py --profile <install path>/examples/healthy_incremental/economy_profile.json
python <install path>/tests/run_tests.py
```

## Roblox Studio MCP

Optional. With Studio's built-in MCP server enabled (Assistant > Manage MCP Servers > Enable Studio as MCP server) the agent can inspect a live place read-only using `scripts/economy_inspector.luau`. Without it, the skill works from a Rojo project or any folder of `.luau` files. Setup, tool mapping, shared-session etiquette and what needs authorization are in `references/studio-mcp.md`.

## What is in the folder

```
roblox-economy/
  SKILL.md                    workflow the agent follows
  README.md                   this file
  agents/openai.yaml          Codex display metadata
  references/                 loaded on demand
    economy-fundamentals.md   sources, sinks, currencies, purchasing power
    progression-design.md     curves, pacing, progression findings
    economy-balancing.md      how the simulator decides; tuning with the optimizer
    incremental-economies.md  idle maths, rebirths, offline income, big numbers
    collection-economies.md   rarity, odds, duplicates, trading supply
    competitive-economies.md  horizontal progression, pay-to-win checks
    monetization-design.md    products, pricing, practices the skill refuses
    roblox-commerce.md        platform rules, fees, DevEx, ads, analytics (dated)
    player-segmentation.md    archetypes and spending assumptions
    live-operations.md        events, updates, migrations
    economic-audit-rubric.md  severities, categories, scoring
    studio-mcp.md             working through Roblox Studio MCP
  scripts/
    economy_inspector.luau    read-only discovery inside Studio
    economy_inspector.py      discovery from source or a Studio script dump
    validate_profile.py       schema and consistency checks
    progression_simulator.py  reference-player pacing, cliffs, upgrade value, curve tables
    player_simulator.py       seeded Monte Carlo of player archetypes
    inflation_analyzer.py     sources, sinks, purchasing power, wealth concentration
    collection_analyzer.py    odds validity, acquisition and completion time
    pricing_analyzer.py       tiers, packs, bundles, stacking, USD per sale
    monetization_analyzer.py  product value, free alternatives, fairness, free vs paying
    revenue_projector.py      revenue scenarios, break-evens, cash flow, ad unit economics
    exploit_analyzer.py       static audit of remotes, receipts and DataStore use
    update_impact_analyzer.py before/after comparison for updates and events
    economy_optimizer.py      proposes parameter changes that hit pacing targets
    economy_simulator.py      full audit pipeline with report
    generate_charts.py        SVG charts from saved results
    generate_report.py        Markdown + HTML report from saved results
    econlib/                  the library behind the scripts
  schemas/                    economy_profile, monetization_catalog, player_profile, simulation_results
  templates/                  targets, rubric weights, platform rates, archetypes, input templates
  examples/                   fictional control and defect economies, plus Luau samples
  tests/                      unittest suite and defect builders
```

## Five-minute tour

```
cd roblox-economy
python scripts/economy_simulator.py --profile examples/broken_incremental/economy_profile.json --catalog examples/broken_incremental/monetization_catalog.json --code examples/luau_vulnerable/src --ads examples/broken_incremental/ads_inputs.json --out-dir out/broken
```

Open `out/broken/report.html`.

Requests the skill is built for, with the tool that answers each:

| Request | Tool |
|---|---|
| "Design a monetizable incremental economy for this game." | profile template -> `progression_simulator.py` -> `monetization_analyzer.py` -> `economy_simulator.py --mode DESIGN` |
| "Simulate 10,000 players progressing through the current economy." | `player_simulator.py --players 10000 --days 30 --seed 42` |
| "Find progression bottlenecks during the first 15 minutes." | `progression_simulator.py --minutes 15`, `player_simulator.py --max-play-minutes 15 --days 1` |
| "Evaluate whether our current gamepass prices offer good value." | `pricing_analyzer.py`, `monetization_analyzer.py` |
| "Audit the upcoming update for inflation and progression-breaking changes." | `update_impact_analyzer.py --before current.json --after proposed.json` |
| "Compare free-player and paying-player progression." | `monetization_analyzer.py --compare-spending` |
| "Calculate the CCU required to support $100 per day in advertising." | `revenue_projector.py ccu-for-ads --inputs F.json --ad-spend 100` |
| "Determine whether this game's monetization compromises competitive integrity." | `monetization_analyzer.py` on a profile with `competitive_power` set |
| "Find economic exploits without modifying the game." | `exploit_analyzer.py --code src/ --profile P.json` |

## Examples

| Folder | What it is |
|---|---|
| `examples/healthy_incremental/` | Control economy with catalog, forecast and ads inputs, plus three proposed updates: benign, destructive, weekend event |
| `examples/healthy_competitive/` | Control hero shooter: equal-power characters and weapons, cosmetic monetization |
| `examples/healthy_collection/` | Control pet collection game with valid odds, pity and merging |
| `examples/broken_incremental/` | Many planted problems at once, for a realistic bad report |
| `examples/luau_vulnerable/`, `examples/luau_secure/` | Luau with and without economy exploits |

All example games and forecast and advertising inputs are fictional. Run `python tests/defects.py` to generate one profile per planted problem.

## Validation

Run `python tests/run_tests.py` to verify the package.

What the suite covers:

- **Detection**: each of the twelve planted problems (overpriced upgrade, overpowered multiplier, progression cliff, dominant strategy, currency duplication bug, insufficient sink, excessive offline income, unreachable unlock, paid competitive advantage, invalid rarity distribution, unprofitable ad campaign, destructive update) is reported by the matching analysis.
- **False positives**: the healthy controls raise none of those findings and nothing at Critical or High.
- **Numerical accuracy**: curves against closed forms, a hand-computed purchase timeline, currency conservation, percentile and Gini values, coupon-collector expectations against exact formulas, and the gross Robux -> earned Robux -> cash chain to the cent.
- **Reproducibility**: the same seed gives identical output for one and two worker processes; a different seed does not.
- **Big numbers**: an economy that exceeds 1e308 runs to completion in decimal mode.
- **Schemas, reports, charts, CLIs**: bundled files validate; malformed input fails with a specific message and exit code 2; the report contains every required section; every chart is well-formed SVG; every script runs end to end.

The Luau inspector was executed once in a real Roblox Studio session (Edit mode, `summary` mode) and returned valid JSON. No Luau linter or compiler was available locally, so the example `.luau` files have not been syntax-checked by a tool.

## Known limitations

Model:
- Results are only as good as the profile. Discovery from source is heuristic; values the agent could not trace belong in `meta.unknowns` and reduce confidence.
- Simulated players follow simple rules (best payback, cheapest, or random) with configured session patterns. They do not get bored, churn, learn, cooperate or copy each other. Archetype parameters are assumptions until fitted to analytics.
- Robux spending in simulations is a stated assumption per archetype. Nothing here predicts who will buy.
- Prestige decisions ignore the value of what is reset, so simulated rebirth timing is approximate.
- Each purchase has one price in one currency. Multi-currency prices and crafting recipes have to be approximated.
- Trading markets are not simulated. Item supply and currency faucets are measured; player-to-player prices are not. Currency conversions are checked for arbitrage but not used by simulated players.
- Combat, skill and matchmaking are outside the model. Competitive fairness is assessed from what is sold and what is paid-only, not from match outcomes.
- The reference player's "typical payback" is a whole-run median and depends on the horizon; compare runs at the same `--minutes`.
- Pacing targets in `templates/targets.json` and the rubric weights are heuristics. They are editable and have not been validated against retention or revenue.

Code audit:
- `exploit_analyzer.py` is pattern matching on Luau text, not a compiler. It misses flaws that span modules or go through wrappers, and it can flag safe code written in an unusual style. Findings are "potential" until someone reads the lines. A clean result is not proof of safety.
- `economy_inspector.luau` has been run in a real Studio session in summary mode only; `values` and `sources` modes and the developer-product listing share the same code paths but were not exercised there. It cannot read scripts whose source Studio withholds.

Money:
- Platform fees, DevEx rates, subscription terms and policy were read on 2026-11-30 and will change. Exchange rates in `templates/platform_rates.json` are illustrative.
- Forecasts hold revenue per DAU constant within a scenario, treat DevEx as paid monthly in arrears, and ignore taxes, refunds and holds other than the lag you configure.
- LTV extrapolates retention with a fitted power curve beyond the last measured day.

Scope:
- The skill does not publish, write DataStores, change product prices or edit game code by itself; those need explicit authorization and are done by the agent outside these tools.
- It has been tested on fictional example economies. It has not yet been run against a production game.

## Extending

- New check: emit a finding with a new code from the relevant `econlib` module, add a planted example and a test in `tests/test_detection.py`, and document the code in the matching reference file.
- New pacing target: add the key to `templates/targets.json` and read it through `targets_for()`.
- New platform number: add it to `templates/platform_rates.json` with a source URL and bump `as_of`.
