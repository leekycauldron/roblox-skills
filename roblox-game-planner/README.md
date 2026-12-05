# Roblox game planner

Plan a Roblox game or update through conversation. The skill tracks decisions, checks scope and prepares
a plan that a separate coding session can use with the seven companion Roblox skills.

Install the `roblox-game-planner` folder alongside the companion skills in your agent's user or project
skills directory. The command-line tools use Python 3.9 or newer and the standard library.

Open an agent session in the game project and ask to plan a game. Ask for status, scope or readiness as
you go. The planner writes state and generated documents to the project's `planning/` directory.
When the plan is ready, use `planning/execution-prompt.md` in a new coding session in the same project.

Skip committing project planning files to this skills repository. They can contain design decisions,
budgets, source locations and permissions.
