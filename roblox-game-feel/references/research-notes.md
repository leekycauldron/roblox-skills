# Research notes and sources

What this skill draws on, what was taken from each, and licensing. Principles are summarised in this skill's own words; no source text, code or assets were copied in. Checked November 2026.

## Game-feel craft

| Source | Ideas used here |
|---|---|
| Steve Swink, *Game Feel* (2008) | feel as real-time control plus simulated space plus polish; response-time thresholds (about 100 ms to feel instantaneous, about a quarter second for a correction cycle); describing motion by its attack, sustain and release |
| Game Maker's Toolkit (Mark Brown), videos on platformer characters, feedback and "juice" | acceleration, deceleration and jump-arc parameters as the definition of a platformer character; coyote time and jump buffering; variable jump height; faster fall |
| Jan Willem Nijman (Vlambeer), "The Art of Screenshake" talk | layering many small feedback additions on one mechanic; bigger effects, impact pauses, camera kick, permanence; the caution that it serves the action |
| Squirrel Eiserloh, "Math for Game Programmers: Juicing Your Cameras With Math" (GDC) | trauma-based shake: additive trauma, squared response, smooth noise, rotational versus translational shake |
| Martin Jonasson and Petri Purho, "Juice it or lose it" talk | easing, squash and stretch, sound and particles as cumulative polish |
| Fighting-game frame data conventions | startup, active and recovery phases; hit-stop; cancel windows; input buffers |
| Gabriel Gambetta, "Fast-Paced Multiplayer" articles; Valve's latency compensation notes | client prediction, server reconciliation, entity interpolation, lag compensation with a rewind cap |
| Apple Human Interface Guidelines; Material Design | minimum touch-target sizes (44 pt, 48 dp) |
| WCAG 2.x | flashing threshold (three per second); not relying on colour alone |

Numbers quoted as conventions in the references (coyote time 0.06 to 0.12 s, buffers 0.08 to 0.15 s, hit-stop 30 to 120 ms, shake under about 2 degrees for aiming) are common practice across these sources and shipped games. They are starting points for tuning, not measured optima.

## Roblox platform facts

Taken from the Roblox Creator Hub documentation and DevForum announcements, via the public creator-docs repository. Verified by reading the docs, not by testing every one in Studio, so the tools read uncertain properties defensively.

- Input Action System (`InputAction`, `InputBinding`, `InputContext`) is released; ContextActionService binding is discouraged for new work; `UserInputService.PreferredInput` is the documented way to detect the primary input type.
- `Humanoid:LoadAnimation` deprecated in favour of `Animator:LoadAnimation`; `Enum.AnimationPriority` order Core, Idle, Movement, Action to Action4; `GetMarkerReachedSignal` for animation markers.
- Server Authority (`Workspace.AuthorityMode = Server`), full release July 2026, opt-in: fixed 60 Hz simulation via `RunService:BindToSimulation`, engine prediction and rollback, 8 playing tracks per Animator, input through InputActions.
- Audio: `Sound`/`SoundGroup` still supported; the audio graph (`AudioPlayer`, `AudioEmitter`, `AudioListener`, `Wire`) recommended for new work. `Sound.Pitch` deprecated for `PlaybackSpeed`.
- Particles: documented per-emitter ceiling of 400 particles per second, 100 on mobile.
- Physics: 240 Hz with adaptive timestepping; network ownership set from the server on unanchored assemblies.
- Networking: `UnreliableRemoteEvent` with a payload limit near 1,000 bytes; remote rate limit around 500 requests per second per client; `Workspace:GetServerTimeNow()` for a shared clock; `Player:GetNetworkPing()`.
- `Stats` service members (`FrameTime`, `HeartbeatTime`, `PhysicsStepTime`, `DataSendKbps`, memory by tag) readable from scripts.
- Accessibility: `GuiService.ReducedMotionEnabled`, `PreferredTransparency`, `PreferredTextSize`.
- Studio network simulation (latency, jitter, loss) and device emulation, exposed to agents as Studio MCP skills.

Not verified from documentation and therefore treated as unknown by the tools: how quality level throttles particle counts; whether `GetNetworkPing` reflects simulated latency; `settings()` accessor spelling for network emulation.

## Existing agent skills reviewed

Read at listing and README level to see what exists and avoid duplicating it. Nothing was copied.

| Skill | Licence | Covers | Gap this skill fills |
|---|---|---|---|
| `game-feel` in gamedev-skills/awesome-gamedev-agent-skills | Apache-2.0 | engine-neutral advice: trauma shake, hit-stop, easing, knockback, number pops | no Roblox specifics, no measurement |
| `game-feel` in akillness/jeo-skills | MIT | response-chain tracing, baseline before tuning, one variable at a time; validates a written contract | checks a document, not a running game |
| `game-feel` in jarrodmedrano/jarrod-claude-skills | MIT (per README) | Swink's framework for responsive controls | advice only |
| TabooHarmony/roblox-brain | MIT | Roblox animation, VFX, camera, audio and Studio MCP skills | feel is spread across skills; no instrumentation |
| nonlooped/roblox-suite | MIT | Roblox VFX, animation, audio, MCP | no feel skill |

No reviewed skill measured a live Roblox game (input-to-feedback latency, attack timelines, camera shake, traffic) through the Studio MCP. That is this skill's main contribution.

## Skill format

- Agent Skills specification (agentskills.io): `name` and `description` required; name lower-case with hyphens, matching the folder; description up to 1,024 characters; SKILL.md body under about 500 lines; references loaded on demand.
- Claude Code: personal skills in `~/.claude/skills/<name>/`, project skills in `.claude/skills/<name>/`.
- Codex: skills in `.agents/skills/<name>/` up the directory tree and `~/.agents/skills/<name>/`; optional `agents/openai.yaml` for display and tool dependencies.
- This skill uses only the common frontmatter fields so one folder works in both.

## Assets

The skill ships no audio, animation, image or model assets. The test fixture references sound files bundled with Roblox Studio (`rbxasset://sounds/...`) and a Roblox-owned default animation id, and only inside a scratch test place.
