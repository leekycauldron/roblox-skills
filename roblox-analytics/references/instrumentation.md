# Instrumentation

API signatures and limits were verified against the `AnalyticsService` class reference and the
"Event types" page on create.roblox.com/docs on **2026-11-30**. Re-check before large changes.

## Platform rules

- `AnalyticsService` log methods work **only on the server of a published experience**. Studio
  playtests and client calls record nothing.
- Log **after** the action succeeds (after `ProcessReceipt` grants, after the data write), never
  on intent.
- Do not re-log what Roblox already charts: joins, sessions, session length, retention, Robux
  revenue, pass/product sales, acquisition source, crashes, script errors.

| Method | Signature (player first) | Notes |
| --- | --- | --- |
| `LogOnboardingFunnelStepEvent` | `(player, step: int, stepName: string?, customFields?)` | one onboarding funnel per experience; repeats ignored but still count toward the rate limit |
| `LogFunnelStepEvent` | `(player, funnelName, funnelSessionId: string?, step: int, stepName?, customFields?)` | pass a session id for recurring funnels; skipped steps auto-complete earlier ones |
| `LogEconomyEvent` | `(player, flowType: Enum.AnalyticsEconomyFlowType, currencyType, amount, endingBalance, transactionType: string, itemSku: string?, customFields?)` | amount always positive; endingBalance is after the transaction |
| `LogCustomEvent` | `(player, eventName, value: number = 1, customFields?)` | counter or value |
| `LogProgressionEvent` | `(player, pathName, status: Enum.AnalyticsProgressionType, level: int, levelName, customFields?)` | not charted by Roblox yet per the reference |
| `LogJourneyEvent` | `(player, journeyName, nodeName, journeySessionId?, customFields?)` | non-linear paths (Sankey); not wrapped by this skill's module |
| `GetPlayerSegmentsAsync` | `(player) -> dictionary` | coarse runtime segments (payer status, new/returning, acquisition source); yields |

Custom fields: dictionary keyed by `Enum.AnalyticsCustomFieldKeys.CustomField01/02/03.Name`,
string values.

| Limit | Value |
| --- | --- |
| Requests per minute, all event types | 120 + 20 × CCU (excess silently dropped) |
| Currencies ("resource types") | 10 |
| Funnels | 10 |
| Steps per funnel | 100 |
| Custom event names | 100 |
| Custom fields per event | 3 |
| Custom-field value combinations | 8,000, then grouped as "Other" |
| transactionTypes / itemSkus shown | 20 / 100, then "Other" |
| Dashboard retention | 90 days from last event |

The class reference page says "5 unique currency types" in one parameter description while the
limits table and Roblox's own instrumentation skill say 10. This skill uses 10 and warns as you
approach it; if events are rejected at 6 currencies, the reference page was right.

## Naming convention and schema

- PascalCase everywhere. Custom events are `ObjectAction` in past tense: `RoundCompleted`,
  `ShopOpened`, `CarEquipped`. Funnel and currency names are nouns: `ShopCheckout`, `Coins`.
- One event name per concept; variants go in custom fields (`RoundCompleted` + `Mode`, not
  `RaceCompleted` / `BattleCompleted`). Event names are capped at 100; field values are cheap.
- Field values come from a fixed list in the catalog. Unexpected values fall into an `other`
  bucket instead of creating new series. Never use ids, names or free text as values.
- Every event has a description naming the decision it informs. If you cannot write one, do not
  log the event.
- The catalog (`schemas/event_schema.json`) is the single source of truth. Edit the JSON, validate,
  and regenerate the Luau table: `validate_event_catalog.py --catalog c.json --emit-luau AnalyticsCatalog.luau`.

## What to instrument (map to the catalog)

