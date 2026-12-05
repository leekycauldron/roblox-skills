# Specialist skill registry

Use this summary to assign work packages. The seven companion skills keep the names below and can
be installed alongside the planner. The receiving session reads the installed `SKILL.md` for each
assigned specialist before using it. Follow those current instructions when they differ from this summary.

## Facts that shape every plan

- **Every specialist is read-only by default.** Each needs the user's authorization before it edits the
  place or the source. The plan's authorizations block (state: `authorizations.*`) is that authorization;
  without it, the lead must ask before the first write.
- **None of them publishes, saves the place uninvited, spends, or touches production.** The plan must not
  ask them to.
- **None of the seven is a general gameplay programmer.** Data persistence, remotes, purchase handlers,
  round logic and the glue between systems belong to the lead (skill `lead` in a task). Specialists
  design, measure, build inside their domain and review.
- **Each skill builds its own game profile** (five different files). Give all of them the same "shared
  game facts" table (plan section E): genre, audience, devices, camera, avatar, players per server, session
  length, intended feel, performance target. Otherwise each will ask, or guess differently.
- **Studio is the bottleneck.** QA says one agent per Studio; performance and game feel say not to start
  or stop playtests another session owns. Four skills install temporary tooling under
  `ReplicatedStorage` and run a localhost bridge. Offline modes run in parallel freely; Studio work is
  serialized unless there are several Studio instances.
- **Studio numbers are not device numbers.** No skill can state phone FPS or real-device behaviour.
  Human playtests on real phones stay on the founder's list.

## The skills

### roblox-level-design
- **Owns:** maps: layout, greybox, build, spatial audit, art pass, telemetry-driven optimization.
- **Modes:** DESIGN (files only), BUILD (writes), AUDIT (read-only), POLISH (writes), OPTIMIZE.
- **Needs:** genre and concept; movement facts (walk speed, jump, abilities) which it prefers to measure;
  player count; theme. Map convention `Workspace/<Parent>/<MapName>/{Gameplay, Decor, Markers, Boundary}`
  and `Map*` tags.
- **Produces:** game profile, layout JSON, candidates ranked with trade-offs, analysis and report with
  coordinates, the greybox in Studio, a collision-preserving polish pass, a playtest plan.
- **Tools:** Python 3.9 standard library; Studio MCP for build, engine raycasts and Play-mode probes.
  DESIGN and offline audits need no Studio.
- **Parallel:** DESIGN alongside anything. BUILD and POLISH write to `Workspace.<Map>` and `Lighting`: own
  those instances exclusively.

### roblox-game-feel
- **Owns:** moment-to-moment feel: movement, combat responsiveness, hit and reward feedback, camera,
  animation, VFX, audio, input latency, mobile controls.
- **Modes:** DESIGN (a spec: timings, curves, feedback plan), AUDIT (default), IMPLEMENT and TUNE (edit,
  after approval), VALIDATE.
- **Needs:** genre and the **intended feel in the team's words** (it asks for this; put it in the
  package); the mechanic's code or spec. Server authority is non-negotiable for it.
- **Produces:** feel spec, measured audit and 13-category report, reference modules to adapt
  (`FeedbackController`, `CameraFeedback`, `HitFeedback`, `InputBuffer`, `EffectPool`, `AudioVariation`),
  `traversal_capabilities.json` for level design.
- **Tools:** Python 3.9; Studio MCP for measurement, with a temporary `ReplicatedStorage.__GameFeelTools`
  folder and a bridge on port 47615. Works from source alone when Studio is absent.
- **Use for a new game:** DESIGN then IMPLEMENT of the core interaction's client side and its feedback.
  The server rules of the mechanic may sit in the same package if the task says so; shared systems do not.
- **Parallel:** DESIGN and source-only work freely. Measurement needs a playtest.

### roblox-ui-design
- **Owns:** HUD, menus, shops, inventories, onboarding UI; design tokens; device audits.
- **Modes:** Research, Design, Build (writes), Audit, Polish (writes), Validate.
- **Needs:** what the player does every 30 seconds; what must be on screen; **references and an agreed
  visual direction before it builds** (it stops to get agreement; put the direction in plan section F and
  say it is agreed); the product list for shops; the project's UI framework if any.
- **Produces:** `game_ui_profile.json`, design system JSON, layout specs for a 667x375 landscape phone
  first, built UI, device-matrix and Play-mode audits, annotated screenshots, scored report.
- **Tools:** Python 3.10, Pillow for screenshots; Studio MCP for rendered checks, with a temporary
  ModuleScript in `ReplicatedStorage` and a bridge on port 8765. Static mode without Studio.
- **Parallel:** Design and source Build freely. Rendered audits need the Studio and a play session.
- **Refuses:** dark patterns (fake discounts, hidden odds, disguised purchase buttons).

### roblox-economy
- **Owns:** currencies, sources and sinks, upgrade and rebirth curves, rarity odds, product design and
  pricing, revenue scenarios, economy exploit audit.
- **Modes:** DESIGN, BALANCE, AUDIT, SIMULATE, MONETIZE, FORECAST, UPDATE, OPTIMIZE.
- **Needs:** genre; **pacing targets** (time to first purchase, upgrades per session, time to end of
  content) or it uses genre heuristics; the product list; for live games the real server code and, ideally,
  analytics.
