# Static analysis

Static findings are leads. Nothing in this file counts as tested; label every such finding `static-only` and confirm it by reading the code or by a runtime test before calling it a bug.

## Three layers

1. **Kit heuristics** (always available): `shared.RobloxQA.static()` and `shared.RobloxQA.remotes()` scan every script source in the place. Roblox-specific patterns that general linters do not know.
2. **Maintained tools** (when installed): `shared.RobloxQA.exportSources()` writes every script to `qa/out/src` with a `sourcemap.json`, then `python scripts/static_tools.py --src <project>/qa/out/src`.
   - **selene** (Kampfkarren/selene, MPL-2.0): lints with the `roblox` standard library. Unused variables, shadowing, deprecated calls, incorrect standard-library use.
   - **luau-lsp analyze** (JohnnyMorganz/luau-lsp, MIT): the Luau type checker. It needs Roblox type definitions, which it neither ships nor downloads: `globalTypes.d.luau` from the luau-lsp repository (`scripts/` folder, same version tag), placed next to the executable or passed with `--definitions`. Without it the wrapper reports "needs Roblox definitions" and does not run, because every Roblox global would be reported as unknown.
   - **StyLua** (JohnnyMorganz/StyLua, MPL-2.0): formatting only. Always class "style".
   The wrapper looks on PATH, then `--tools-dir`, then `<skill>/.tools/bin`. A tool it cannot find is reported as "not installed", never as a pass. Do not install toolchains into a project unasked; tell the user what is missing.
   The exported sourcemap lists scripts and their ancestors only, so requires between scripts resolve but other instances do not. In a Rojo project run the tools on the repository instead, with the project's own `selene.toml`, `.luaurc` and full `sourcemap.json`.
   These tools report lint and type diagnostics. Review gameplay logic in source.
3. **Reading the code.** The agent reads every script behind a P0/P1 lead and every remote handler that changes state.

## Kit rules

| Rule | Class | Finds |
|---|---|---|
| S001 | defect | Script does not compile (checked with `loadstring`, so this one is exact) |
| S002 | style | Deprecated API: `wait`, `spawn`, `delay`, `:connect`, `SetPrimaryPartCFrame`, `FindPartOnRay`, `:Remove`, `Humanoid:LoadAnimation`, `Instance.new(class, parent)` |
| S003 | risk | `while true do` with no wait, yield, break or return in the body |
| S004 | risk | A dotted path or `WaitForChild("literal")` chain from a container that does not exist in the edit-time tree |
| S005 | risk | A listener on a long-lived signal connected inside `CharacterAdded` or `PlayerAdded` (duplicates per spawn or join) |
| S006 | risk | A `RunService` connection made per player in a script that never disconnects |
| S008 | risk | DataStore call with no `pcall` within the preceding lines |
| S009 | risk | Player data written with `SetAsync` |
| S010 | risk | Receipt handler never reads `PurchaseId`, or has no `NotProcessedYet` path |
| S011 | defect | `ProcessReceipt` assigned in more than one place |
| S012 | risk | A client script that survives respawn reads the character once |
| S013 | risk | `require(assetId)` or server-side `loadstring` |
| S014 | risk | `pcall(...)` as a bare statement (result discarded) |
| S015 | defect | Circular `require` between ModuleScripts |
| S016 | risk | DataStores are written but nothing calls `BindToClose` |
| S017 | defect | A client script writes `leaderstats` |
| S020 | risk | `.Character.X` with no nil check on the line |
| S021 | risk | `FindFirstChild(...)` result indexed directly |
| S022 | risk | `InvokeClient` on the server |
| S023 | risk | A script that reads with `pcall(GetAsync)` and also writes, with nothing marking a failed load |
| R001 | risk | A remote parameter reaches a state write with no range check |
| R002 | risk | A state-changing handler uses parameters without type checks |
| R003 | risk | A state-changing handler in a script with no timing or cooldown logic |
| R004 | risk | Damage applied with no distance or line-of-sight check |
| R005 | risk | A client-chosen instance is destroyed or reparented |
| R006 | risk | An item-action remote with no ownership reference |

## Known weaknesses of the heuristics

- Pattern matching on text with comments and strings removed; no data flow across functions or modules. Validation done in a helper function is not seen, so R001/R002 fire on handlers that validate elsewhere.
- Block boundaries are found by keyword counting; Luau `if ... then ... else ...` expressions are detected heuristically and can throw the count off in dense code.
- S004 knows only the edit-time tree. Instances created at runtime, streamed in, or cloned from storage are reported as missing.
- Handlers bound through networking libraries (Knit, Zap, ByteNet, Red, BridgeNet2) are not located. Read the library's definitions instead.
- S020/S021 look at one line. A nil check on the previous line is not seen.
- Third-party code under `Packages`, `_Index` or `node_modules` is skipped unless `static{ includeThirdParty = true }`.
- Instances whose name starts with a prefix in the ignore list (`__RobloxQA`, plus `QA.ignore{...}`) are excluded.


## Classes

- **defect**: wrong as written (does not compile, circular require, a second `ProcessReceipt`). Still say `static-only`.
- **risk**: a pattern that often hides a bug. Needs confirmation.
- **style**: a recommendation. Never count style findings as bugs, never raise their severity above P4, and never rewrite working code because of them.

## Categories the heuristics do not cover

Report these as reviewed by reading, or not reviewed: incorrect type assumptions (use luau-lsp), unreachable code, unbounded recursion, initialization order between scripts, race conditions across yields, and unsafe use of shared state across `task.spawn` threads.
