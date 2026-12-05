#!/usr/bin/env python3
"""Local bridge between Roblox Studio and this skill's files.

Sending a 500-line tool through execute_luau costs thousands of tokens each
time, and so does reading its JSON result back. With the bridge running, Studio
fetches the tool from this machine and posts the result straight into the run
folder; the agent only sends a four-line loader and gets a short summary back.

    python scripts/bridge.py <run_dir> [--port 47615]

Then, in execute_luau (Edit datamodel):

    local H = game:GetService("HttpService")
    local B = "http://127.0.0.1:47615"
    local json = loadstring(H:GetAsync(B .. "/tool/vfx_audit", true))({})
    return H:PostAsync(B .. "/result/vfx_audit", json)

The table passed to the loaded tool overrides its CONFIG. Add "?as=<name>" to
the result URL to keep several runs of one tool in the same run folder.

Serves only this skill's own files (scripts/, modules/, tests/studio/), only to
127.0.0.1. Stop it with Ctrl+C when the audit is finished.

That loader works in the Edit datamodel only: Client and Server have neither
loadstring nor HTTP. For those, GET /install returns scripts/_install.luau,
which (run in Edit) copies the tools into the place as ModuleScripts; their
results are then saved from Studio's log by scripts/collect_results.py.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parent.parent
SERVED = {"tool": ROOT / "scripts", "module": ROOT / "modules", "test": ROOT / "tests" / "studio"}
NAME = re.compile(r"^[A-Za-z][A-Za-z0-9_]*$")


def summarise(result):
    """A few lines the agent can read instead of the whole result."""
    lines = [f"{result.get('tool')} ok={result.get('ok', True)} datamodel={result.get('datamodel')} mode={result.get('mode')}"]
    if result.get("error"):
        lines.append("error: " + str(result["error"]))
    metrics = result.get("metrics") or {}
    if isinstance(metrics, dict) and metrics:
        lines.append("metrics: " + ", ".join(f"{k}={v}" for k, v in sorted(metrics.items())))
    for finding in result.get("findings") or []:
        lines.append(f"[{finding.get('severity')}/{finding.get('basis')}] {finding.get('id')}: {finding.get('title')}")
    limits = result.get("limitations") or []
    if limits:
        lines.append(f"{len(limits)} limitation note(s) saved with the result")
    return "\n".join(lines)


class Handler(BaseHTTPRequestHandler):
    run_dir = Path(".")

    def log_message(self, fmt, *args):  # keep the console quiet but informative
        sys.stderr.write("bridge: " + fmt % args + "\n")

    def reply(self, status, text):
        body = text.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parts = urlparse(self.path).path.strip("/").split("/")
        if parts == ["ping"]:
            return self.reply(200, "roblox-game-feel bridge")
        if parts == ["install"]:
            return self.reply(200, (ROOT / "scripts" / "_install.luau").read_text(encoding="utf-8"))
        if len(parts) == 2 and parts[0] in SERVED and NAME.match(parts[1]):
            path = SERVED[parts[0]] / (parts[1] + ".luau")
            if path.is_file():
                return self.reply(200, path.read_text(encoding="utf-8"))
        self.reply(404, "not found")

    def do_POST(self):
        url = urlparse(self.path)
        parts = url.path.strip("/").split("/")
        if len(parts) != 2 or parts[0] != "result" or not NAME.match(parts[1]):
            return self.reply(404, "not found")
        length = int(self.headers.get("Content-Length") or 0)
        if length > 8_000_000:
            return self.reply(413, "result too large")
        raw = self.rfile.read(length).decode("utf-8", errors="replace")
        try:
            result = json.loads(raw)
            if isinstance(result, str):
                result = json.loads(result)
        except ValueError:
            return self.reply(400, "body is not JSON; nothing saved")
        if not isinstance(result, dict):
            return self.reply(400, "body is not a tool result; nothing saved")
        if result.get("started"):
            return self.reply(200, f"{parts[1]}: recording started (not saved; call again with action = 'stop')")
        label = (parse_qs(url.query).get("as") or [parts[1]])[0]
        if not NAME.match(label):
            return self.reply(400, "bad 'as' name")
        out = self.run_dir / "raw" / f"{label}.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        self.reply(200, f"saved {out.as_posix()}\n" + summarise(result))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("run_dir", help="folder that receives raw/<tool>.json")
    parser.add_argument("--port", type=int, default=47615)
    args = parser.parse_args(argv)
    Handler.run_dir = Path(args.run_dir)
    (Handler.run_dir / "raw").mkdir(parents=True, exist_ok=True)
    # Never share a port: on Windows the default reuse flag lets two servers bind
    # the same port and requests go to whichever started first.
    ThreadingHTTPServer.allow_reuse_address = False
    try:
        server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    except OSError as err:
        print(f"port {args.port} is in use ({err}); choose another with --port", file=sys.stderr)
        return 2
    print(f"bridge on http://127.0.0.1:{args.port} -> {Handler.run_dir.resolve()}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
