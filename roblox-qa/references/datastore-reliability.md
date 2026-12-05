# DataStore reliability

## Safety rule

Persistence tests use the in-memory mock only (`scripts/luau/mock_datastore.luau`). They are **blocked**, not run against a real store, unless the place is instrumented. Never point a test at a production universe, and never call `RemoveAsync`/`SetAsync` on real keys from `execute_luau`.

## How the mock gets in

`QA.install{ instrument = true }` rewrites `game:GetService("DataStoreService")` in server scripts to an expression that returns the mock during a QA-launched session and the real service at any other time. Originals are kept inside the kit folder and restored by `QA.uninstall()`. Refuses cloud-saved places unless `allowCloudPlace = true`; prefer a local copy (File > Save to File As).

Not covered by the rewrite: services fetched through a variable (`local s = "DataStoreService"; game:GetService(s)`) and third-party modules under `Packages`/`_Index` are rewritten like any other script, so libraries such as ProfileStore also receive the mock.

Mock behaviour: `GetAsync`, `SetAsync`, `UpdateAsync`, `IncrementAsync`, `RemoveAsync`, `ListKeysAsync`, ordered stores with `GetSortedAsync`; rejects NaN, infinities, instances, mixed and sparse tables, as the real service does. Not modelled: request budgets and throttling queues, versioning APIs, metadata size limits, cross-server behaviour, the 4 MB value limit.

Controls (from a test: `ctx.datastore.configure{...}`; for a whole run: `options.datastore = {...}`):

| Field | Effect |
|---|---|
| `failReads = true` or a probability | `GetAsync`/`UpdateAsync` throw |
| `failWrites` | writes throw |
| `failFirstReads = n` | the first n reads throw, then succeed (tests retry logic) |
| `latency = seconds` | every call yields this long (widens race windows) |
| `seedAnyKey = value` | any key read for the first time already holds this value |
| `seed = { Store = { key = value } }` | preset specific keys |

## The `datastore` suite

| Test | Scenario | Confirmed defect when |
|---|---|---|
| `load_failure_no_overwrite` | Every key holds sentinel data; reads fail; a player joins and leaves | A key whose reads all failed was written. This is the classic wipe: failed load, defaults assigned, defaults saved. |
| `save_failure_handling` | Writes fail while a player leaves | An unhandled error. One attempt with no retry is reported as suspected. |
| `save_on_leave` | Normal join and leave | Suspected when nothing is written for the leaving player. |
| `stored_values_are_valid` | Whole session | The game tried to store a value DataStores reject. |
| `historical_saves` | `saveFixtures` from the profile loaded as existing data | An error on load, or wrong resulting state. |

Collect `saveFixtures` from real history: one per schema version that ever shipped, plus an empty table, a save missing newer fields, and a save with a removed field.

## What to verify by reading (not testable in Studio)

- **Session locking.** Two servers holding the same player's data (fast rejoin, teleport) is the main cause of item duplication and rollbacks. There is no engine API; the pattern is a lock id written with `UpdateAsync`, refreshed by autosave, released on leave and in `BindToClose`. ProfileStore (MadStudioRoblox, Apache-2.0, maintained) implements it; ProfileService is no longer supported; DataStore2 is legacy. Studio runs one server, so the kit cannot exercise this: report it as not tested and review the code.
- **`BindToClose`.** Must save every remaining player in parallel and finish within about 30 seconds. Static rule S016 flags its absence.
- **`UpdateAsync` for anything that depends on the stored value.** Transform functions must not yield. `SetAsync` for player data is flagged by S009.
- **Retries** with backoff and a cap, in order per key.
- **Budgets** (per server per minute: reads, writes and removes each 60 + 40 x players). Autosave every player every few seconds will throttle. `UpdateAsync` consumes both read and write budget.
- **Purchases**: record `PurchaseId` in the same `UpdateAsync` that persists the grant. See `monetization-testing.md`.

## Reporting

A confirmed `load_failure_no_overwrite` finding is P0 and blocks release. State plainly which behaviours were verified with the mock and which (locking, throttling, real latency) were reviewed by reading only.
