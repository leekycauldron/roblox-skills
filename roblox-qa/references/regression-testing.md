# Regression testing and project tests

The built-in suites are generic. A project's regression suite is the set of tests written for that game, kept with the game, and grown by one test for every confirmed bug that is fixed.

## Where project tests live

ModuleScripts under a folder named `QATests` in `ServerStorage` (or `ServerScriptService`). The runner loads every ModuleScript there. In a Rojo project keep them in the repository (for example `qa/tests/*.luau` mapped to `ServerStorage.QATests`) so they are versioned with the code. They are inert outside QA runs: nothing requires them.

Each module returns a function that registers suites:

```lua
-- ServerStorage.QATests.Shop
return function(QA)
	QA.suite("shop", function(s)
		s.setup(function(ctx, t)            -- runs before every test in the suite
			ctx.player(1).leaderstats.Coins.Value = 500
		end)
		s.teardown(function(ctx) end)        -- runs after every test, even on failure

		-- BUG-3F2A1C: buying while the shop UI was closing charged twice
		s.test("bug_3f2a1c_double_charge", "Two buy requests in one frame charge once", { timeout = 30 }, function(t, ctx)
			local p = ctx.player(1)
			local before = ctx.probe.snapshot(p)
			ctx.client(p):fire("ReplicatedStorage.Remotes.BuyItem", { "Sword" }, 2)   -- 2 requests, same frame
			ctx.settle(1)
			local changes = ctx.probe.diff(before, ctx.probe.snapshot(p))
			t.equal(p.leaderstats.Coins.Value, 400, "coins after one sword")
			t.note(ctx.probe.describe(changes))
		end)
	end)
end
```

## Test API

`s.test(id, title, options?, fn)` with options `{ players = n, timeout = seconds, expectFail = "reason" }`.

`t` (assertions and reporting):

| Call | Use |
|---|---|
| `t.equal(a, b, msg)`, `t.notEqual`, `t.truthy`, `t.falsy`, `t.near(a, b, tol)`, `t.throws(fn)` | assertions |
| `t.unchanged(changes, msg)` | assert a state diff is empty |
| `t.fail(msg)` | fail now |
| `t.skip(reason)` | not applicable here (reported as skipped) |
| `t.blocked(reason)` | cannot run in this environment (reported as blocked) |
| `t.note(text)` | attach evidence to the result |
| `t.finding{ title, severityHint, confidence, system, evidence, recommendation }` | record a defect; `confidence = "confirmed"` fails the test |

`ctx` (the session):

| Call | Use |
|---|---|
| `ctx.players()`, `ctx.player(i)` | connected players, sorted by name |
| `ctx.ensurePlayers(n)` | add clients until n are connected (returns ok, reason) |
| `ctx.client(player):fire(path, args, count)` / `:invoke(path, args, count, timeout)` | send from that real client; `count` > 1 sends in one frame |
| `ctx.client(player):reset()`, `:leave()`, `:gui()`, `:uiAudit()`, `:logs(mark)`, `:info()` | client-side actions and observations |
| `ctx.respawn(player)`, `ctx.waitForCharacter(player)` | kill on the server and wait for the new character |
| `ctx.probe.snapshot(player)`, `ctx.probe.diff(a, b)`, `ctx.probe.violations(snapshot, currencies)` | observable state and invariants |
| `ctx.probe.register(name, function(player) return {...} end)` | add server-only state (a profile table, a module cache) to every snapshot |
| `ctx.monitor.mark()`, `ctx.monitor.errorsSince(mark)` | server script errors in a window |
| `ctx.datastore`, `ctx.market` | the mocks (nil when not instrumented) |
| `ctx.rng` | `Random` seeded from the run seed; use it instead of `math.random` |
| `ctx.settle(seconds)`, `ctx.waitFor(fn, timeout)` | wait for effects; prefer `waitFor` on a condition |
| `ctx.profile`, `ctx.confirmed`, `ctx.options` | game profile and run options |

Special arguments for `fire`/`invoke` (decoded on the client): `QA.util.special("player")`, `"otherPlayer"`, `"character"`, `"nan"`, `"inf"`, `"nil"`, `("instance", "Workspace.Part")`.

## Rules that keep the suite trustworthy

- **Test the contract, not the current behaviour.** Write the expected value from the design, the docs or the developer's statement. A test written by copying what the code returns today locks the bug in.
- **A failing test for a real bug is a success.** Never weaken an assertion or change an expected value to make the suite green. If the bug will not be fixed now, mark the test `expectFail = "BUG-XXXXXX"`: it reports `xfail` while the bug exists and `xpass` (counted as a failure) the moment it is fixed, so the marker gets removed.
- **One behaviour per test**, named for the behaviour. Put the bug id in the test id.
- **Independent tests.** Set the state you need in the test or in `setup`; do not rely on another test having run. Reset what you changed in `teardown`.
- **No fixed sleeps where a condition exists.** `ctx.waitFor(function() return coins.Value == 400 end, 5)`.
- **Deterministic inputs.** Fixed values or `ctx.rng`.

## Running

```lua
shared.RobloxQA.run{ players = 2 }                              -- everything
shared.RobloxQA.run{ suites = { "shop", "purchases" } }         -- by suite
shared.RobloxQA.run{ tests = { "shop.bug_3f2a1c" } }            -- by id (substring match)
shared.RobloxQA.run{ exclude = { "memory." }, seed = 7 }        -- exclusions and a deterministic seed
```

Excluded tests are reported as skipped with the reason; tests that could not start are reported as blocked. Results accumulate in `qa/out/results_<runId>.json`.

## Before and after

Keep the results file from before a change and pass it as `--baseline` to `generate_report.py`. The report lists status changes, resolved and new confirmed defects, and tests present in the baseline that were not rerun (so they are not claimed as verified).

## Isolation limits

Tests in one run share one server session: module state, DataStore mock contents and player state carry over unless a test resets them. For full isolation run a suite on its own (`suites = { ... }`), which starts a fresh session. Order within a suite is registration order.

## Unit tests

Pure logic in ModuleScripts is better covered by unit tests in the project's framework (Jest Roblox or TestEZ) or Roblox's `rbx-unit-test` harness. Run those through their own runner and report their counts alongside these results; do not rewrite them into this format.
