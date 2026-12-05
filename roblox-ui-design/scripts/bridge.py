#!/usr/bin/env python3
"""Local bridge between Roblox Studio and the skill's files.

Studio cannot read or write local files, and pasting a 60 KB bundle into every
`execute_luau` call is expensive. This server (bound to 127.0.0.1 only) lets a
ten-line bootstrap snippet pull the Luau toolkit into Studio and push audit
results / screenshots back to disk.

    python scripts/bridge.py [--port 8765] [--out .nrui-out]

Endpoints
    GET  /ping                 -> "nrui-bridge"
    GET  /bundle.luau          -> all scripts/*.luau + components, as one chunk
    GET  /file/<relpath>       -> a .luau/.json file under the skill root
    GET  /list?dir=components  -> JSON list of .luau files under a skill folder
    POST /out/<name>           -> save request body to <out>/<name>
    POST /png/<name>?w=&h=&row=&rows=   -> RGBA strip; assembled into <out>/<name>.png

Nothing outside the skill root is served and nothing outside --out is written.
"""
from __future__ import annotations

import argparse
import re
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_bundle  # noqa: E402

SAFE_NAME = re.compile(r"^[A-Za-z0-9._-]{1,120}$")
_png_buffers: dict[str, dict] = {}


class Handler(BaseHTTPRequestHandler):
    out_dir: Path = ROOT / ".nrui-out"

    def log_message(self, fmt, *args):  # quieter log
        sys.stderr.write("[bridge] " + (fmt % args) + "\n")

    def _send(self, code: int, body: bytes, ctype: str = "text/plain; charset=utf-8"):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        url = urlparse(self.path)
        if url.path == "/ping":
            return self._send(200, b"nrui-bridge")
        if url.path == "/bundle.luau":
            q = parse_qs(url.query)
            text = make_bundle.build(q.get("only", [None])[0], as_module="module" in q)
            return self._send(200, text.encode("utf-8"))
        if url.path == "/list":
            # /list?dir=components -> JSON array of .luau paths under that folder
            sub = parse_qs(url.query).get("dir", ["components"])[0]
            base = (ROOT / sub).resolve()
            if base != ROOT and ROOT not in base.parents or not base.is_dir():
                return self._send(404, b"not found")
            import json as _json
            files = sorted(p.relative_to(ROOT).as_posix() for p in base.rglob("*.luau"))
            return self._send(200, _json.dumps(files).encode("utf-8"), "application/json")
        if url.path.startswith("/file/"):
            rel = url.path[len("/file/"):]
            target = (ROOT / rel).resolve()
            if ROOT not in target.parents or target.suffix not in (".luau", ".json") or not target.is_file():
                return self._send(404, b"not found")
            return self._send(200, target.read_bytes())
        return self._send(404, b"not found")

    def do_POST(self):
        url = urlparse(self.path)
        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length)
        parts = url.path.strip("/").split("/")
        if len(parts) != 2 or not SAFE_NAME.match(parts[1]):
            return self._send(400, b"bad path")
        kind, name = parts
        self.out_dir.mkdir(parents=True, exist_ok=True)
        if kind == "out":
            (self.out_dir / name).write_bytes(body)
            return self._send(200, str(self.out_dir / name).encode())
        if kind == "png":
            q = parse_qs(url.query)
            try:
                w, h = int(q["w"][0]), int(q["h"][0])
                row, rows = int(q["row"][0]), int(q["rows"][0])
            except (KeyError, ValueError):
                return self._send(400, b"need w,h,row,rows")
            if not (0 < w <= 8192 and 0 < h <= 8192) or len(body) != rows * w * 4 or row + rows > h:
                return self._send(400, b"bad strip")
            buf = _png_buffers.setdefault(name, {"w": w, "h": h, "data": bytearray(w * h * 4), "got": 0})
            if buf["w"] != w or buf["h"] != h:
                buf = _png_buffers[name] = {"w": w, "h": h, "data": bytearray(w * h * 4), "got": 0}
            buf["data"][row * w * 4:(row + rows) * w * 4] = body
            buf["got"] += rows
            if buf["got"] >= h:
                from PIL import Image  # lazy: only needed for screenshots
                path = self.out_dir / (name if name.endswith(".png") else name + ".png")
                Image.frombytes("RGBA", (w, h), bytes(buf["data"])).convert("RGB").save(path)
                del _png_buffers[name]
                return self._send(200, str(path).encode())
            return self._send(200, b"partial")
        return self._send(400, b"bad kind")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--out", type=Path, default=Path.cwd() / ".nrui-out")
    args = ap.parse_args()
    Handler.out_dir = args.out.resolve()
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    print(f"nrui bridge on http://127.0.0.1:{args.port}  out={Handler.out_dir}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
