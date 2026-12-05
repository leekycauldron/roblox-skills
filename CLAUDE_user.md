# Working rules for all projects

## Project CLAUDE.md files
A project's CLAUDE.md describes the project **as it is now**. It is loaded on every request, so every line costs tokens.
- Current state only. When something changes, edit the existing line in place. No "since <date>" notes, no
  "was X, now Y", no changelogs. Delete anything that is no longer true.
- History belongs in git commit messages, not in CLAUDE.md.
- Keep it under ~200 lines. Detail about one system goes in `docs/<system>.md`, with a one-line pointer in CLAUDE.md.
- Don't copy values that live in code; name the file and key instead.

## Keeping project facts current
- If the project folder isn't a git repo, offer to set one up (with a .gitignore for media / binaries) before making changes.
- When you learn a lasting fact about the project (place / universe / group ids, Rojo port, a product or badge id,
  where a system lives, a decision the user made), write it into the right section of the project's CLAUDE.md
  right away, in place, without being asked. If a section still holds a placeholder like "(fill in)", replace it
  once the conversation settles it (e.g. the game's pitch and loop after the first design chat).

## Ending a task
When a task is finished, or the user says "wrap up":
1. Rewrite the Status section of the project's CLAUDE.md to match how things are now. Remove finished items; don't append.
2. Fix any other line in CLAUDE.md (or the touched docs file) that the work made untrue.
3. If the project is a git repo, commit with a message describing what changed (this is the changelog).
4. Tell the user it's a good point to start a fresh session.

## Reading code
- Grep, or Read with offset / limit, for files over ~1,000 lines; don't read big files whole.

## Delegating
- Delegate self-contained mechanical edits that can be fully specified in a few sentences (e.g. the same change
  across many tiers, adding items that follow an existing pattern) to a Sonnet subagent. Keep edits that depend on
  design decisions from this conversation in the main session.
- Broad code searches and reading go to an Explore subagent on Haiku; only its conclusion comes back.
