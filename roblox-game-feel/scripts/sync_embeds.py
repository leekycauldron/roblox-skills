#!/usr/bin/env python3
"""Keep the shared blocks inside each Luau tool identical to their sources.

Each tool must be one self-contained file, because it is sent to Studio as a
single execute_luau call. Shared code therefore lives in one place and is
copied in between region markers:

    --#region prelude   <- scripts/_prelude.luau
    --#region watch     <- scripts/_watch.luau
    --#region rules     <- schemas/source_rules.json (as a JSON string literal)

    python scripts/sync_embeds.py          rewrite the tools in place
    python scripts/sync_embeds.py --check  exit 1 if any tool is out of date
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
RULES = SCRIPTS.parent / "schemas" / "source_rules.json"
REGION = re.compile(r"--#region (\w+)\n.*?--#endregion", re.S)


def blocks():
    rules = json.loads(RULES.read_text(encoding="utf-8"))["rules"]
    rules_json = json.dumps(rules, separators=(",", ":"), ensure_ascii=True)
    assert "]==]" not in rules_json
    out = {"rules": "--#region rules\n-- Generated from schemas/source_rules.json by sync_embeds.py.\n"
                    f"local RULES_JSON = [==[{rules_json}]==]\n--#endregion"}
    for name in ("prelude", "watch"):
        text = (SCRIPTS / f"_{name}.luau").read_text(encoding="utf-8").replace("\r\n", "\n").strip()
        assert text.startswith(f"--#region {name}") and text.endswith("--#endregion"), name
        out[name] = text
    return out


def main(argv=None):
    check = "--check" in (argv or sys.argv[1:])
    sources = blocks()
    stale = []
    for path in sorted(SCRIPTS.glob("*.luau")):
        if path.name.startswith("_"):
            continue
        text = path.read_text(encoding="utf-8").replace("\r\n", "\n")
        updated = REGION.sub(lambda m: sources.get(m.group(1), m.group(0)), text)
        if updated != text:
            stale.append(path.name)
            if not check:
                path.write_text(updated, encoding="utf-8", newline="\n")
    if check and stale:
        print("out of date: " + ", ".join(stale) + " (run python scripts/sync_embeds.py)")
        return 1
    print(("would update: " if check else "updated: ") + (", ".join(stale) or "nothing, all tools in sync"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