- **Produces:** `economy_profile.json`, monetization catalog, seeded simulations with distributions,
  proposed config values, price analysis, forecast scenarios, exploit findings. It proposes numbers; it
  does not write the game's currency system.
- **Tools:** Python 3.9 standard library, fully offline. Studio MCP only to inspect an existing place.
- **Parallel:** with everything. Give it one config file to own.
- **Refuses:** paid competitive power, hidden odds, painful-free-path monetization. Platform fee and
  DevEx figures must be re-verified with a date before money numbers are quoted.

### roblox-qa
- **Owns:** functional, security, persistence, purchase, multiplayer and regression testing; release gate.
- **Modes:** full audit, targeted debugging, regression, security audit, multiplayer, pre-release, fix
  and verify (only when authorized).
- **Needs:** the integrated place in Edit mode; a `qa/game_profile.json` with a confirmed block (remotes
  with valid and invalid requests, transactions, state machines, product ids): give it the shared
  contracts. Python on the same machine.
- **Produces:** static findings, runtime suite results (lifecycle, respawn, remotes, economy, datastore,
  purchases, multiplayer, physics, state, memory), triage file, `qa_report.md` with PASS / CONDITIONAL
  PASS / BLOCKED / INSUFFICIENT TEST COVERAGE, draft bug reports.
- **Tools:** Studio MCP is required; bridge on port 38917; mocks for DataStore and Marketplace.
- **Parallel:** **exclusive use of its Studio.** Up to 8 clients, one server, no real devices.
- **Never:** real DataStore writes, real purchases, `save_place`, publishing.

### roblox-performance
- **Owns:** frame time, memory, network traffic, server scalability, streaming, mobile budgets.
- **Modes:** Profile, Audit, Optimize (authorized, one change at a time), Stress test, Benchmark, Guard
  (review only what changed).
- **Needs:** expected players, NPC and effect counts, target devices, session length; a genre budget
  preset. It asks for these or marks them assumptions.
- **Produces:** static Luau findings, scene audits, benchmark files, before/after comparisons, report.
  Optional runtime libraries (quality manager, object pool, update scheduler, spatial hash).
- **Tools:** Python 3.9; `script_audit.py` needs no Studio. Measurements need Studio MCP and a temporary
  `ReplicatedStorage.__PerfKit`.
- **Parallel:** Guard and static audit freely, even while QA holds the Studio. Profiling and stress need
  a playtest.
- **For a small prototype:** Guard on the new source is usually enough; add a profile run only if the game
  has many moving instances, NPCs or particles.

### roblox-analytics
- **Owns:** event instrumentation, funnels, retention, monetization and ad analysis, A/B tests,
  forecasts, competitor research, performance reports.
- **Modes:** Instrument, Audit, Diagnose, Optimize, Experiment, Forecast, Research, Report.
- **Needs:** a `game_profile.json` (genre, loop, session length, products, funnel, costs). For analysis:
  Creator Dashboard or Ads Manager exports from the founder. **Studio MCP gives it no dashboard data.**
- **Produces:** validated event catalog and generated Luau, a server instrumentation module, funnel and
  retention analysis with n and intervals, experiment designs and verdicts, forecasts, opportunity
  ranking, reports with handoffs to the other skills.
- **Tools:** Python 3.10 standard library, offline; optional API fetchers when the owner sets a key.
- **Parallel:** with everything. Events are **not recorded from Studio playtests**: verification happens
  in the published place (View Events), which is a founder step after release.
- **During planning:** its Research mode and `score_opportunities.py` serve the RESEARCH command; its
  Forecast mode and `roblox-economy`'s `revenue_projector.py ads` serve validation budgeting.

## Hand-offs between skills

| From | To | Artefact |
|---|---|---|
| game-feel | level-design | `traversal_capabilities.json`, `game_profile.json` (measured speeds, jump, sizes) |
| economy | ui-design | product list and what each grants (shop content and disclosure) |
| economy | analytics | currencies and products for the event catalog |
| ui-design | qa | UI audit JSON and state captures |
| analytics | lead | the list of call sites for each event |
| performance | qa | regression checks after an optimization |
| qa, performance, ui-design | lead | findings for the fix wave |

## Choosing who runs

| Game or change | Likely packages |
|---|---|
| New simple simulator (Track 1) | lead foundation, game-feel (core interaction), economy, level-design, ui-design, analytics, then qa, performance Guard, ui audit |
| New PvP or movement game | add game-feel measurement and level-design AUDIT of the built map; multiplayer QA |
| Economy rebalance of a live game | economy (AUDIT, BALANCE), lead applies, qa regression |
| New shop or pass in a live game | economy (MONETIZE), ui-design, lead, qa purchases suite, analytics events |
| Performance complaint | performance (Profile, Audit, Optimize), qa regression |
| "Why is retention low?" | analytics (Diagnose) first; the plan follows its handoffs |

Leave a skill out when its domain is untouched. Fold a ten-minute job into a neighbouring package rather
than giving it its own agent.
