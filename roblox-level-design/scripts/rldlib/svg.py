"""Dependency-free SVG map diagrams: top-down plans, heatmaps, rays, routes, graphs.

Convention: X to the right, Z downward (the Studio top view looking down -Y with -Z at the top).
Every figure carries a title, a coordinate grid in studs, a scale bar and a legend.
"""
import math
from xml.sax.saxutils import escape

VIRIDIS = [(68, 1, 84), (59, 82, 139), (33, 145, 140), (94, 201, 98), (253, 231, 37)]
MAGMA = [(0, 0, 4), (81, 18, 124), (183, 55, 121), (252, 137, 97), (252, 253, 191)]
RDYLGN = [(165, 0, 38), (244, 109, 67), (255, 255, 191), (102, 189, 99), (0, 104, 55)]
RAMPS = {"viridis": VIRIDIS, "magma": MAGMA, "rdylgn": RDYLGN}

KIND_FILL = {
    "floor": "#e9ecef", "road": "#d3d7dc", "platform": "#cfd8e3", "wall": "#495057", "boundary_wall": "#212529",
    "boundary": "#adb5bd", "building": "#5c677d", "cover": "#b08968", "prop": "#c9ada7", "ramp": "#a5b4c4",
    "stairs": "#a5b4c4", "killzone": "#e03131", "trigger": "#74c0fc", "water": "#a5d8ff", "terrain": "#d8e2c4",
}
TEAM_COL = {"A": "#1971c2", "B": "#e8590c", "C": "#2f9e44", "D": "#9c36b5", "None": "#495057", "neutral": "#f08c00"}
SEV_COL = {"critical": "#c92a2a", "major": "#e8590c", "minor": "#f59f00", "info": "#1c7ed6"}


def ramp_color(name, t):
    stops = RAMPS.get(name, VIRIDIS)
    t = 0.0 if t != t else max(0.0, min(1.0, t))
    f = t * (len(stops) - 1)
    i = min(int(f), len(stops) - 2)
    u = f - i
    a, b = stops[i], stops[i + 1]
    return "#%02x%02x%02x" % tuple(int(round(a[k] + (b[k] - a[k]) * u)) for k in range(3))


def nice_step(span, target=8):
    raw = span / float(target)
    mag = 10 ** math.floor(math.log10(max(raw, 1e-9)))
    for m in (1, 2, 5, 10):
        if raw <= m * mag:
            return m * mag
    return 10 * mag


