"""Bundling Luau tools for the Studio MCP `execute_luau` tool, and reading their results back.

A tool is a .luau file whose first line is `--!rld <name>: <one-line description>`.
`bundle()` prepends the config as `local __CFG = {...}` and inlines `--#include <file>` lines.
Results come back as text: either the whole JSON or `{"rld":"chunk",...}` pages (see common.luau).
"""
import json
import os
import re

SCRIPTS = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
TOOL_DIRS = ("studio", "inspection", "generation", "analysis", "telemetry", "visualization", "reporting")


def lua_literal(v, depth=0):
    if v is None:
        return "nil"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        if isinstance(v, float) and v != v:
            return "0/0"
        return repr(round(v, 4)) if isinstance(v, float) else str(v)
    if isinstance(v, str):
        return '"' + v.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\r", "") + '"'
    if isinstance(v, (list, tuple)):
        return "{" + ",".join(lua_literal(x, depth + 1) for x in v) + "}"
    if isinstance(v, dict):
        parts = []
        for k, x in v.items():
            if x is None:
                continue
            key = k if re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", str(k)) else '["%s"]' % str(k).replace('"', '\\"')
            parts.append("%s=%s" % (key, lua_literal(x, depth + 1)))
        return "{" + ",".join(parts) + "}"
    raise ValueError("cannot convert %r to a Luau literal" % type(v))


def list_tools():
    out = []
    for d in TOOL_DIRS:
        p = os.path.join(SCRIPTS, d)
        if not os.path.isdir(p):
            continue
        for fn in sorted(os.listdir(p)):
            if not fn.endswith(".luau"):
                continue
            with open(os.path.join(p, fn), "r", encoding="utf-8") as f:
                first = f.readline().strip()
            m = re.match(r"^--!rld\s+([\w-]+)\s*:\s*(.*)$", first)
            if m:
                out.append((m.group(1), os.path.join(p, fn), m.group(2)))
    return out


def _read(path, seen=None):
    seen = seen or set()
    if path in seen:
        raise ValueError("recursive --#include of %s" % path)
    seen.add(path)
    with open(path, "r", encoding="utf-8") as f:
        src = f.read()
    out = []
    for line in src.splitlines():
        emb = re.match(r"^\s*--#embed\s+(\S+)\s+(\w+)\s*$", line)
        if emb:
            inc = os.path.normpath(os.path.join(os.path.dirname(path), emb.group(1)))
            if not os.path.exists(inc):
                raise FileNotFoundError("embed not found: %s (from %s)" % (inc, path))
            with open(inc, "r", encoding="utf-8") as f2:
                text = f2.read()
            eq = "="
            while ("]" + eq + "]") in text:
                eq += "="
            out.append("local %s = [%s[\n%s]%s]" % (emb.group(2), eq, text, eq))
            continue
        m = re.match(r"^\s*--#include\s+(\S+)\s*$", line)
        if m:
            inc = os.path.normpath(os.path.join(os.path.dirname(path), m.group(1)))
            if not os.path.exists(inc):
                raise FileNotFoundError("include not found: %s (from %s)" % (inc, path))
            out.append("-- begin %s" % m.group(1))
            out.append(_read(inc, seen))
            out.append("-- end %s" % m.group(1))
        else:
            out.append(line)
    return "\n".join(out)


def bundle(tool, cfg=None):
    tools = {n: p for (n, p, _) in list_tools()}
    if not tool or tool not in tools:
        raise ValueError("unknown Luau tool '%s'. Available: %s" % (tool, ", ".join(sorted(tools))))
    body = _read(tools[tool])
    # The tool body is registered in `shared` (VM memory, not the DataModel), so later calls in the same Studio
    # session can re-run it with a new config through the short `recall()` snippet instead of pasting it again.
    return ("-- roblox-level-design: %s (generated bundle; edit the source in scripts/, not this text)\n"
            "local __TOOLS = shared.__RLD_TOOLS or {}\nshared.__RLD_TOOLS = __TOOLS\n"
            "__TOOLS[\"%s\"] = function(__CFG)\n%s\nend\n"
            "return __TOOLS[\"%s\"](%s)\n") % (tool, tool, body, tool, lua_literal(cfg or {}))


def recall(tool, cfg=None):
    """Short snippet that re-runs a tool already loaded in this Studio session (e.g. for the next page)."""
    return ("local f = shared.__RLD_TOOLS and shared.__RLD_TOOLS[\"%s\"]\n"
            "if not f then error(\"RLD tool '%s' is not loaded in this Studio session: run its full bundle once first\") end\n"
            "return f(%s)\n") % (tool, tool, lua_literal(cfg or {}))


