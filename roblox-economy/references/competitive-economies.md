# Competitive economies

Read this when players fight or race each other and the result is supposed to depend on skill: shooters, fighters, arena and ranked modes, or a PvP zone inside another genre. Tool: `scripts/monetization_analyzer.py` (logic in `scripts/econlib/monetize.py`).

Labels: `[documented]`, `[published]`, `[heuristic]`, `[assumption]`, `[observed]` as defined in SKILL.md. Unlabeled sentences describe what the code does.

## Contents

1. What changes when `meta.genre` is competitive
2. Skill-first rule and the advantage taxonomy
3. Horizontal progression menu
4. Marking the profile and catalog
5. How free-unlock time is computed
6. Fairness finding codes
7. Paid acceleration and stating the free equivalent
8. Session-based progression inside matches
9. What the tool cannot assess

## 1. What changes when `meta.genre` is competitive

Set `meta.genre` to `competitive` or `shooter`. That does three things:

- Fairness severities escalate (table in section 6) and three checks run only for these genres: `ROSTER_PAYWALL`, `FREE_ROSTER_TOO_SLOW`, `PAID_ONLY_GAMEPLAY`.
- Genre targets from `templates/targets.json` apply `[assumption]`: `paid_speedup_max` 3.0 (default 4.0), `free_unlock_max_hours` 25 (default 40), `first_purchase_max_minutes` 20, `purchases_first_15_min` 0, `max_wait_base_minutes` 45. The loose early-game targets reflect that a match, not a shop, is the first reward.
- The rubric weights `competitive_fairness` at 16 (default 6) `[assumption]`.

For a PvP zone inside an incremental or RPG, keep the real genre and expect the same findings one severity step lower; say in the report that they matter wherever players compete (PvP areas, leaderboards).

## 2. Skill-first rule and the advantage taxonomy

Rule `[heuristic: common practice in competitive game design]`: two players of equal skill and equal play time must have equal odds of winning regardless of spending, and a new free player must have enough viable options to compete on skill within the first few sessions. Money may buy looks, breadth of self-expression and time; it may not buy outcomes.

| Advantage | What it looks like | How the tool sees it |
|---|---|---|
| Direct | More damage, health, speed, cooldown reduction, better stats on a paid weapon | Product effect `power_add` / `power_mult`, or `competitive_impact: "direct"` -> `PAY_TO_WIN_DIRECT` |
| Indirect | Faster unlocks of gameplay options, extra loadout slots, XP boosts that reach stronger gear sooner, information (radar, enemy outlines) | `competitive_impact: "indirect"` -> `PAY_TO_WIN_INDIRECT`; speed-up measured as `progression_impact` |
| Counterpick | Payers own more characters or weapons, so they can always pick the answer to the opponent's choice even if no single option is stronger | Share of `paid_only` roster -> `ROSTER_PAYWALL`; each paid-only option -> `PAID_ONLY_GAMEPLAY` |
| Unequal access to mechanics | A movement ability, weapon class or game mode that free players cannot use at all | `paid_only: true` on a non-cosmetic unlock -> `PAID_ONLY_GAMEPLAY`, or `PAID_EXCLUSIVE_STRONGEST` if its `competitive_power` beats every free option |

A paid-only option that is "balanced on paper" still changes outcomes through counterpicks and unfamiliarity; that is why `PAID_ONLY_GAMEPLAY` fires even when the power numbers are equal.

## 3. Horizontal progression menu

Progression that adds options or status without adding strength. Each row says how to enter it so the analyzers treat it correctly.

| System | Model as | Keep it horizontal by |
|---|---|---|
| Character / agent unlocks | `unlocks` with `kind: "character"`, a currency `cost`, equal `competitive_power` | A free starting roster of at least 3; every option earnable; no paid-only entries |
| Sidegrade equipment | `unlocks` with `kind: "weapon"`, same `competitive_power`, optionally one `exclusive_group` per slot | Trade-offs (range vs rate of fire), never strictly better |
| Cosmetics | `unlocks` with `kind: "cosmetic"`, `optional: true`; products with `category: "cosmetic"`, `competitive_impact: "cosmetic"` | No hitbox, visibility or audio change. Check camouflage skins by hand; the tool cannot |
| Mastery | `levels` on an `xp` currency, or per-character upgrades with no `effects` | Rewards are cosmetics, titles, currency; no stat effects |
| Seasonal rewards | An `events[]` entry plus unlocks that `require` the event id; a `season_pass` product | Pass tracks grant cosmetics and currency. See `references/live-operations.md` |
| Titles / badges | `unlocks` with `kind: "cosmetic"`, `optional: true` | Nothing to check |
| Prestige | `prestige[]` with `resets` and no `power_*` or `income_mult` effects | Reset shows dedication; grants a cosmetic or token currency only |
| Loadouts | `unlocks` with `kind: "slot"`; products with `category: "loadout"` | Extra saved presets are convenience. Extra options switchable mid-match are indirect power: mark `competitive_impact: "indirect"` |