class MapSVG:
    def __init__(self, bounds, width_px=1000, title="", subtitle="", pad=24.0):
        x0, z0, x1, z1 = bounds
        self.x0, self.z0, self.x1, self.z1 = x0 - pad, z0 - pad, x1 + pad, z1 + pad
        self.mw = float(width_px)
        self.s = self.mw / (self.x1 - self.x0)
        self.mh = (self.z1 - self.z0) * self.s
        self.left, self.top, self.right = 54, 64, 250
        self.title, self.subtitle = title, subtitle
        self.body, self.legend = [], []
        self.notes = []
        self.axis = ("X (studs) &#8594;", "&#8592; Z (studs)")
        self.neg_y = False   # elevation views plot -height so that up is up; labels show the true value

    def X(self, x):
        return self.left + (x - self.x0) * self.s

    def Y(self, z):
        return self.top + (z - self.z0) * self.s

    # -- content -------------------------------------------------------------------------------
    def elements(self, layout, y_range=None, faded=False):
        els = [e for e in layout.elements if e.layer != "debug"]
        els.sort(key=lambda e: (e.top, e.size[1]))
        used = set()
        for e in els:
            if y_range and (e.top < y_range[0] or e.bottom > y_range[1]):
                continue
            if e.kind in ("trigger", "zone"):
                continue
            fill = KIND_FILL.get(e.kind, "#868e96")
            pts = " ".join("%.1f,%.1f" % (self.X(x), self.Y(z)) for (x, z) in e.footprint())
            op = 0.35 if (faded or e.transparency >= 0.5) else 1.0
            extra = ""
            if not e.collide and e.kind not in ("killzone",):
                extra = ' stroke="#c92a2a" stroke-dasharray="4 3" stroke-width="1.2"'
            elif e.kind in ("wall", "boundary_wall", "building"):
                extra = ' stroke="#212529" stroke-width="0.6"'
            else:
                extra = ' stroke="#868e96" stroke-width="0.4"'
            self.body.append('<polygon points="%s" fill="%s" fill-opacity="%.2f"%s/>' % (pts, fill, op, extra))
            used.add(e.kind)
        for k in sorted(used):
            self.legend.append(("swatch", KIND_FILL.get(k, "#868e96"), k.replace("_", " ")))

    def heat(self, pts, cell, ramp="viridis", vmin=None, vmax=None, label="", opacity=0.82, fmt="%.0f", reverse=False):
        vals = [p[2] for p in pts if p[2] is not None]
        if not vals:
            return
        lo = min(vals) if vmin is None else vmin
        hi = max(vals) if vmax is None else vmax
        if hi - lo < 1e-9:
            hi = lo + 1.0
        w = cell * self.s
        out = ['<g fill-opacity="%.2f" shape-rendering="crispEdges">' % opacity]
        for (x, z, v) in pts:
            if v is None:
                continue
            t = (v - lo) / (hi - lo)
            if reverse:
                t = 1.0 - t
            out.append('<rect x="%.1f" y="%.1f" width="%.2f" height="%.2f" fill="%s"/>'
                       % (self.X(x - cell / 2.0), self.Y(z - cell / 2.0), w + 0.3, w + 0.3, ramp_color(ramp, t)))
        out.append("</g>")
        self.body.append("".join(out))
        self.legend.append(("ramp", ramp, label, fmt % lo, fmt % hi, reverse))

    def markers(self, layout, labels=True):
        seen = set()
        for m in layout.markers:
            k = m.get("kind")
            x, y = self.X(m["pos"][0]), self.Y(m["pos"][2])
            col = TEAM_COL.get(str(m.get("team")), "#495057")
            if k == "spawn":
                self.body.append('<polygon points="%.1f,%.1f %.1f,%.1f %.1f,%.1f" fill="%s" stroke="#fff" stroke-width="1"/>'
                                 % (x, y - 7, x - 6, y + 5, x + 6, y + 5, col))
                key = ("spawn", col, "spawn (team %s)" % m.get("team") if m.get("team") else "spawn")
            elif k == "objective":
                self.body.append('<rect x="%.1f" y="%.1f" width="11" height="11" transform="rotate(45 %.1f %.1f)" fill="#f08c00" stroke="#fff" stroke-width="1"/>'
                                 % (x - 5.5, y - 5.5, x, y))
                key = ("diamond", "#f08c00", "objective")
            elif k == "checkpoint":
                self.body.append('<rect x="%.1f" y="%.1f" width="9" height="9" fill="#2f9e44" stroke="#fff" stroke-width="1"/>' % (x - 4.5, y - 4.5))
                key = ("square", "#2f9e44", "checkpoint")
            else:
                self.body.append('<circle cx="%.1f" cy="%.1f" r="4.5" fill="#9c36b5" stroke="#fff" stroke-width="1"/>' % (x, y))
                key = ("dot", "#9c36b5", k or "marker")
            if labels and k != "spawn":
                self.text(x + 8, y + 4, str(m.get("id", "")), size=10, fill="#343a40", halo=True)
            if key not in seen:
                seen.add(key)
                self.legend.append(key)

    def findings(self, fs, max_n=40):
        shown = [f for f in fs if f.get("pos")][:max_n]
        for f in shown:
            x, y = self.X(f["pos"][0]), self.Y(f["pos"][2])
            col = SEV_COL.get(f["severity"], "#495057")
            self.body.append('<circle cx="%.1f" cy="%.1f" r="9" fill="%s" fill-opacity="0.92" stroke="#fff" stroke-width="1.5"/>' % (x, y, col))
            self.text(x, y + 3.5, f.get("id", "?")[1:], size=9, fill="#fff", anchor="middle", bold=True)
        for sev in ("critical", "major", "minor", "info"):
            if any(f["severity"] == sev for f in shown):
                self.legend.append(("dot", SEV_COL[sev], "%s finding (number = id)" % sev))

    def polyline(self, pts, color="#1971c2", width=2.0, dash=None, label=None, opacity=0.9):
        if len(pts) < 2:
            return
        d = " ".join("%.1f,%.1f" % (self.X(p[0]), self.Y(p[-1])) for p in pts)
        self.body.append('<polyline points="%s" fill="none" stroke="%s" stroke-width="%.1f" stroke-opacity="%.2f" stroke-linejoin="round"%s/>'
                         % (d, color, width, opacity, ' stroke-dasharray="%s"' % dash if dash else ""))
        if label:
            self.legend.append(("line", color, label))

    def ray(self, a, b, color="#c92a2a", width=1.6, label=None, opacity=0.85):
        self.body.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="%s" stroke-width="%.1f" stroke-opacity="%.2f"/>'
                         % (self.X(a[0]), self.Y(a[-1]), self.X(b[0]), self.Y(b[-1]), color, width, opacity))
        if label and ("line", color, label) not in self.legend:
            self.legend.append(("line", color, label))

    def dot(self, p, color="#212529", r=3.0, label=None, opacity=0.9):
        self.body.append('<circle cx="%.1f" cy="%.1f" r="%.1f" fill="%s" fill-opacity="%.2f"/>' % (self.X(p[0]), self.Y(p[-1]), r, color, opacity))
        if label and ("dot", color, label) not in self.legend:
            self.legend.append(("dot", color, label))

    def graph(self, nodes, edges):
        by = {n["id"]: n for n in nodes}
        for e in edges:
            a, b = by[e["a"]]["centroid"], by[e["b"]]["centroid"]
            self.ray((a[0], a[2]), (b[0], b[2]), "#e03131" if e.get("one_way") else "#343a40", 1.8)
        for n in nodes:
            c = n["centroid"]
            r = max(5.0, min(18.0, math.sqrt(n["area"]) * self.s * 0.12))
            col = "#f08c00" if n["type"] == "corridor" else "#1971c2"
            self.body.append('<circle cx="%.1f" cy="%.1f" r="%.1f" fill="%s" fill-opacity="0.85" stroke="#fff" stroke-width="1.2"/>'
                             % (self.X(c[0]), self.Y(c[2]), r, col))
            self.text(self.X(c[0]), self.Y(c[2]) + 3, str(n["id"]), size=9, fill="#fff", anchor="middle", bold=True)
        self.legend += [("dot", "#1971c2", "room / open space (size ~ area)"), ("dot", "#f08c00", "corridor"),
                        ("line", "#343a40", "connection"), ("line", "#e03131", "one-way connection")]

    def text(self, x, y, s, size=11, fill="#212529", anchor="start", bold=False, halo=False):
        st = ' paint-order="stroke" stroke="#fff" stroke-width="3"' if halo else ""
        self.body.append('<text x="%.1f" y="%.1f" font-size="%d" fill="%s" text-anchor="%s"%s%s>%s</text>'
                         % (x, y, size, fill, anchor, ' font-weight="700"' if bold else "", st, escape(str(s))))

    def note(self, s):
        self.notes.append(s)

    # -- chrome --------------------------------------------------------------------------------
    def _grid(self):
        out = []
        step = nice_step(self.x1 - self.x0)
        gx = math.ceil(self.x0 / step) * step
        while gx <= self.x1:
            px = self.X(gx)
            out.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#ced4da" stroke-width="0.5"/>' % (px, self.top, px, self.top + self.mh))
            out.append('<text x="%.1f" y="%.1f" font-size="10" fill="#868e96" text-anchor="middle">%g</text>' % (px, self.top - 6, gx))
            gx += step
        gz = math.ceil(self.z0 / step) * step
        while gz <= self.z1:
            py = self.Y(gz)
            out.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#ced4da" stroke-width="0.5"/>' % (self.left, py, self.left + self.mw, py))
            out.append('<text x="%.1f" y="%.1f" font-size="10" fill="#868e96" text-anchor="end">%g</text>' % (self.left - 6, py + 3, -gz if self.neg_y else gz))
            gz += step
        out.append('<text x="%.1f" y="%.1f" font-size="10" fill="#868e96" text-anchor="end">%s</text>' % (self.left + self.mw, self.top - 20, self.axis[0]))
        out.append('<text x="%.1f" y="%.1f" font-size="10" fill="#868e96" transform="rotate(-90 14 %.1f)" text-anchor="end">%s</text>'
                   % (14, self.top, self.top, self.axis[1]))
        return out, step

    def _legend(self, step):
        x = self.left + self.mw + 18
        y = self.top + 4
        out = ['<text x="%.1f" y="%.1f" font-size="12" font-weight="700" fill="#212529">Legend</text>' % (x, y)]
        y += 16
        seen = set()
        for item in self.legend:
            if item in seen:
                continue
            seen.add(item)
            kind = item[0]
            if kind == "ramp":
                _, ramp, label, lo, hi, rev = item
                out.append('<text x="%.1f" y="%.1f" font-size="10.5" fill="#212529">%s</text>' % (x, y + 4, escape(label)))
                y += 10
                for k in range(40):
                    t = k / 39.0
                    out.append('<rect x="%.1f" y="%.1f" width="5" height="10" fill="%s"/>' % (x + k * 5, y, ramp_color(ramp, 1 - t if rev else t)))
                out.append('<text x="%.1f" y="%.1f" font-size="10" fill="#495057">%s</text>' % (x, y + 22, escape(lo)))
                out.append('<text x="%.1f" y="%.1f" font-size="10" fill="#495057" text-anchor="end">%s</text>' % (x + 200, y + 22, escape(hi)))
                y += 36
                continue
            col, label = item[1], item[2]
            if kind == "swatch":
                out.append('<rect x="%.1f" y="%.1f" width="14" height="10" fill="%s" stroke="#868e96" stroke-width="0.5"/>' % (x, y - 5, col))
            elif kind == "line":
                out.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="%s" stroke-width="2.5"/>' % (x, y, x + 14, y, col))
            elif kind == "spawn":
                out.append('<polygon points="%.1f,%.1f %.1f,%.1f %.1f,%.1f" fill="%s"/>' % (x + 7, y - 6, x + 1, y + 5, x + 13, y + 5, col))
            elif kind == "diamond":
                out.append('<rect x="%.1f" y="%.1f" width="9" height="9" transform="rotate(45 %.1f %.1f)" fill="%s"/>' % (x + 2.5, y - 4.5, x + 7, y, col))
            elif kind == "square":
                out.append('<rect x="%.1f" y="%.1f" width="9" height="9" fill="%s"/>' % (x + 2.5, y - 4.5, col))
            else:
                out.append('<circle cx="%.1f" cy="%.1f" r="5" fill="%s"/>' % (x + 7, y, col))
            out.append('<text x="%.1f" y="%.1f" font-size="10.5" fill="#212529">%s</text>' % (x + 22, y + 4, escape(label)))
            y += 17
        # scale bar
        bar = step
        y += 10
        out.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#212529" stroke-width="3"/>' % (x, y, x + bar * self.s, y))
        out.append('<text x="%.1f" y="%.1f" font-size="10.5" fill="#212529">%g studs (%.0f m)</text>' % (x, y + 15, bar, bar * 0.28))
        return out, y + 30

    def render(self):
        grid, step = self._grid()
        leg, leg_h = self._legend(step)
        foot = self.top + self.mh + 22
        note_lines = []
        for n in self.notes:
            note_lines += _wrap(n, int((self.mw + self.right) / 6.1))
        H = max(foot + 15 * len(note_lines) + 10, leg_h + 10)
        W = self.left + self.mw + self.right
        out = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d" width="%d" height="%d" font-family="Segoe UI, Helvetica, Arial, sans-serif">'
               % (W, H, W, H),
               '<rect width="100%" height="100%" fill="#ffffff"/>',
               '<text x="%d" y="24" font-size="17" font-weight="700" fill="#212529">%s</text>' % (self.left, escape(self.title)),
               '<text x="%d" y="42" font-size="11.5" fill="#495057">%s</text>' % (self.left, escape(self.subtitle)),
               '<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="#f8f9fa" stroke="#adb5bd"/>' % (self.left, self.top, self.mw, self.mh),
               '<clipPath id="c"><rect x="%.1f" y="%.1f" width="%.1f" height="%.1f"/></clipPath>' % (self.left, self.top, self.mw, self.mh)]
        out += grid
        out.append('<g clip-path="url(#c)">')
        out += self.body
        out.append("</g>")
        out += leg
        for k, line in enumerate(note_lines):
            out.append('<text x="%d" y="%.1f" font-size="10.5" fill="#495057">%s</text>' % (self.left, foot + k * 15, escape(line)))
        out.append("</svg>")
        return "\n".join(out)

    def save(self, path):
        import os
        os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(self.render())
        return path


def _wrap(s, width):
    words, lines, cur = s.split(), [], ""
    for w in words:
        if len(cur) + len(w) + 1 > width:
            lines.append(cur)
            cur = w
        else:
            cur = (cur + " " + w).strip()
    if cur:
        lines.append(cur)
    return lines


def layout_bounds(layout, analysis=None):
    xs, zs = [], []
    for e in layout.elements:
        if e.layer == "debug":
            continue
        xs += [e.aabb[0], e.aabb[3]]
        zs += [e.aabb[2], e.aabb[5]]
    for m in layout.markers:
        xs.append(m["pos"][0])
        zs.append(m["pos"][2])
    if layout.track:
        for p in layout.track.get("centerline", []):
            xs.append(p[0])
            zs.append(p[2])
    if analysis and analysis.get("cells"):
        xs += analysis["cells"]["all"]["x"]
        zs += analysis["cells"]["all"]["z"]
    if not xs:
        return (-50, -50, 50, 50)
    return (min(xs), min(zs), max(xs), max(zs))
