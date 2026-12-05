#!/usr/bin/env python3
"""Package the PerfKit Luau modules for installation into Roblox Studio.

Three delivery routes, all producing the same instances under
ReplicatedStorage.__PerfKit:

  bridge   bridge.py serves the bundle over localhost; one short execute_luau
           snippet downloads and installs it (fastest, nothing pasted).
  chunks   `bundle.py chunks OUT_DIR` writes self-contained Luau snippets,
           each small enough to pass to execute_luau one at a time.
  rojo     `bundle.py rojo OUT_DIR` writes a folder + project fragment for
           Rojo-managed places.

The kit is temporary profiling instrumentation. Remove it with
snippets/uninstall.luau before saving or publishing.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
SKILL_DIR = SCRIPTS_DIR.parent
KIT_NAME = "__PerfKit"

# file -> (instance name, class, run context)
MANIFEST: dict[str, tuple[str, str, str | None]] = {
    "util.luau": ("Util", "ModuleScript", None),
    "perfkit.luau": ("PerfKit", "ModuleScript", None),
    "runtime_profiler.luau": ("RuntimeProfiler", "ModuleScript", None),
    "game_profile.luau": ("GameProfile", "ModuleScript", None),
    "instance_audit.luau": ("InstanceAudit", "ModuleScript", None),
    "rendering_audit.luau": ("RenderingAudit", "ModuleScript", None),
    "physics_audit.luau": ("PhysicsAudit", "ModuleScript", None),
    "npc_audit.luau": ("NpcAudit", "ModuleScript", None),
    "ui_audit.luau": ("UiAudit", "ModuleScript", None),
    "streaming_audit.luau": ("StreamingAudit", "ModuleScript", None),
    "memory_audit.luau": ("MemoryAudit", "ModuleScript", None),
    "network_audit.luau": ("NetworkAudit", "ModuleScript", None),
    "connection_tracker.luau": ("ConnectionTracker", "ModuleScript", None),
    "stress_test.luau": ("StressTest", "ModuleScript", None),
    "benchmark_runner.luau": ("BenchmarkRunner", "ModuleScript", None),
    "host_server.luau": ("HostServer", "Script", "Server"),
    "host_client.luau": ("HostClient", "Script", "Client"),
}

# Optional reusable runtime libraries (assets/runtime). Installed only when
# asked for (tests, or a project that wants to adopt them).
RUNTIME_MANIFEST: dict[str, tuple[str, str, str | None]] = {
    "quality_manager.luau": ("QualityManager", "ModuleScript", None),
    "object_pool.luau": ("ObjectPool", "ModuleScript", None),
    "update_scheduler.luau": ("UpdateScheduler", "ModuleScript", None),
    "spatial_hash.luau": ("SpatialHash", "ModuleScript", None),
}


def collect(include_runtime: bool = False, extra_dirs: list[Path] | None = None) -> list[dict]:
    """Return [{name, className, runContext, source}] for every kit module."""
    modules: list[dict] = []
    sources = [(SCRIPTS_DIR, MANIFEST)]
    if include_runtime:
        sources.append((SKILL_DIR / "assets" / "runtime", RUNTIME_MANIFEST))
    for base, manifest in sources:
        for filename, (name, class_name, run_context) in manifest.items():
            path = base / filename
            if not path.exists():
                raise FileNotFoundError(f"kit module missing: {path}")
            modules.append(
                {
                    "name": name,
                    "className": class_name,
                    "runContext": run_context,
                    "source": path.read_text(encoding="utf-8"),
                }
            )
    # Extra directories: every *.luau becomes a ModuleScript named after the
    # file stem (used to ship test fixtures alongside the kit).
    for extra in extra_dirs or []:
        for path in sorted(Path(extra).glob("*.luau")):
            modules.append(
                {
                    "name": path.stem,
                    "className": "ModuleScript",
                    "runContext": None,
                    "source": path.read_text(encoding="utf-8"),
                }
            )
    return modules


INSTALL_BODY = r"""
local function install(modules)
	local ReplicatedStorage = game:GetService("ReplicatedStorage")
	local kit = ReplicatedStorage:FindFirstChild("__PerfKit")
	if kit and kit:GetAttribute("PerfKitTemp") ~= true then
		return "STOPPED: ReplicatedStorage.__PerfKit exists and was not created by PerfKit. Not touching it."
	end
	if not kit then
		kit = Instance.new("Folder")
		kit.Name = "__PerfKit"
		kit:SetAttribute("PerfKitTemp", true)
		kit.Parent = ReplicatedStorage
	end
	local names = {}
	for _, m in modules do
		local inst = kit:FindFirstChild(m.name)
		if inst and inst.ClassName ~= m.className then
			inst:Destroy()
			inst = nil
		end
		if not inst then
			inst = Instance.new(m.className)
			inst.Name = m.name
		end
		inst.Source = m.source
		if m.runContext then
			inst.RunContext = Enum.RunContext[m.runContext]
		end
		inst.Parent = kit
		table.insert(names, m.name)
	end
	return string.format("PerfKit installed: %d modules in %s (%s)", #names, kit:GetFullName(), table.concat(names, ", "))
end
"""


def bridge_install_snippet(base_url: str, runtime: bool = False, tests: bool = False) -> str:
    query = []
    if runtime:
        query.append("runtime=1")
    if tests:
        query.append("tests=1")
    url = f"{base_url}/bundle" + ("?" + "&".join(query) if query else "")
    return (
        "-- Run with execute_luau, datamodel_type = \"Edit\" (not during a playtest).\n"
        "local HttpService = game:GetService(\"HttpService\")\n"
        f"local body = HttpService:GetAsync(\"{url}\", true)\n"
        "local modules = HttpService:JSONDecode(body)\n" + INSTALL_BODY + "return install(modules)\n"
    )


def _long_string(text: str) -> str:
    level = 0
    while f"]{'=' * level}]" in text or f"[{'=' * level}[" in text:
        level += 1
    eq = "=" * level
    # A leading newline right after the opening bracket is skipped by Luau.
    return f"[{eq}[\n{text}]{eq}]"


def chunk_snippets(modules: list[dict], max_bytes: int) -> list[str]:
    chunks: list[list[dict]] = [[]]
    size = 0
    for m in modules:
        length = len(m["source"].encode("utf-8")) + 200
        if chunks[-1] and size + length > max_bytes:
            chunks.append([])
            size = 0
        chunks[-1].append(m)
        size += length
    snippets = []
    for index, group in enumerate(chunks, 1):
        entries = []
        for m in group:
            run_context = f'"{m["runContext"]}"' if m["runContext"] else "nil"
            entries.append(
                f'\t{{ name = "{m["name"]}", className = "{m["className"]}", '
                f"runContext = {run_context}, source = {_long_string(m['source'])} }},"
            )
        snippets.append(
            f"-- PerfKit install chunk {index}/{len(chunks)}. Run with execute_luau, datamodel_type = \"Edit\".\n"
            "local modules = {\n" + "\n".join(entries) + "\n}\n" + INSTALL_BODY + "return install(modules)\n"
        )
    return snippets


def cmd_chunks(args: argparse.Namespace) -> int:
    modules = collect(args.runtime, args.extra)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    snippets = chunk_snippets(modules, args.max_bytes)
    for i, text in enumerate(snippets, 1):
        (out / f"install_{i:02d}.luau").write_text(text, encoding="utf-8", newline="\n")
    print(f"wrote {len(snippets)} install chunk(s) to {out} ({len(modules)} modules)")
    print("Run each with execute_luau (datamodel_type=Edit) in order, then start the playtest.")
    return 0


def cmd_rojo(args: argparse.Namespace) -> int:
    modules = collect(args.runtime, args.extra)
    out = Path(args.out) / KIT_NAME
    out.mkdir(parents=True, exist_ok=True)
    for m in modules:
        if m["className"] == "ModuleScript":
            filename = f"{m['name']}.luau"
        elif m["runContext"] == "Client":
            filename = f"{m['name']}.client.luau"
        else:
            filename = f"{m['name']}.server.luau"
        (out / filename).write_text(m["source"], encoding="utf-8", newline="\n")
        if m["className"] == "Script":
            # Rojo: .meta.json sets RunContext so the host runs from ReplicatedStorage.
            (out / f"{m['name']}.meta.json").write_text(
                json.dumps({"properties": {"RunContext": m["runContext"]}}, indent=2),
                encoding="utf-8",
            )
    (out / "init.meta.json").write_text(
        json.dumps({"attributes": {"PerfKitTemp": True}}, indent=2), encoding="utf-8"
    )
    fragment = {"ReplicatedStorage": {KIT_NAME: {"$path": str(out.as_posix())}}}
    (Path(args.out) / "perfkit.project.fragment.json").write_text(json.dumps(fragment, indent=2), encoding="utf-8")
    print(f"wrote Rojo folder {out} and perfkit.project.fragment.json")
    print("Merge the fragment into the project's tree under ReplicatedStorage; remove it when profiling is done.")
    return 0


def cmd_json(args: argparse.Namespace) -> int:
    modules = collect(args.runtime, args.extra)
    text = json.dumps(modules)
    if args.out == "-":
        sys.stdout.write(text)
    else:
        Path(args.out).write_text(text, encoding="utf-8")
        print(f"wrote {args.out} ({len(text)} bytes, {len(modules)} modules)")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    for name, fn, default_out in (("chunks", cmd_chunks, "perf-out/install"), ("rojo", cmd_rojo, "perf-out/rojo"), ("json", cmd_json, "-")):
        p = sub.add_parser(name)
        p.add_argument("out", nargs="?", default=default_out)
        p.add_argument("--runtime", action="store_true", help="include assets/runtime libraries")
        p.add_argument("--extra", action="append", default=[], help="extra directory of *.luau ModuleScripts")
        if name == "chunks":
            p.add_argument("--max-bytes", type=int, default=60000)
        p.set_defaults(fn=fn)
    args = parser.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    raise SystemExit(main())
