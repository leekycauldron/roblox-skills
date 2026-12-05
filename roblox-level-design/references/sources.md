# Sources, licenses and how each is used

Grep this file; do not load it whole. Status: **V** = page opened and read during research (2026-11-30),
**U** = could not be opened (blocked / paywalled) and is cited from search snippets or memory only.
Nothing below is reproduced verbatim beyond short phrases; principles are paraphrased.
Numbers taken from a source are attributed where they appear in the other reference files.

## Contents
1. Agent-skill specifications
2. Existing agent skills reviewed
3. Roblox Creator Hub (engine facts)
4. Roblox Creator Hub (design curriculum)
5. Multiplayer shooter design
6. Hero / tactical shooters
7. Racing
8. Open world
9. Wayfinding and spatial psychology
10. Isovists, visibility graphs, procedural generation
11. Pacing, encounters, blockout, playtesting
12. Mobile-first
13. Onboarding / retention
14. Known gaps in the evidence base

## 1. Agent-skill specifications
| Source | Status | Used for |
|---|---|---|
| https://agentskills.io/specification | V | Frontmatter: `name` (1-64, a-z0-9-, equals folder name), `description` (<=1024), optional `license`, `compatibility`, `metadata`, `allowed-tools`. Body < 500 lines. |
| https://code.claude.com/docs/en/skills | V | Claude Code install paths (`~/.claude/skills/<name>/`, `.claude/skills/<name>/`), `/name` invocation, unknown keys ignored, YAML failure drops all fields. |
| https://platform.claude.com/docs/en/agents-and-tools/agent-skills/overview | V | Upload rule: only the six spec keys; name must not contain "claude"/"anthropic". |
| https://learn.chatgpt.com/docs/build-skills (redirect target of developers.openai.com/codex/skills) | V | Codex install paths (`.agents/skills`, `$HOME/.agents/skills`), `$skill-name` invocation, optional `agents/openai.yaml`. |
| https://github.com/openai/codex (`codex-rs/skills/src/parser.rs`, `ext/skills/src/host_roots.rs`) | V | Parser reads `name`, `description`, `metadata.short-description`; unknown keys ignored; `~/.codex/skills` still scanned but marked deprecated. |

## 2. Existing agent skills reviewed
| Repo | License | Status | What was taken |
|---|---|---|---|
| https://github.com/Scouten2/LevelDesignSkill | MIT, "Copyright (c) 2026 Scouten2" | V (SKILL.md, LICENSE, several references read; scripts read by docstring only) | **Ideas, re-implemented here, no code or prose copied**: jump-gap difficulty bands as a percentage of measured maximum reach; the dead-zone buffer around capability thresholds; fall bands; "unknown scores low" rubric rule; claim-confidence tags; "verified by script vs hand-traced" labelling. Its jump formulas are standard projectile kinematics. See LICENSE for the attribution notice kept for these derived ideas. |
| https://github.com/SyphoDev-yt/roblox-ai-skills | Custom free licence (no resale, link back when sharing) - not OSI | V (profile + headers) | Nothing copied. Cross-check only: its measured Roblox movement profile (JumpPower 50 -> apex ~6.37 studs, walking jump ~8.16 studs) and its report that PathfindingService was unreliable in Edit mode for its authors (it worked in this skill's own Studio test; probe per session). This skill ships its own ray-sampled nav grid either way. |
| https://github.com/gamedev-skills/awesome-gamedev-agent-skills | Apache-2.0 (per GitHub API) | V (one SKILL.md) | Pattern only: short SKILL.md with explicit routing. |
| https://github.com/AshExplained/roblox-skills | MIT (per API) | V (one SKILL.md) | Confirms the Studio MCP inspect loop (tree -> inspect -> capture -> navigate). |
| https://github.com/EL4CTEO/roblox-skills | MIT (per API) | partial | Build hygiene cross-check: parent last, `PivotTo`, `LightingStyle`. |
| https://github.com/TabooHarmony/roblox-brain | MIT (per API) | frontmatter only | Symptom-style trigger wording. |

