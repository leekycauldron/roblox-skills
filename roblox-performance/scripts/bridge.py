#!/usr/bin/env python3
"""Localhost bridge between Roblox Studio (execute_luau) and the file system.

Studio's execute_luau runs with plugin permissions and can reach
http://127.0.0.1 through HttpService even when the place's HttpEnabled is off.
The bridge uses that to:

  GET  /<token>/bundle[?runtime=1&tests=1]  serve the PerfKit modules as JSON
  POST /<token>/save/<name>                 write a JSON result to <out>/<name>.json
  GET  /<token>/health

It binds to 127.0.0.1 only, requires a random token in the path, accepts only
JSON bodies, and writes only inside the output directory. Nothing is sent
anywhere else. Stop it (Ctrl+C) when profiling is finished.

    python bridge.py --out perf-out
"""
from __future__ import annotations

import argparse
import json
import re
import secrets
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bundle  # noqa: E402

SAFE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.\-]{0,120}$")
MAX_BODY = 64 * 1024 * 1024


class Handler(BaseHTTPRequestHandler):
    server_version = "PerfKitBridge/1"
    token = ""
    out_dir = Path(".")
    tests_dir: Path | None = None

    def log_message(self, fmt: str, *args) -> None:  # quieter, flushes for tailing
        sys.stdout.write("[bridge] " + (fmt % args) + "\n")
        sys.stdout.flush()

    def _send(self, code: int, payload, content_type: str = "application/json") -> None:
        body = payload if isinstance(payload, bytes) else json.dumps(payload).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _route(self) -> tuple[list[str], dict] | None:
        parsed = urlparse(self.path)
        parts = [p for p in parsed.path.split("/") if p]
        if not parts or not secrets.compare_digest(parts[0], self.token):
            self._send(403, {"error": "bad token"})
            return None
        return parts[1:], parse_qs(parsed.query)

    def do_GET(self) -> None:  # noqa: N802
        route = self._route()
        if route is None:
            return
        parts, query = route
        if parts == ["health"]:
            self._send(200, {"ok": True, "out": str(self.out_dir)})
        elif parts == ["bundle"]:
            # Resolved per request so tests added after startup are picked up.
            extra = [self.tests_dir] if (query.get("tests") and self.tests_dir and self.tests_dir.exists()) else []
            try:
                modules = bundle.collect(include_runtime=bool(query.get("runtime")), extra_dirs=extra)
            except FileNotFoundError as exc:
                self._send(500, {"error": str(exc)})
                return
            self._send(200, modules)
        else:
            self._send(404, {"error": "not found"})

    def do_POST(self) -> None:  # noqa: N802
        route = self._route()
        if route is None:
            return
        parts, _ = route
        if len(parts) != 2 or parts[0] != "save" or not SAFE_NAME.match(parts[1]):
            self._send(404, {"error": "use POST /<token>/save/<name> with name [A-Za-z0-9_.-]"})
            return
        length = int(self.headers.get("Content-Length", "0"))
        if length <= 0 or length > MAX_BODY:
            self._send(413, {"error": "empty or oversized body"})
            return
        raw = self.rfile.read(length)
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            self._send(400, {"error": f"body is not JSON: {exc}"})
            return
        name = parts[1][:-5] if parts[1].endswith(".json") else parts[1]
        path = self.out_dir / f"{name}.json"
        path.write_text(json.dumps(data, indent=1), encoding="utf-8")
        self._send(200, {"saved": str(path), "bytes": length})


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", default="perf-out", help="directory results are written to")
    parser.add_argument("--port", type=int, default=0, help="0 picks a free port")
    parser.add_argument("--token", default=None, help="fixed token (default: random)")
    parser.add_argument("--tests-dir", default=None, help="directory of *.luau test modules served with ?tests=1")
    args = parser.parse_args(argv)

    out_dir = Path(args.out).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    Handler.token = args.token or secrets.token_urlsafe(12)
    Handler.out_dir = out_dir
    default_tests = bundle.SKILL_DIR / "tests" / "studio"
    Handler.tests_dir = Path(args.tests_dir).resolve() if args.tests_dir else default_tests

    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    base = f"http://127.0.0.1:{server.server_address[1]}/{Handler.token}"
    info = {"url": base, "out": str(out_dir)}
    (out_dir / "bridge.json").write_text(json.dumps(info, indent=1), encoding="utf-8")
    (out_dir / "install.luau").write_text(bundle.bridge_install_snippet(base), encoding="utf-8", newline="\n")
    print(f"PerfKit bridge listening on {base}")
    print(f"results directory: {out_dir}")
    print(f"install snippet:   {out_dir / 'install.luau'}  (run with execute_luau, datamodel_type=Edit)")
    sys.stdout.flush()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        try:
            (out_dir / "bridge.json").unlink()
        except OSError:
            pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
