#!/usr/bin/env bash
# Linux launcher for a supervised Rojo server. Same commands as rojo.ps1:
#   rojo.sh up|status|log|down -Project <dir> [-ProjectFile <file>] [-RojoExe <path>] [-Force] [-Restore] [-Lines <n>]
# The server runs as a transient systemd user unit (rojo-port-<port>), so it outlives the calling shell or
# agent session and restarts on crash. It does not survive a reboot or logout: run `up` again.
# Exit codes: 0 ok, 1 error, 2 refused (the port belongs to something else; see `status`).
set -u

STATE_DIR="$HOME/.claude/roblox-rojo-state"

die() { echo "rojo.sh: $*" >&2; exit 1; }
refuse() { echo "rojo.sh: $*" >&2; exit 2; }

cmd="${1:-}"; [ $# -gt 0 ] && shift
project="."; project_file="default.project.json"; rojo_exe=""; force=0; restore=0; lines=40
while [ $# -gt 0 ]; do
  case "$1" in
    -Project|--project) project="${2:?}"; shift 2 ;;
    -ProjectFile|--project-file) project_file="${2:?}"; shift 2 ;;
    -RojoExe|--rojo-exe) rojo_exe="${2:?}"; shift 2 ;;
    -Lines|--lines) lines="${2:?}"; shift 2 ;;
    -Force|--force) force=1; shift ;;
    -Restore|--restore) restore=1; shift ;;
    *) die "unknown argument: $1" ;;
  esac
done
case "$cmd" in up|status|log|down) ;; *) die "usage: rojo.sh up|status|log|down -Project <dir> [-ProjectFile <file>] [-Force] [-Restore]" ;; esac

command -v systemd-run >/dev/null && systemctl --user show-environment >/dev/null 2>&1 \
  || die "needs a systemd user session (systemd-run --user)"
command -v python3 >/dev/null || die "needs python3"

project="$(cd "$project" 2>/dev/null && pwd -P)" || die "project folder not found"
[ -f "$project/$project_file" ] || die "$project/$project_file not found"

# name<TAB>port of a Rojo project file
project_info() {
  python3 - "$1" <<'PY'
import json, sys
d = json.load(open(sys.argv[1], encoding="utf-8-sig"))
print(f"{d.get('name', '')}\t{d.get('servePort', 34872)}")
PY
}
state_get() { # <file> <key>
  [ -f "$1" ] || return 0
  python3 - "$1" "$2" <<'PY'
import json, sys
try:
    print(json.load(open(sys.argv[1])).get(sys.argv[2]) or "")
except Exception:
    pass
PY
}
state_put() { # <file> key=value ...
  mkdir -p "$STATE_DIR"
  python3 - "$@" <<'PY'
import json, sys
json.dump(dict(a.split("=", 1) for a in sys.argv[2:]), open(sys.argv[1], "w"), indent=1)
PY
}

IFS=$'\t' read -r name port < <(project_info "$project/$project_file") || die "cannot read $project_file"
[ -n "$port" ] || die "cannot read servePort from $project_file"
unit="rojo-port-$port"
state="$STATE_DIR/port-$port.json"
logdir="$project/.rojo"

unit_active() { systemctl --user is-active --quiet "$unit"; }
unit_failed() { systemctl --user is-failed --quiet "$unit"; }
port_pid() { ss -ltnpH "sport = :$port" 2>/dev/null | sed -n 's/.*pid=\([0-9]*\).*/\1/p' | head -1; }

find_rojo() {
  if [ -n "$rojo_exe" ]; then echo "$rojo_exe"
  elif [ -x "$1/tools/rojo/rojo" ]; then echo "$1/tools/rojo/rojo"
  else command -v rojo || die "rojo not found (pass -RojoExe, or put it on PATH)"; fi
}

start_unit() { # <project> <project file> <name> <lender> <lender file>
  local dir="$1" file="$2" exe; exe="$(find_rojo "$1")" || exit 1
  mkdir -p "$dir/.rojo"
  systemctl --user stop "$unit" 2>/dev/null
  systemctl --user reset-failed "$unit" 2>/dev/null
  echo "$(date '+%F %T') up $dir ($file) port $port" >> "$dir/.rojo/serve.log"
  systemd-run --user --quiet --collect --unit="$unit" --description="Rojo $3 ($dir)" \
    --working-directory="$dir" \
    -p Restart=always -p RestartSec=2 -p StartLimitIntervalSec=50 -p StartLimitBurst=5 \
    -p "StandardOutput=append:$dir/.rojo/rojo.out" -p "StandardError=append:$dir/.rojo/rojo.err" \
    "$exe" serve "$file" --port "$port" || die "systemd-run failed"
  state_put "$state" "project=$dir" "projectFile=$file" "name=$3" "lender=$4" "lenderFile=$5" "unit=$unit"
  local i
  for i in 1 2 3 4 5 6 7 8 9 10; do
    [ -n "$(port_pid)" ] && unit_active && { echo "UP: $3 from $dir ($file) on port $port. Click Connect in Studio's Rojo plugin."; return 0; }
    sleep 0.5
  done
  echo "rojo.sh: Rojo did not start listening on port $port; last output:" >&2
  tail -n 15 "$dir/.rojo/rojo.err" "$dir/.rojo/rojo.out" 2>/dev/null >&2
  exit 1
}