Observed pricing, for orientation only `[observed]`: third-party guides list Rivals skin cases at around 249 R$ alongside a season pass, and Blox Fruits game passes at roughly 200-3,000 R$. These are asking prices taken from guides, not the live store, and say nothing about sales volume or revenue. A random skin case is a paid random item: see `references/collection-economies.md` section 9.

## 4. Marking the profile and catalog

Profile (`schemas/economy_profile.json`, `unlocks[]`):

- `kind`: use `character` or `weapon` for anything a player takes into a match. Only these two kinds, with `optional` not set, count as the roster.
- `competitive_power`: a relative strength number you assign. Convention `[assumption]`: 1.0 for the baseline option, equal values for intended sidegrades, higher only when the option is meant to be stronger. It is a designer's claim; cite where it came from (balance sheet, win-rate data, judgment) in `meta.assumptions`.
- `paid_only: true`: obtainable only through a Robux product. The simulator never buys or auto-grants it; it is owned only when a product lists it under `unlocks`.
- Leave `cost` and `currency` on every option that is earnable, so the reference run can time it.

Catalog (`schemas/monetization_catalog.json`, `products[]`):

- `competitive_impact`: one of `none`, `cosmetic`, `convenience`, `indirect`, `direct`. Required for documentation; a product without it is listed under `undocumented`.
- `unlocks`: profile unlock ids the product grants. `free_alternative.unlock`: the profile unlock that gives the same thing through play (use it when the product is a shortcut to something earnable).
- `effects` with `power_add` or `power_mult` trigger `PAY_TO_WIN_DIRECT` whatever `competitive_impact` says. An honest `direct` label and a power effect produce one finding, not two.

Classification rule: when unsure between two labels, pick the stronger one and explain. `PAY_TO_WIN_INDIRECT` is emitted with status `potential`; it is a prompt to argue the case in the report, not a verdict.

Gap to cover by hand: `PAID_ONLY_GAMEPLAY` is evaluated per product, over the unlocks named in its `unlocks` or `free_alternative.unlock`. A `paid_only` unlock that no catalog product references is checked by `PAID_EXCLUSIVE_STRONGEST` and counted by `ROSTER_PAYWALL`, but never raises `PAID_ONLY_GAMEPLAY`. Make sure every paid-only unlock has its product in the catalog.

## 5. How free-unlock time is computed

`monetization_analyzer.py --profile P.json --catalog C.json --minutes M` runs one reference player `[assumption]`: efficiency 1.0, no AFK time, continuous play for `M` minutes (default 600), payback-optimal purchases, no Robux spending, events off. The play minute at which it first owns each unlock is the milestone `unlock:<id>`.

- Per product, each unlock it names gets `free_alternative[].free_minutes` from that run.
- Not owned by minute `M`: the time is projected from the end-of-horizon balance and income in the unlock's currency and marked `estimated: true` (an optional unlock is estimated as price / income); `FREE_PATH_NOT_REACHED` is raised only when there is no income to project from. Later than `free_unlock_max_hours`, measured or projected: `FREE_PATH_TOO_LONG`.
- Consequence: `FREE_PATH_TOO_LONG` can fire at the default `--minutes 600` (10 hours), but a projection assumes income stays at its end-of-horizon level. For a measured time run with `--minutes` at least `free_unlock_max_hours * 60` (1,500 for competitive genres; 2,400 for the default 40 hours) plus margin, for example `--minutes 2000`.
- The output block `roster` reports `total`, `paid_only`, `free_unlock_minutes` per option, `free_reached_in_horizon` and `hours_to_full_free_roster` (null if any free option is not reached in the horizon).

The reference player is an upper bound on pace: it never idles and always buys optimally. Real players are slower. For a distribution, run `--compare-spending --players 400 --days 30` or `player_simulator.py` and read `unlock:<id>` under `milestones` (p10..p90 plus `reached_share`; see `references/player-segmentation.md`). The payback policy values a main-path unlock with no income effect like an income doubling `[assumption]`, so the order in which the reference player buys characters reflects cost, not player taste.

## 6. Fairness finding codes

