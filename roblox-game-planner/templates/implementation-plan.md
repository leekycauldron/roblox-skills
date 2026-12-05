# Implementation plan: {{TITLE}}

This document is complete on its own. It was written for a coding session that has not seen the
planning conversation. Status tags: `CONFIRMED` approved by the founder; `ASSUMED` a default chosen
to keep moving, change it if it proves wrong and say so; `DELEGATED` yours to decide within the
stated limits; `PROPOSED` suggested but not approved, do not build it; `UNRESOLVED` not decided, see
section G before building on it. Track 1 means a small commercial experiment: build the required scope
quickly, measure real players, and let the result decide what happens next.

<!-- AUTO:unresolved -->
<!-- /AUTO:unresolved -->

## A. Executive brief

<!-- AUTO:brief -->
<!-- /AUTO:brief -->

**Intended player experience.** {{FILL: two or three sentences: what a session feels like from the player's side, in plain words}}

**Release scope.** {{FILL: one sentence: what ships in this build and what "commercially testable" means for it}}

## B. Gameplay specification

**First-time player experience.** {{FILL: second by second for the first minute: where they spawn, what they see, the first action, the first reward. No tutorial text walls}}

**Core loop.** {{FILL: numbered steps of one loop, with the expected duration of one loop}}

**Controls.** {{FILL: each action with its touch, keyboard/mouse and gamepad input. Touch first}}

**Rewards.** {{FILL: what is granted, when, by which server event}}

**Progression.** {{FILL: what gets better, what unlocks, roughly how long to the first three milestones}}

**Multiplayer behaviour.** {{FILL: what other players can see and do; what happens alone on a server}}

**Failure and recovery.** {{FILL: what can go wrong for the player (miss, fall, die, run out) and how they get back into the loop}}

**Session structure.** {{FILL: intended session length, natural stopping points, what brings them back}}

**Endgame or repeatable play.** {{FILL: what a player who has finished the launch content does; "none at launch" is an acceptable answer if stated}}

## C. Content specification

{{FILL: a table with one row per item and the columns Type (map, asset, item, NPC, effect, animation, audio), Name, Quantity, Source (existing, toolbox/library, generate, build), Owner task. Include every quantity the build needs; write "none" for types the game does not use}}

## D. Economy and monetization

**Currencies.** {{FILL}}

**Income sources and spending.** {{FILL: sources with rate or amount; sinks with price range}}

**Upgrade structure and curves.** {{FILL: the shape and targets (for example "first upgrade inside 60 s, ten upgrades in the first session"). Exact numbers are DELEGATED to roblox-economy unless stated}}

**Game passes and developer products.** {{FILL: a table: Product, Type, What it grants on the server, Price hypothesis in Robux, Status. Mark prices as hypotheses}}

**Anti-exploit requirements.** {{FILL: which values the server computes and validates, receipt handling, rate limits}}

## E. Technical requirements

**Existing codebase.** {{FILL: where the project lives, how source reaches Studio (Rojo or Studio-only), what already exists, and what is not known and must be found out first. For a live game: what must not change}}

<!-- AUTO:reuse -->
<!-- /AUTO:reuse -->

**Data persistence.** {{FILL: what is saved, key layout, when; session locking expectations}}

**Server authority and networking.** {{FILL: what the client may request, what the server decides; expected remote traffic}}

**Input support and mobile performance.** {{FILL: required inputs; the lowest device class that must run it}}

**Security.** {{FILL: remotes that change state and the validation each needs}}

## F. Visual and UI requirements

**Art direction.** {{FILL: palette, shape language, lighting mood, references named with the principle taken from each. Say whether the founder confirmed it or it is the planner's default; either way the UI and level specialists proceed with it without asking}}

**UI hierarchy and HUD.** {{FILL: what is always on screen, what is contextual, what lives in menus}}

**Onboarding.** {{FILL: how the first action is taught without blocking play}}

**Shop interfaces.** {{FILL: which shops exist and what each must disclose}}

**Feedback.** {{FILL: the moments that must feel good and what each needs (sound, effect, camera, number)}}

**Mobile layout.** {{FILL: orientation and anything that must stay clear of the thumbstick and jump button}}

**Advertising presentation.** {{FILL: the moment in the game that the thumbnail and ad must show}}

## G. Scope boundaries

<!-- AUTO:scope -->
<!-- /AUTO:scope -->

<!-- AUTO:ledger -->
<!-- /AUTO:ledger -->

## H. Validation requirements

<!-- AUTO:validation -->
<!-- /AUTO:validation -->

**Required analytics events.** {{FILL: a table: Event, Fired when (server-side, after success), Fields. Do not re-log what Roblox dashboards already give (joins, sessions, retention, Robux revenue)}}

**First-session funnel.** {{FILL: the ordered steps from join to the first repeat of the loop and the first purchase prompt}}

**Metrics to read.** {{FILL: acquisition (impressions, click-through, cost per play), engagement (average session time, funnel step conversion), D1 retention when the cohort is mature, payer conversion and revenue against ad spend when available. State the sample each needs or that it will be directional only}}

**First advertising experiment.** {{FILL: the hypothesis, two or three thumbnail or icon concepts, the audience, the spend. Spending is the founder's action, not the execution session's}}

**Scale, iterate or stop.** {{FILL: the founder's conditions for scaling spend, for one more improvement cycle, and for maintenance mode. Use benchmarks only with their source and date; otherwise say the threshold is the founder's judgment}}

## I. Execution instructions

You are the lead developer for this build. Deliver the launch scope in section G, nothing more.

**How to run it**

1. Inspect the real repository and the Roblox Studio environment before trusting anything above about them. List the connected Studio instances and the MCP tools that actually exist; if more than one Studio is connected and the plan does not name the place, ask which one. If a fact in this plan is wrong about the codebase, the codebase wins: note the difference and adapt. File paths in the work packages are the intended layout: map them to the real tree and keep the same ownership split. If source does not reach Studio from files (no Rojo or similar), either set that up in wave 0 or treat every file as its matching Studio instance, in which case no task is file-only and tasks that write run one at a time.
2. Find out what this session can do: subagents, parallel sessions, git worktrees, more than one Studio instance. Do not assume any of them.
3. Read the `SKILL.md` of each specialist skill named in the work packages before assigning its task. The skills are read-only by default; the founder's authorizations in section E are what lets them build. If a named skill is not installed, do its package yourself and judge it by the acceptance criteria that do not depend on that skill's own tools.
4. Do the wave 0 foundation yourself: project structure, shared configuration, data schema, remote contracts, service interfaces, naming, module ownership. The shared contracts below are the starting point.
5. Hand each work package to a subagent that loads the assigned skill. Give it the package text, the shared game facts from section E, and the contracts it uses. If subagents are not available, do the same packages yourself in wave order and say so in the final report.
6. Run a wave's tasks concurrently only as far as the environment allows. One Studio instance runs one play session and its place is not isolated by git worktrees: apply Studio writes one task at a time, and never run two playtests at once in one Studio.
7. Review every returned package against its acceptance criteria before integrating it. Reject work that touches files or instances outside its ownership.
8. Integrate in the order of the waves, then run the review wave, fix what is critical, and re-test what the fixes touched.
9. Finish with the deliverables listed at the end of this section.

**Decide without asking** anything reversible inside the approved scope: values, names, layouts, timings, module structure. Record each such choice in the final report. **Stop and ask the founder** only when a critical requirement is missing, two CONFIRMED requirements conflict, an irreversible action is needed, the scope has to change materially, an essential tool or permission is unavailable, or the decision would change how the game plays.

**Never without the founder's explicit go-ahead for that action:** publishing, spending Robux or money, buying assets, turning on ads or external telemetry, writing to production DataStores, deleting existing work, or building anything listed as awaiting approval, deferred or rejected. Adding analytics calls to the source is part of the build; they record nothing until the founder publishes.

**If time runs out.** {{FILL: the order in which to drop or shrink work if the build is heading past the budget, P1 first, then named P0 items in the order they matter least to the experiment; and what must never be cut (the loop, saving, the release check)}}

**Ownership rules.** The lead owns shared architecture, the shared contracts and final integration. A specialist changes only what its package lists. A specialist that needs a contract changed asks the lead; it does not redesign shared systems. Temporary tooling that a skill installs in the place (for example its `ReplicatedStorage.__...` folder) is removed by the same task before it returns.

<!-- AUTO:execution -->
<!-- /AUTO:execution -->

**Every work package returns:** work completed; files and instances modified; tests executed and their results (executed, static-only, skipped or blocked, never implied); known limitations; unresolved blockers; integration notes.

**Final deliverables.** {{FILL: the list, for example: the playable place (unpublished), source committed on a branch, QA report with the release-gate recommendation, analytics event catalog, the list of ASSUMED and DELEGATED choices made, what was not tested, and the manual steps left for the founder (publish, products, ads)}}