## 3. Roblox Creator Hub - engine facts (docs are copyrighted; facts cited, not copied)
Base: https://create.roblox.com/docs
| Page | Status | Facts used |
|---|---|---|
| /reference/engine/classes/WorldRoot , /datatypes/RaycastParams , /workspace/raycasting | V | Raycast max length 15,000 studs; Blockcast/Spherecast/Shapecast max distance 1,024 studs and they miss parts already intersecting the shape; `ExcludeInstances`/`IncludeInstances` supersede `FilterType`+`FilterDescendantsInstances`; `CollisionGroup`, `RespectCanCollide`, `IgnoreWater`; client rays miss unstreamed parts. |
| /characters/pathfinding , /classes/PathfindingService , /classes/Path | V | CreatePath defaults: AgentRadius 2, AgentHeight 5, AgentCanJump true, AgentCanClimb false, WaypointSpacing 4; 3,000-stud straight-line limit; may fail past 20,000 nodes; PathStatus Success / NoPath; PathfindingModifier, PathfindingLink. Edit-mode behaviour is **not documented** - probe it. |
| /classes/Humanoid , /classes/StarterPlayer , /classes/Camera , /classes/Workspace , /physics/units | V | WalkSpeed 16, JumpHeight 7.2, JumpPower 50, UseJumpPower true, MaxSlopeAngle 89, FieldOfView 70 (vertical), Gravity 196.2, 1 stud = 28 cm. Default R15 height/width and HipHeight are **not published** - measure. The greybox curriculum page says "jump height 5 studs", conflicting with the API reference - measure. |
| /classes/PhysicsService , /classes/BasePart , /workspace/collisions , /enums/CollisionFidelity | V | 32 collision groups; CanCollide / CanTouch / CanQuery semantics; fidelity cost order Box < Hull < Default < PreciseConvexDecomposition. |
| /workspace/streaming | V | StreamingMinRadius 64, StreamingTargetRadius 1024, ModelStreamingMode Atomic / Persistent, StreamOutBehavior, `RequestStreamAroundAsync`. |
| /performance-optimization/design , /improve , /identify , /art/modeling/specifications , environmental-art/optimize-your-experience | V | **Roblox publishes no part-count, draw-call, triangle, light, particle or mobile-memory budgets.** Published: 16.67 ms frame at 60 FPS; 20,000 triangles per imported mesh; textures usually <= 512 px; RenderFidelity Automatic bands 250 / 500 studs; shadows off below quality level 4; light range documented as clamped at 120 studs (confirm the per-light maximum in Studio); instancing by identical MeshId + material; avoid partial transparency. |
| /classes/Lighting , /environment/lighting , /atmosphere , /post-processing-effects | V | `Lighting.Technology` deprecated in favour of `LightingStyle` (Realistic / Soft) + `PrioritizeLightingQuality`; Atmosphere fields; post-effect classes. |
| /classes/Terrain | V | FillBlock / FillBall / FillWedge / FillCylinder; voxel resolution fixed at 4 studs; 4,194,304 voxels per read/write. |
| /classes/CollectionService , /classes/Instance | V | Tags and attributes API, attribute naming rules. |
| /studio/mcp | V | Built-in Studio MCP server and its tool list; `save_place` never publishes. No licence stated. Legacy https://github.com/Roblox/studio-rust-mcp-server is MIT and archived. |

## 4. Roblox Creator Hub - design curriculum
| Page | Status | Principles used |
|---|---|---|
| /tutorials/curriculums/environmental-art (+ /greybox-your-environment, /develop-polished-assets, /assemble-an-asset-library, /construct-your-world, /optimize-your-experience) | V | Three-lane laser-tag sample: 2 spawn exits, <= 3 entrances per combat pocket, doors/halls >= 10 studs, walls >= 10 studs, 5-stud grid, coverless cross lanes, mirrored halves with team colours, playtest every step. |
| /tutorials/curriculums/core (/core/building/greybox-a-playable-area) | V | Greybox before art/scripts; progressive platform gaps. |
| /production/game-design/design-for-roblox , /ui/cross-platform-design | V | Most users on mobile; reserved bottom corners for thumbstick and jump. |
| /production/game-design/onboarding , /onboarding-techniques , /production/analytics/retention | V | Judge onboarding by D1 retention and funnel completion; FTUE under ~5 min; visual over text. |

