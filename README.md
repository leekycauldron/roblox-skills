# Roblox Skills

Ten reusable skills for planning, building, and validating Roblox experiences.

| Skill | Use it for |
| --- | --- |
| [Roblox Game Planner](roblox-game-planner/SKILL.md) | Scope an idea and produce an implementation handoff |
| [Roblox Level Design](roblox-level-design/SKILL.md) | Design, review, and playtest maps |
| [Roblox Game Feel](roblox-game-feel/SKILL.md) | Tune movement, controls, feedback, and combat feel |
| [Roblox UI Design](roblox-ui-design/SKILL.md) | Design and review Roblox interfaces across devices |
| [Roblox Economy](roblox-economy/SKILL.md) | Model progression, rewards, currencies, and pricing |
| [Roblox QA](roblox-qa/SKILL.md) | Run gameplay regressions in Studio, audit scripts, and generate release reports |
| [Roblox Performance](roblox-performance/SKILL.md) | Profile frame time, memory, rendering, and networking |
| [Roblox Analytics](roblox-analytics/SKILL.md) | Define events and analyze funnels, retention, and experiments |
| [Roblox Blender](roblox-blender/SKILL.md) | Generate and export 3D models with headless Blender, then rebuild them in Studio |
| [Roblox Rojo](roblox-rojo/SKILL.md) | Keep Rojo running on Windows or Linux and hand off Studio sync between Git worktrees |

## Install on another computer

In GitHub, open this repository and copy its HTTPS clone URL from **Code**. On the target computer, run `git clone <clone-url>`. If you use the GitHub CLI, you can also run `gh repo clone OWNER/roblox-skills`. Replace `OWNER` with the account shown at the top of this repository.

Open the checkout and copy the ten `roblox-*` folders together into your client's personal skills directory.

| Client | Directory relative to your home folder |
| --- | --- |
| Codex | `.agents/skills/` |
| Claude Code | `.claude/skills/` |

Create the directory if needed and back up any existing copies before replacing them. Start a new session and invoke the planner by name, or choose a specialist directly. To update, pull the latest changes into the checkout and copy the folders again.

Offline tools use Python. Install and connect Roblox Studio's MCP server on the machine where you want to run Studio tools. Each skill lists the requirements for its workflows.

For internal use. Individual skill notices apply.
