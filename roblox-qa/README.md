# Roblox QA

Run static audits and gameplay regression tests for a Roblox experience. The Studio kit checks multiplayer, respawns, UI, round state, and other gameplay systems. DataStore and purchase tests use mocks.

Start with [SKILL.md](SKILL.md) for setup and commands. The bridge requires Python and runs on the same machine as Roblox Studio. It writes reports and test results to the game project's `qa/out/` directory.

Run the offline checks from this skill directory with `python -B tests/test_tools.py`. Studio playtests require a connected Roblox Studio instance.

For internal use. No redistribution license is granted.