## 5. Multiplayer shooter design
| Title | Author | Year | URL | License | Status |
|---|---|---|---|---|---|
| The Level Design Book | Robert Yang et al. | ongoing | https://book.leveldesignbook.com/ | CC BY-NC-SA 4.0 (text) - **non-commercial + share-alike, so only facts and paraphrase are used here** | V |
| Ben's Small Bible of Realistic Multiplayer Level Design | Benjamin Bauer | 2004 | https://www.benb-design.net/Articles/benb_article02.pdf | copyrighted, cite only | V |
| CS:GO Principles of Choke Point Level Design | AlexG, World of Level Design | 2013 | https://worldofleveldesign.com/categories/csgo-tutorials/csgo-principles-choke-point-level-design.php | copyrighted | V |
| 8 Secrets of a Great Multiplayer Map | Ben Burkart, 80.lv | 2015 | https://80.lv/articles/8-secrets-of-a-great-multiplayer-map/ | copyrighted | V |
| Multiplayer Level Design In-Depth | Pascal Luban | 2006 | https://www.gamedeveloper.com/design/multiplayer-level-design-in-depth-part-1-the-specific-constraints-of-multiplayer-level-design | copyrighted | V |

Used for: layout typologies (lanes, connector, figure-8), metrics as multiples of player size, timing both teams to first contact, 1-2 entrances per defended objective, >= 2 entries to open zones, spawn count 2-3x players (single source).

## 6. Hero / tactical shooters
| Title | Org | Year | URL | Status |
|---|---|---|---|---|
| The Creation of Split | Riot Games | 2020 | https://playvalorant.com/en-us/news/dev/the-creation-of-split | V |
| Uniting gameplay and style: Overwatch 2 map design | Blizzard | ~2022 | https://overwatch.blizzard.com/en-us/news/23785339 | V |
| Designing Overwatch maps when players can get everywhere | Game Developer | 2018 | https://www.gamedeveloper.com/design/the-challenge-of-designing-i-overwatch-i-maps-when-players-can-get-literally-everywhere- | V |
| Marvel Rivals developer interview | Epic | 2025 | https://www.unrealengine.com/en-US/developer-interviews/unreal-engine-powers-marvel-rivals-to-create-a-new-multiverse-of-marvel-heroes | U |

Used for: one geometric design goal per map; plan containment for the most mobile character first; warm/cool differentiation of mirrored halves; key high ground kept stable.
No official Supercell (Brawl Stars) or Arsenal map-design source was found; statements about them in this skill are tagged `[synthesis]`.

## 7. Racing
| Title | Org | URL | License | Status |
|---|---|---|---|---|
| FIA Appendix O | FIA 2023 | https://www.fia.com/sites/default/files/appendix_o_2023_published_31.08.2023.pdf | copyrighted regulation | V |
| Racing line | Wikipedia | https://en.wikipedia.org/wiki/Racing_line | CC BY-SA 4.0 | V |
| Centripetal Force, University Physics | OpenStax | https://phys.libretexts.org/Bookshelves/University_Physics/University_Physics_(OpenStax)/Book%3A_University_Physics_I_-_Mechanics_Sound_Oscillations_and_Waves_(OpenStax)/06%3A_Applications_of_Newton's_Laws/6.06%3A_Centripetal_Force | CC BY 4.0 | V |
| Rubber-Banding as a Design Requirement | Dave Mark | https://www.gamedeveloper.com/design/rubber-banding-as-a-design-requirement | copyrighted | V |
| Mario Kart 8 director interview (summary) | Nintendo Everything | https://nintendoeverything.com/mario-kart-8-director-on-being-free-of-gravity-restrictions-updating-the-classic-courses-d-pad-controls/ | copyrighted, secondary | V |

Used for: v = sqrt(mu g r) corner limit (rearranged), outside-apex-outside and late apex, width as a multiple of vehicle width, widths reworked per handling model, skyline landmarks for orientation. No verified primary source on kart shortcut risk/reward: that guidance is `[synthesis]`.