def compact_layout(layout_dict):
    """Layout JSON -> compact arrays for build_layout.luau (keeps bundles small)."""
    els = []
    for i, e in enumerate(layout_dict.get("elements", [])):
        rot = e.get("rot") or [0, e.get("yaw", 0), 0]
        els.append([e.get("id") or "e%d" % i, e.get("kind", "wall"), e.get("shape", "box"),
                    e["pos"][0], e["pos"][1], e["pos"][2], e["size"][0], e["size"][1], e["size"][2], rot[0], rot[1], rot[2],
                    {k: e[k] for k in ("layer", "group", "collide", "transparency", "material", "color", "tags", "attrs", "team", "prefab") if e.get(k) not in (None, [], {})}])
    return {"name": layout_dict.get("name", "Map"), "elements": els, "markers": layout_dict.get("markers", []),
            "track": layout_dict.get("track"), "meta": {k: v for k, v in (layout_dict.get("meta") or {}).items() if isinstance(v, (str, int, float, bool))}}


def build_chunks(layout_dict, cfg=None, size=150):
    """Returns a list of bundled build scripts; run them in order with execute_luau."""
    c = compact_layout(layout_dict)
    els = c["elements"]
    n = max(1, -(-len(els) // size))
    out = []
    for k in range(n):
        part = dict(c, elements=els[k * size:(k + 1) * size])
        if k > 0:
            part["markers"] = []
        conf = dict(cfg or {})
        conf.update({"layout": part, "chunk": k + 1, "chunks": n})
        out.append(bundle("build_layout", conf))
    return out


def _extract_json(text):
    text = text.strip()
    # tolerate wrappers: take the outermost {...}
    i, j = text.find("{"), text.rfind("}")
    if i < 0 or j < 0:
        raise ValueError("no JSON object found")
    raw = text[i:j + 1]
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        # the result may have been saved as a quoted, escaped string: unescape once and retry
        return json.loads(json.loads('"' + raw + '"'))


def ingest(paths):
    """Merge one or more saved tool outputs (full JSON or chunk pages) into the result document."""
    pages, docs = {}, []
    for p in paths:
        if not os.path.exists(p):
            raise ValueError("file not found: %s" % p)
        with open(p, "r", encoding="utf-8") as f:
            try:
                d = _extract_json(f.read())
            except (ValueError, json.JSONDecodeError) as e:
                raise ValueError("%s does not contain a tool result (%s)" % (p, e))
        if isinstance(d, dict) and d.get("rld") == "chunk":
            pages[int(d["page"])] = d
        else:
            docs.append(d)
    if pages:
        total = pages[min(pages)]["pages"]
        missing = [k for k in range(1, total + 1) if k not in pages]
        if missing:
            raise ValueError("missing chunk page(s) %s of %d: re-run the tool with page=<n>" % (missing, total))
        text = "".join(pages[k]["data"] for k in range(1, total + 1))
        try:
            docs.append(json.loads(text))
        except json.JSONDecodeError as e:
            raise ValueError("chunks did not reassemble into valid JSON (%s): were they produced by the same run/config?" % e)
    if not docs:
        raise ValueError("nothing to ingest")
    doc = docs[0]
    for extra in docs[1:]:
        for k, v in extra.items():
            if isinstance(v, list) and isinstance(doc.get(k), list):
                doc[k] += v
            elif k not in doc:
                doc[k] = v
    return doc


def verify_config(analysis, eye=4.5, chest=2.5):
    """Segments worth re-testing with real raycasts (analysis/verify_segments.luau)."""
    segs = []
    for k, L in enumerate((analysis.get("sightlines") or {}).get("longest", [])):
        segs.append(["sightline%d" % (k + 1), L["a"][0], L["a"][1] + eye, L["a"][2], L["b"][0], L["b"][1] + chest, L["b"][2], "sight"])
    for f in analysis.get("findings", []):
        ev = f.get("evidence", {})
        if f["type"] == "exposed_spawn" and ev.get("worst_threat_position") and f.get("pos"):
            w = ev["worst_threat_position"]
            segs.append([f.get("id", "spawn"), w[0], w[1] + eye, w[2], f["pos"][0], f["pos"][1] + chest, f["pos"][2], "sight"])
    for sid, pts in (analysis.get("_spawn_vis") or {}).items():
        sp = [p for p in (analysis.get("spawns") or {}).get("per_spawn", []) if p["id"] == sid]
        if sp:
            for p in pts[:6]:
                segs.append(["%s<-" % sid, p[0], p[1] + eye, p[2], sp[0]["pos"][0], sp[0]["pos"][1] + chest, sp[0]["pos"][2], "sight"])
    return {"segments": segs}


def debug_config(analysis, layers=("findings",), max_points=400):
    """Analysis JSON -> config for visualization/debug_draw.luau."""
    sev = {"critical": [255, 40, 40], "major": [255, 130, 20], "minor": [255, 210, 40], "info": [60, 140, 255]}
    pts, lines, labels = [], [], []
    if "findings" in layers:
        for f in analysis.get("findings", []):
            if f.get("pos"):
                pts.append([f["pos"][0], f["pos"][1] + 6, f["pos"][2], 3.0] + sev.get(f["severity"], [200, 200, 200]))
                labels.append([f["pos"][0], f["pos"][1] + 10, f["pos"][2], "%s %s" % (f.get("id", ""), f["type"])])
    if "sightlines" in layers:
        for L in (analysis.get("sightlines") or {}).get("longest", []):
            lines.append([L["a"][0], L["a"][1] + 4.5, L["a"][2], L["b"][0], L["b"][1] + 4.5, L["b"][2], 255, 40, 40])
    if "routes" in layers:
        for r in (analysis.get("traversal") or {}).get("routes", []):
            for a, b in zip(r, r[1:]):
                lines.append([a[0], a[1] + 1, a[2], b[0], b[1] + 1, b[2], 40, 120, 255])
    if "exposure" in layers and analysis.get("cells"):
        c = analysis["cells"]
        idx, vals = c["vis_index"], c["vis"]["exposure"]
        hi = max(vals) or 1.0
        step = max(1, len(idx) // max_points)
        for k in range(0, len(idx), step):
            i, t = idx[k], vals[k] / hi
            pts.append([c["all"]["x"][i], c["all"]["y"][i] + 0.3, c["all"]["z"][i], 1.6, int(255 * t), int(60 + 120 * (1 - t)), int(255 * (1 - t))])
    return {"points": pts[:max_points * 2], "lines": lines[:600], "labels": labels[:80]}


BOOTSTRAP = '''-- paste into execute_luau (Edit datamodel). Fetches the tool from the local bridge and posts the result back.
local Http = game:GetService("HttpService")
local src = Http:GetAsync("http://127.0.0.1:%d/tool/%s?" .. Http:UrlEncode(Http:JSONEncode(%s)))
local fn = assert(loadstring(src))
return fn()'''


def serve(outdir, port=0):
    """Localhost-only helper. Requires HttpService requests and loadstring to work in the MCP context: probe first."""
    import http.server
    import time
    import urllib.parse
    os.makedirs(outdir, exist_ok=True)
    seq = [0]

    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            print("bridge: " + fmt % args)

        def do_GET(self):
            u = urllib.parse.urlparse(self.path)
            if u.path.startswith("/tool/"):
                try:
                    cfg = json.loads(urllib.parse.unquote(u.query)) if u.query else {}
                    cfg["post_url"] = "http://127.0.0.1:%d/result/%s" % (self.server.server_address[1], u.path[6:])
                    body = bundle(u.path[6:], cfg).encode("utf-8")
                    self.send_response(200)
                except (ValueError, FileNotFoundError, json.JSONDecodeError) as e:
                    body = ('error("%s")' % str(e).replace('"', "'")).encode("utf-8")
                    self.send_response(404)
            elif u.path.startswith("/file/"):
                # pre-generated scripts (e.g. build chunks) placed in the bridge directory; .luau only, no sub-paths
                name = os.path.basename(u.path[6:])
                fp = os.path.join(outdir, name)
                if name.endswith(".luau") and os.path.exists(fp):
                    with open(fp, "rb") as fh:
                        body = fh.read()
                    self.send_response(200)
                else:
                    body = b'error("bridge: no such file")'
                    self.send_response(404)
            else:
                body = b"roblox-level-design bridge"
                self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            n = int(self.headers.get("Content-Length", "0"))
            data = self.rfile.read(n)
            name = re.sub(r"[^\w-]", "_", self.path.rsplit("/", 1)[-1]) or "result"
            seq[0] += 1          # several results can arrive within one second
            path = os.path.join(outdir, "%s-%s-%03d.json" % (name, time.strftime("%H%M%S"), seq[0]))
            with open(path, "wb") as f:
                f.write(data)
            print("bridge: saved %s (%d bytes)" % (path, n))
            body = json.dumps({"saved": path, "bytes": n}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    srv = http.server.HTTPServer(("127.0.0.1", port), H)
    port = srv.server_address[1]      # port 0 = let the OS pick a free one (fixed ports are often taken by other tools)
    print("bridge listening on http://127.0.0.1:%d (localhost only), saving results to %s" % (port, outdir), flush=True)
    print("Bootstrap for execute_luau, e.g. the export tool:\n" + BOOTSTRAP % (port, "export", "{root = \"Workspace\"}"), flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