| Need | How |
| --- | --- |
| Onboarding milestones: joined, first meaningful action, first reward, first upgrade, core loop complete, first purchase opportunity | onboarding funnel steps tagged with `milestone`; `analytics:Milestone(player, key)` also logs seconds-from-join |
| Recurring flows: shop checkout, match/round, upgrade | recurring funnels with `BeginFunnel` / `FunnelStep` |
| Currency sources and sinks | `analytics:Economy(...)` at every grant and spend, with a transaction type |
| Purchase completion | `analytics:Purchase(player, receiptInfo, grant)` inside `ProcessReceipt` after the grant is saved |
| Product exposure | a `ProductViewed` counter when a purchase prompt is shown (needed to split "not seen" from "not wanted") |
| Session progression, gameplay completion, mode participation | `RoundCompleted` (+ Mode/Map fields), `RoundDuration`, `QueueWait` value events |
| Equipment / character usage | batched counters (`batch: true`) such as `CarEquipped` |
| Progression milestones | `analytics:Progression(player, path, "Start"|"Complete"|"Fail", level)` |
| Failures | `analytics:Error(player, code)` for gameplay-relevant failures only; codes from a fixed list |
| Experiment exposure | `ExperimentExposed` with Experiment and Variant fields, once, when the player meets the change |

## The Luau module (`scripts/analytics_instrumentation.luau`)

Server ModuleScript. `Analytics.new(catalog, options?)` then:

`Onboarding`, `BeginFunnel`, `FunnelStep`, `Milestone`, `Economy`, `Purchase`, `Custom`,
`Progression`, `Error`, `BindClientGateway`, `Flush`, `GetStats`, `GetDryRunLog`, `Destroy`.

What it prevents:

| Risk | Mechanism |
| --- | --- |
| Duplicate events | per-player once-keys for onboarding steps and milestones; per-session keys for funnel steps; `PurchaseId` memory for receipts |
| Invalid types | finite-number checks; positive amount; non-negative balance; integer level; enum-mapped flow and status |
| Excessive frequency | token bucket at Roblox's limit (ordinary events may use 80%; economy, purchases and onboarding may use the reserve); per-event `maxPerMinute` per player; `batch` counters summed and flushed every 30 s |
| High cardinality | names, currencies, transaction types, SKUs and field values must be in the catalog |
| Client manipulation | server-only module; `BindClientGateway` accepts only named non-economic UI actions, no values, 6 per minute per player |
| Personal data | player name, display name or UserId as a field value is refused; the optional sink record carries UserId only |
| Production overhead | no yields, `pcall` around every service call, O(1) work per event, state cleared on `PlayerRemoving` |

Options: `enabled`, `dryRun` (default true in Studio), `budgetShare`, `flushInterval`, `onDrop`,
`sink`, `debug`. `GetStats()` returns sent and dropped counts by reason: check it during
playtests; a non-zero `rate_budget` or `per_player_throttle` count means the design logs too much.

`sink(record)` forwards each accepted event to a backend **you control and are authorised to
use** (it must not yield; queue and batch HttpService requests yourself, keep credentials in
Secrets). That backend's export, passed through `import_analytics.py --table events`, is what the
player-level analysis scripts read. Without a sink, analyse dashboard aggregates instead.

## Validation checklist

1. `validate_event_catalog.py --catalog c.json` passes with no errors; read every warning.
2. In Studio: `EventValidator.validate(catalog)` and `EventValidator.selfTest(Analytics)` (38 checks).
3. Playtest with `debug = true`; confirm `GetDryRunLog()` shows each expected event once and
   `GetStats().dropped` is empty.
4. Publish to a test place; use **View Events** on the Economy / Funnel / Custom pages.
5. A day later, compare event counts with platform metrics (onboarding step 1 ≈ new users).
6. Re-run `--audit-events` on the first export to catch undeclared or missing events.

## With Roblox's own skill

`rbx-instrument-analytics` (Studio MCP / Assistant) inventories a place and proposes events.
Use its audit to find candidate events and existing calls, then express the plan in this
skill's catalog so it is validated, rate-budgeted and de-duplicated. Do not run both
scaffolds side by side: one module should own all `AnalyticsService` calls.
