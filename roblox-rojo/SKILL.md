---
name: roblox-rojo
description: Start, stop, inspect, and supervise the Rojo sync server for Roblox projects on Windows and Linux. Use when setting up Rojo, editing synced source, diagnosing a disconnect or restart, or temporarily serving a Git worktree on its main checkout's port.
license: Proprietary - internal use only
metadata:
  version: "1.2.0"
---

# Roblox Rojo

Run Rojo under a detached supervisor so syncing continues after the shell or agent session ends. Use `scripts/rojo.ps1` on Windows (Windows Management Instrumentation starts the supervisor outside the calling shell) and `scripts/rojo.sh` on Linux (a systemd user unit, for Studio running under Wine / Vinegar). Both take the same commands and options.

## Requirements

- Windows: Windows PowerShell 5.1 (`powershell.exe`) and WMI/CIM access to `Win32_Process`.
- Linux: bash, python3 and a systemd user session (`systemd-run --user`).
- A Rojo executable for the platform. The launcher uses `-RojoExe` when supplied, otherwise checks `tools/rojo/rojo.exe` (Linux: `tools/rojo/rojo`) in the project, then `rojo` on PATH.
- A Rojo project with `default.project.json`. The launcher reads `name` and `servePort`, which defaults to 34872 when omitted. Give each game its own port. Use a filename without spaces when passing `-ProjectFile` to select a different file.
- Roblox Studio with the Rojo plugin to connect and verify sync. Git is needed to find the main checkout for `down -Restore` when there is no recorded loan.

## Start and inspect sync

Use the installed directory containing this file. For a project-scoped install, use the corresponding skill directory inside the project.

| Client | Personal install directory relative to your home folder |
| --- | --- |
| Codex | `.agents/skills/roblox-rojo/` |
| Claude Code | `.claude/skills/roblox-rojo/` |

On Windows, run these commands from Windows PowerShell 5.1, substituting both directories:

```powershell
$skillRoot = '<installed roblox-rojo directory>'
$launcher = Join-Path $skillRoot 'scripts\rojo.ps1'
$project = '<project directory>'
& $launcher up -Project $project
& $launcher status -Project $project
& $launcher log -Project $project
# When sync should stop:
& $launcher down -Project $project
```

On Linux, the same commands and options go to `rojo.sh`:

```bash
launcher=<installed roblox-rojo directory>/scripts/rojo.sh
"$launcher" up -Project <project directory>
"$launcher" status -Project <project directory>
"$launcher" log -Project <project directory>
"$launcher" down -Project <project directory>
```

Use the launcher before editing synced files. After a start, restart, or checkout switch, reconnect the Rojo plugin to the project port. After the first edit, verify that the changed script or new instance reached Studio. If it did not, check `status` and `log` before continuing. Record the project's chosen port in the project's agent instructions, and point them at this skill instead of copying a launcher command, so the same instructions work on every computer (`AGENTS.md` for Codex or `CLAUDE.md` for Claude Code).

## Worktrees and port ownership

`up` is idempotent for a folder already served by its supervisor. A Git worktree of the same game can borrow the port from a supervised main checkout. The launcher treats folders with the same Rojo project `name` as the same game. Make sure you are switching between checkouts of that game. If `up` reports that the port is lent or belongs to another game or an unsupervised server for another folder, use `status` to identify the owner. A refused command exits with code 2. Keep the current owner's session running unless a port takeover is intended. `-Force` can take over another Rojo server, but an unrelated process holding the port must be stopped separately or use a different port.

From the worktree, borrow the port with `up` and return it with `down -Restore` before ending the session:

```powershell
$worktree = '<worktree directory>'
& $launcher up -Project $worktree
# Edit and verify the worktree in Studio.
& $launcher down -Project $worktree -Restore
```

Use the Rojo plugin's **Connect** button after each switch. If a loan is recorded, `down` restores the lender. With `-Restore`, the launcher can also find the Git main checkout when it uses the same port.

## Restart and logs

- Logs and run state live under `<project>/.rojo/`. The supervisor writes `serve.log` and the most recent Rojo stdout and stderr to `rojo.out` and `rojo.err`.
- If another supervised server owns the port, the competing supervisor stops. It replaces a same-folder unsupervised Rojo process and retries for other holders with a 5–60-second backoff. Check `status` for `BLOCKED`.
- After five consecutive non-port exits that each happen within ten seconds, the supervisor marks `GAVE-UP`. Read the log, correct the project or executable problem, and run `up` again.
- Avoid rapid create-delete, rename, or replacement operations inside synced directories while Rojo is watching them. Keep temporary files outside synced paths. Check for a restart after a large restructure.
- Linux: the server is the user unit `rojo-port-<port>` with `Restart=always`; five exits within 50 seconds mark it `GAVE-UP`. It ends at logout or reboot, so run `up` again afterwards. A same-folder unsupervised Rojo is replaced; any other holder of the port is refused (exit code 2) until stopped or `-Force` is given.
- Both clients share the existing per-user port registry at `~/.claude/roblox-rojo-state/port-<port>.json`. Keep that location consistent so detached supervisors and launchers see the same ownership records.