case "$cmd" in
up)
  owner="$(state_get "$state" project)"; owner_file="$(state_get "$state" projectFile)"; owner_name="$(state_get "$state" name)"
  lender=""; lender_file=""
  if unit_active; then
    if [ "$owner" = "$project" ] && [ "$owner_file" = "$project_file" ]; then
      echo "UP (already): $name from $project ($project_file) on port $port."; exit 0
    elif [ "$owner" = "$project" ]; then
      lender="$(state_get "$state" lender)"; lender_file="$(state_get "$state" lenderFile)"   # same folder, other project file
    elif [ "$owner_name" = "$name" ]; then
      lender="$(state_get "$state" lender)"; lender_file="$(state_get "$state" lenderFile)"
      if [ -z "$lender" ]; then lender="$owner"; lender_file="$owner_file"; fi   # borrow; remember who to hand back to
      [ "$lender" = "$project" ] && { lender=""; lender_file=""; }
    elif [ "$force" = 0 ]; then
      refuse "port $port is serving another game ($owner_name from $owner). Use a different port, or -Force to take over."
    fi
  else
    pid="$(port_pid)"
    if [ -n "$pid" ]; then
      holder="$(ps -o comm= -p "$pid" 2>/dev/null)"
      holder_dir="$(readlink -f "/proc/$pid/cwd" 2>/dev/null)"
      if [ "$holder" = "rojo" ] && { [ "$holder_dir" = "$project" ] || [ "$force" = 1 ]; }; then
        kill "$pid" 2>/dev/null; sleep 1
      elif [ "$holder" = "rojo" ]; then
        refuse "port $port is held by an unsupervised rojo (pid $pid, folder $holder_dir). Stop it, or use -Force."
      else
        refuse "port $port is held by another program ($holder, pid $pid). Stop it or use a different port."
      fi
    fi
  fi
  start_unit "$project" "$project_file" "$name" "$lender" "$lender_file"
  ;;
status)
  owner="$(state_get "$state" project)"
  if unit_active; then
    echo "UP: $(state_get "$state" name) from $owner ($(state_get "$state" projectFile)) on port $port, pid $(systemctl --user show -p MainPID --value "$unit"), unit $unit"
    lender="$(state_get "$state" lender)"; [ -n "$lender" ] && echo "LENT by: $lender (hand back with: down -Project $owner -Restore)"
    [ "$owner" != "$project" ] && echo "NOTE: this folder ($project) is not the one being served."
  elif unit_failed; then
    echo "GAVE-UP: Rojo kept exiting on port $port. Read the log (rojo.sh log), fix the cause, run up again."
  else
    pid="$(port_pid)"
    if [ -n "$pid" ]; then echo "BLOCKED: port $port is held by an unsupervised process ($(ps -o comm= -p "$pid"), pid $pid, folder $(readlink -f "/proc/$pid/cwd" 2>/dev/null))."
    else echo "DOWN: nothing is serving port $port."; fi
  fi
  ;;
log)
  for f in serve.log rojo.out rojo.err; do
    [ -s "$logdir/$f" ] && { echo "== $logdir/$f"; tail -n "$lines" "$logdir/$f"; }
  done
  journalctl --user -u "$unit" -n 10 --no-pager 2>/dev/null | sed 's/^/journal: /'
  ;;
down)
  owner="$(state_get "$state" project)"
  if unit_active && [ -n "$owner" ] && [ "$owner" != "$project" ] && [ "$force" = 0 ]; then
    refuse "port $port is serving $owner, not this folder. Run down from that folder, or use -Force."
  fi
  lender="$(state_get "$state" lender)"; lender_file="$(state_get "$state" lenderFile)"
  systemctl --user stop "$unit" 2>/dev/null
  systemctl --user reset-failed "$unit" 2>/dev/null
  rm -f "$state"
  echo "$(date '+%F %T') down $project" >> "$logdir/serve.log" 2>/dev/null
  if [ -z "$lender" ] && [ "$restore" = 1 ]; then
    main="$(git -C "$project" worktree list --porcelain 2>/dev/null | sed -n '1s/^worktree //p')"
    if [ -n "$main" ] && [ "$main" != "$project" ] && [ -f "$main/default.project.json" ]; then
      IFS=$'\t' read -r main_name main_port < <(project_info "$main/default.project.json")
      [ "$main_port" = "$port" ] && { lender="$main"; lender_file="default.project.json"; }
    fi
  fi
  if [ -n "$lender" ] && [ -f "$lender/${lender_file:-default.project.json}" ]; then
    echo "DOWN: $project. Handing port $port back to $lender."
    start_unit "$lender" "${lender_file:-default.project.json}" "$name" "" ""
  else
    echo "DOWN: port $port is free."
  fi
  ;;
esac