| Code | Severity (competitive / other) | Fires when | Usual fix |
|---|---|---|---|
| `PAY_TO_WIN_DIRECT` | Critical / High | Product has a `power_*` effect or `competitive_impact: "direct"` | Sell a cosmetic or an equal-power sidegrade; or make the same power earnable in a short, stated time |
| `PAY_TO_WIN_INDIRECT` | High / Low | `competitive_impact: "indirect"` | Shrink the advantage, cap it out of ranked play, or state the free equivalent (section 7) |
| `PAID_EXCLUSIVE_STRONGEST` | Critical / High | A `paid_only` unlock has higher `competitive_power` than every free unlock | Add a free route or bring its power in line |
| `PAID_ONLY_GAMEPLAY` | Medium / not raised | A `paid_only` unlock with `competitive_power` > 0 that is not stronger than the free best | Add a free route; or make it cosmetic |
| `ROSTER_PAYWALL` | High / not raised | More than 30% of the roster is `paid_only` `[assumption]` | Make options earnable; sell early access or skins instead |
| `FREE_ROSTER_TOO_SLOW` | Medium / not raised | Fewer than `min(3, free options)` roster unlocks are reached in the horizon | Grant a starter roster (unlocks with no cost are owned from minute 0) or cut early prices |
| `FREE_PATH_TOO_LONG` | Medium | An unlock that is also sold takes longer than `free_unlock_max_hours` (measured, or projected past the horizon) | Lower its cost, raise match rewards, or add a rotation/trial |
| `FREE_PATH_NOT_REACHED` | Medium | An unlock that is also sold is not earned within `--minutes` and there is no income in its currency to project from | Check the currency's sources; treat as too long |
| `PAY_TO_PROGRESS_STRONG` | High above 2x the limit, else Medium | A one-time product makes the latest shared milestone more than `paid_speedup_max` times faster | Reduce the multiplier; see section 7 |

Related: `PAID_MULTIPLIER_STACKING` (several paid income multipliers combining above `paid_speedup_max`) is described in `references/monetization-design.md`.

## 7. Paid acceleration and stating the free equivalent

Selling time (XP boosts, currency boosts, instant character unlocks) is acceptable in a competitive game only when the thing reached is horizontal and the free time is short and stated `[heuristic]`.

- For each one-time product with effects or unlocks, the tool reruns the reference player owning it from minute 0 and reports `progression_impact`: `{milestone, free_minutes, paid_minutes, speedup}` on the latest milestone both runs reach (excluding unlocks the product itself grants), plus `income_ratio_at_horizon` and `power_ratio_at_horizon`.
- State it in this form: "With <product> (<price> R$) the reference player reaches <milestone> after <paid> of play instead of <free>: a <speedup>x speed-up. A free player has the same roster <free minus paid> of play later." Never write a speed-up without the free time next to it.
- Limits `[assumption]`: `paid_speedup_max` 3.0 for competitive genres. If the design goal is "no paid acceleration of gameplay unlocks at all", set `paid_speedup_max` to 1.0 in `profile.targets` yourself.
- Repeatable boosts are not timed by `progression_impact` (one-time products only). Model their effect with a spending archetype and `--compare-spending`, and state the rule's `assumption` string with the result.
- A boost with effect target `*` multiplies every currency, including in-match currency (section 8). Give paid multipliers an explicit `target` (the meta currency or its source).

## 8. Session-based progression inside matches

In-match economies (round cash, per-match upgrades, roguelike-style buys) keep paid and veteran advantages out of the match if everything resets `[heuristic]`.

- Currency with `scope: "session"` returns to `start` when a simulated session ends. Upgrades with `scope: "session"` are removed at the same moment (`unlocks[]` have no `scope` field and are permanent).
- One simulated session stands for one match: set the archetype's `session_minutes` to the match length distribution and `sessions_per_day` to matches per day (see `references/player-segmentation.md`).
- Checks to make by reading the profile: no product `grants` a session currency; no account-scope upgrade or product has an `income_mult` whose target covers the session currency's sources; no session upgrade has `power_*` effects that persist (they cannot, by scope, but confirm the real code resets them on round end, not on leave).
- Meta rewards paid at match end go to an account-scope currency through a `per_session` source (`amount` curve, n = sessions played so far). Size it so `hours_to_full_free_roster` lands inside the target.

## 9. What the tool cannot assess

State these in every competitive report (the JSON repeats the first and third under `limitations`):

- Matchmaking: whether new players face veterans, payers face free players, or smurfs exist. An economy profile holds no matchmaking data.
- Real strength: `competitive_power` is a declared number. Win rates, pick rates and time-to-kill come from live telemetry only.
- Skill and playtime differences between payers and free players: `progression_impact` uses one reference player.
- Cosmetic side effects: hitbox, silhouette, camouflage and sound differences in skins.
- Compliance of the implementation: server-side ownership checks (`UserOwnsGamePassAsync` on the server `[documented]`: Creator Hub game pass docs, as of 2026-11-30, re-verify; exact page and detail in `references/roblox-commerce.md`) are verified by reading code or with `exploit_analyzer.py --code` (`PASS_CHECK_CLIENT_ONLY`), not from the profile.