## 8. Open world
| Title | Org | URL | Status |
|---|---|---|---|
| CEDEC 2017 Breath of the Wild field design (fan translation mirror) | Nintendo | https://gist.github.com/idbrii/e39fe96279aa1670319bfa521d907399 | V |
| Witcher 3 "40-second rule" | CD Projekt, via press | https://www.tweaktown.com/news/59420/witcher-3s-40-second-rule-kept-players-engaged/index.html | U |

Used for: triangle occluders in three sizes, chained reveals, POI "gravity", heatmap-verified layout fixes. The 40-second cadence is tagged `[unverified]`.

## 9. Wayfinding and spatial psychology
| Title | Author | Year | URL | Status |
|---|---|---|---|---|
| The Image of the City | Kevin Lynch | 1960 | https://en.wikipedia.org/wiki/The_Image_of_the_City | V (summary) |
| Level Design Book - Wayfinding | Yang et al. | - | https://book.leveldesignbook.com/process/blockout/wayfinding | V |
| Invisible Intuition: Blockmesh and Lighting Tips | David Shaver, Robert Yang (GDC 2018) | 2018 | https://gdcvault.com/play/1025179/Level-Design-Workshop-Invisible-Intuition | V |
| Signifiers, Not Affordances | Don Norman | 2008 | https://jnd.org/signifiers-not-affordances/ | V |
| The Experience of Landscape (prospect-refuge) | Jay Appleton | 1975 | https://en.wikipedia.org/wiki/Jay_Appleton | V (bio only) |
| An Architectural Approach to Level Design, 2nd ed. | Christopher Totten | 2019 | https://www.routledge.com/An-Architectural-Approach-to-Level-Design/Totten/p/book/9780815361367 | V (catalogue only; contents cited from general knowledge, tagged `[convention]`) |

## 10. Isovists, visibility graphs, procedural generation
| Title | Author | Year | URL | Status |
|---|---|---|---|---|
| Isovist (Benedikt 1979) | Wikipedia | - | https://en.wikipedia.org/wiki/Isovist | V |
| From isovists to visibility graphs | Turner, Doxa, O'Sullivan, Penn | 2001 | https://discovery.ucl.ac.uk/id/eprint/160/ | U |
| Automated Isovist Computation for Minecraft | Herve, Salge | 2022 | https://arxiv.org/abs/2204.03752 | V |
| Procedural Content Generation in Games | Shaker, Togelius, Nelson | 2016 | https://www.pcgbook.com/ | V (not open-licensed; cite only) |
| Procedural Content Generation via Machine Learning | Summerville et al. | 2017 | https://arxiv.org/abs/1702.00539 | V |

Used for: `sight` (isovist area, radial fan), the sampled visibility graph and its degree as "exposure", generate-then-test layout candidates.

## 11. Pacing, encounters, blockout, playtesting
| Title | Author | URL | Status |
|---|---|---|---|
| Level Design Book: pacing, encounter, blockout, playtesting pages | Yang et al. | https://book.leveldesignbook.com/process/ | V |
| Designing Combat Encounters in Uncharted 2 | Benson Russell | https://www.gamedeveloper.com/design/designing-combat-encounters-in-i-uncharted-2-i- | V |

## 12. Mobile-first
| Title | Author | URL | Status |
|---|---|---|---|
| How Do Users Really Hold Mobile Devices? | Steven Hoober | https://www.uxmatters.com/mt/archives/2013/02/how-do-users-really-hold-mobile-devices.php | V |
| WCAG 2.2 Target Size | W3C | https://www.w3.org/WAI/WCAG22/Understanding/target-size-minimum.html | V |
| WCAG contrast ratio definition | W3C | https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html | cited from general knowledge |

## 13. Onboarding / retention
See section 4 (Roblox onboarding and retention pages).

## 14. Known gaps in the evidence base
- No official source for obby difficulty curves, simulator zone pacing, Brawl Stars or Arsenal map rules, or kart shortcut balance. Guidance on these is practitioner synthesis and is tagged as such.
- No Roblox-published performance budgets exist. Every budget in `performance.md` is a configurable heuristic.
- Default avatar dimensions must be measured per project; edit-mode pathfinding is undocumented (it worked in the one session tested).
