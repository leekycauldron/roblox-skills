"""Figures (SVG) and written reports (Markdown + single-file HTML) from analysis results."""
import html
import os

from .findings import METHODS
from .svg import MapSVG, layout_bounds, ramp_color, SEV_COL, TEAM_COL

CAVEAT = ("Geometric visibility is not weapon effectiveness or player behaviour. Travel times are kinematic estimates. "
          "Automated checks do not predict enjoyment: human multiplayer playtests remain required.")


def _cells(an, key, src="all", clamp=None, playable_only=True):
    c = an["cells"]
    a = c["all"]
    if src == "all":
        idx = range(len(a["x"]))
        vals = a[key]
    else:
        idx = c["sample_index"] if src == "sample" else c["vis_index"]
        vals = c[src][key]
    out = []
    for k, i in enumerate(idx):
        if playable_only and not a["playable"][i]:
            continue
        v = vals[k] if src != "all" else vals[i]
        if v is None:
            continue
        if clamp is not None:
            v = min(v, clamp)
        out.append((a["x"][i], a["z"][i], v))
    return out


def _base(layout, an, title, sub, faded=True):
    m = MapSVG(layout_bounds(layout, an), title=title, subtitle=sub)
    m.elements(layout, faded=faded)
    return m


def analysis_figures(layout, an, outdir):
    """Writes the standard figure set. Returns [(filename, caption)]."""
    os.makedirs(outdir, exist_ok=True)
    figs = []
    size = an["cells"]["size"]
    name = an["layout"]
    src = an["method"]["primary"]

    def done(m, fn, cap):
        m.note("Source: %s. %s" % (src, METHODS.get(src, "")))
        m.save(os.path.join(outdir, fn))
        figs.append((fn, cap))

    m = _base(layout, an, "%s - overview and findings" % name, "Top-down plan. Numbered circles are audit findings (see report).", faded=False)
    m.markers(layout)
    m.findings(an["findings"])
    done(m, "overview.svg", "Top-down plan with markers and numbered findings.")

    levels = an.get("levels") or []
    if len(levels) > 1:
        a = an["cells"]["all"]
        for k, ly in enumerate(levels):
            m = MapSVG(layout_bounds(layout, an), title="%s - floor level %d (y = %.1f)" % (name, k, ly),
                       subtitle="Geometry between y %.1f and %.1f; shaded cells are walkable on this level." % (ly - 1.5, ly + 9))
            m.elements(layout, y_range=(ly - 1.5, ly + 9.0), faded=True)
            pts = [(a["x"][i], a["z"][i], 1.0) for i in range(len(a["x"])) if a["level"][i] == k and a["playable"][i]]
            m.heat(pts, size, "viridis", 0, 2, "walkable on this level", opacity=0.45)
            m.legend.pop()
            m.legend.append(("swatch", ramp_color("viridis", 0.5), "walkable on this level"))
            m.markers(layout)
            done(m, "floor_%d.svg" % k, "Floor-level diagram, level %d." % k)

    m = _base(layout, an, "%s - exposure" % name, "Share of sampled positions that can see each position (visibility-graph degree).")
    st = an["cells"].get("vis_stride", 1) * an["cells"].get("sample_stride", 1)
    m.heat(_cells(an, "exposure", "vis"), size * max(1, an["cells"].get("sample_stride", 1)) * max(1.0, an["cells"].get("vis_stride", 1) ** 0.5),
           "magma", 0.0, None, "visible from share of map", fmt="%.2f")
    m.markers(layout, labels=False)
    m.findings([f for f in an["findings"] if f["type"] in ("exposed_area", "dominant_position", "exposed_spawn")])
    done(m, "exposure.svg", "Exposure heatmap (how much of the map can see each position).")

    m = _base(layout, an, "%s - sightline length" % name, "Mean unobstructed horizontal view distance at eye height (studs).")
    m.heat(_cells(an, "sight_mean", "sample"), size * an["cells"].get("sample_stride", 1), "viridis", 0.0, None, "mean view distance (studs)")
    for L in (an.get("sightlines") or {}).get("longest", [])[:6]:
        m.ray((L["a"][0], L["a"][2]), (L["b"][0], L["b"][2]), "#c92a2a", 2.0, "longest player-to-player sightlines")
    m.markers(layout, labels=False)
    done(m, "sightlines.svg", "Sightline heatmap with the longest sightlines drawn.")

    m = _base(layout, an, "%s - distance to cover" % name, "Walking distance from each position to the nearest sight-blocking cover (studs).")
    m.heat(_cells(an, "cover_distance", clamp=60.0), size, "rdylgn", 0.0, None, "distance to cover (studs, capped 60)", reverse=True)
    m.findings([f for f in an["findings"] if f["type"] == "exposed_crossing"])
    m.markers(layout, labels=False)
    done(m, "cover.svg", "Cover heatmap (green = cover close by, red = exposed).")

    m = _base(layout, an, "%s - passage width" % name, "Estimated free width of the space around each position (studs, +/- one cell). Narrow = red.")
    m.heat(_cells(an, "width", clamp=40.0), size, "rdylgn", 0.0, 40.0, "passage width (studs, capped 40)")
    m.findings([f for f in an["findings"] if f["type"] in ("chokepoint", "dead_end", "floor_gap")])
    m.markers(layout, labels=False)
    done(m, "width.svg", "Passage width heatmap with chokepoint and dead-end markers.")

    if an.get("traversal"):
        m = _base(layout, an, "%s - routes" % name, "Fastest and alternative routes between spawns and objectives; shading = how many routes use a cell.")
        m.heat([p for p in _cells(an, "route_usage") if p[2] > 0], size, "viridis", 0.0, None, "routes through cell")
        cols = ["#1971c2", "#e8590c", "#2f9e44", "#9c36b5", "#c2255c", "#0c8599"]
        for k, r in enumerate(an["traversal"]["routes"]):
            m.polyline([(p[0], p[2]) for p in r], cols[k % len(cols)], 1.8, None, "route" if k == 0 else None, 0.75)
        for row in an["traversal"]["rows"]:
            if row.get("fly_path"):
                m.polyline([(p[0], p[2]) for p in row["fly_path"]], "#c2255c", 1.6, "5 4", "flight path (%s)" % row["archetype"])
            if row.get("hop"):
                m.ray((row["hop"]["from"][0], row["hop"]["from"][2]), (row["hop"]["to"][0], row["hop"]["to"][2]), "#9c36b5", 2.2, "ability hop")
        c = an["traversal"].get("contact")
        if c:
            m.dot((c["pos"][0], c["pos"][2]), "#c92a2a", 7, "earliest team contact (%.1f s)" % c["seconds"])
        m.markers(layout)
        m.findings([f for f in an["findings"] if f["type"] in ("mobility_shortcut", "unequal_traversal", "unreachable_marker")])
        done(m, "routes.svg", "Traversal routes, route usage and first-contact point.")

    if an["cells"]["all"].get("spawn_time"):
        m = _base(layout, an, "%s - time from spawn" % name, "Seconds for the base archetype to reach each position from the nearest spawn.")
        m.heat(_cells(an, "spawn_time"), size, "viridis", 0.0, None, "seconds from nearest spawn", fmt="%.0f")
        a = an["cells"]["all"]
        dead = [(a["x"][i], a["z"][i]) for i in range(len(a["x"])) if not a["playable"][i]]
        for p in dead[::max(1, len(dead) // 600)]:
            m.dot(p, "#c92a2a", 1.6, "walkable but unreachable from spawns", 0.7)
        m.markers(layout)
        m.findings([f for f in an["findings"] if f["type"] in ("unreachable_marker", "inaccessible_region", "player_trap")])
        done(m, "access.svg", "Accessibility overlay: time from spawn and unreachable surfaces.")

    if an.get("graph"):
        m = _base(layout, an, "%s - connectivity graph" % name, "Rooms and corridors as nodes; loops = edges - nodes + components.")
        m.graph(an["graph"]["nodes"], an["graph"]["edges"])
        done(m, "graph.svg", "Connectivity graph of rooms and corridors.")

    if an.get("spawns"):
        m = _base(layout, an, "%s - spawn exposure" % name, "Lines from positions that can see each spawn (up to 60 per spawn).")
        for sp in an["spawns"]["per_spawn"]:
            col = TEAM_COL.get(str(sp.get("team")), "#495057")
            for p in an.get("_spawn_vis", {}).get(sp["id"], []):
                m.ray((sp["pos"][0], sp["pos"][2]), (p[0], p[2]), col, 0.7, "line of sight onto a spawn", 0.35)
        m.markers(layout, labels=False)
        m.findings([f for f in an["findings"] if f["type"].startswith("spawn") or f["type"] in ("exposed_spawn", "dynamic_spawn_unsafe")])
        done(m, "spawns.svg", "Spawn exposure rays.")
    return figs


def racing_figures(layout, rc, outdir):
    os.makedirs(outdir, exist_ok=True)
    figs = []
    m = MapSVG(layout_bounds(layout), title="%s - racing line and speed" % layout.name,
               subtitle="Estimated racing line coloured by speed (point-mass model). Dashed = centreline.")
    m.elements(layout, faded=True)
    cl = rc["centerline"] + ([rc["centerline"][0]] if rc["closed"] else [])
    m.polyline([(p[0], p[2]) for p in cl], "#868e96", 1.0, "4 4", "centreline")
    line, sp = rc["racing_line"], rc["speed"]
    vmax = max(sp) or 1.0
    vmin = min(sp)
    n = len(line)
    for i in range(n if rc["closed"] else n - 1):
        a, b = line[i], line[(i + 1) % n]
        m.ray((a[0], a[2]), (b[0], b[2]), ramp_color("viridis", (sp[i] - vmin) / max(vmax - vmin, 1e-6)), 3.2, opacity=1.0)
    m.legend.append(("ramp", "viridis", "speed (studs/s)", "%.0f" % vmin, "%.0f" % vmax, False))
    for k, c in enumerate(rc["corners"]):
        m.text(m.X(c["apex_pos"][0]) + 8, m.Y(c["apex_pos"][2]) - 6, "T%d %s r%.0f" % (k + 1, c["kind"], c["min_radius"]), size=10, halo=True)
    for z in rc["braking_zones"]:
        m.dot((z["pos"][0], z["pos"][2]), "#2f9e44" if z["overtaking"] else "#f08c00", 5,
              "braking zone with overtaking potential" if z["overtaking"] else "braking zone")
    for j in rc["jumps"]:
        for nm, case in j["cases"].items():
            if case:
                m.polyline([(p[0], p[2]) for p in case["path"]], "#c92a2a" if nm == "fast" else "#e8590c", 2.0, "3 3", "jump arc (%s)" % nm)
                m.dot((case["landing"][0], case["landing"][2]), "#c92a2a", 4, "landing point")
    m.markers(layout)
    m.findings(rc["findings"])
    m.note("Source: track-model. " + METHODS["track-model"] + " Calibrate the vehicle model and validate with timed laps in Play mode.")
    m.save(os.path.join(outdir, "track.svg"))
    figs.append(("track.svg", "Racing line, speed, corners, braking zones, jumps and findings."))
    for j in rc["jumps"]:
        fn = "jump_%s.svg" % j["id"]
        _jump_profile(j, os.path.join(outdir, fn))
        figs.append((fn, "Side profile of jump '%s' at slow and fast speeds." % j["id"]))
    return figs


def _jump_profile(j, path):
    """Elevation view: distance along the jump heading vs height."""
    paths = {k: c["path"] for k, c in j["cases"].items() if c}
    if not paths:
        return
    p0 = j["pos"]
    series = {k: [(((p[0] - p0[0]) ** 2 + (p[2] - p0[2]) ** 2) ** 0.5, p[1]) for p in pts] for k, pts in paths.items()}
    dmax = max(d for s in series.values() for d, _ in s) + 10
    ys = [y for s in series.values() for _, y in s]
    m = MapSVG((0, -max(ys) - 4, dmax, -min(ys) + 4), width_px=820, title="Jump '%s' - side profile" % j["id"],
               subtitle="Ballistic arcs at the slowest and fastest expected take-off speeds.", pad=6.0)
    m.axis = ("distance from take-off (studs) &#8594;", "height Y (studs) &#8594;")
    m.neg_y = True
    for k, s in series.items():
        m.polyline([(d, -y) for d, y in s], "#c92a2a" if k == "fast" else "#e8590c", 2.4, None, "%s: %s studs/s" % (k, j["speeds"][k]))
        m.dot((s[-1][0], -s[-1][1]), "#212529", 4, "touchdown")
    for pr in j["problems"][:4]:
        m.note(pr)
    m.save(path)


def plan_figures(layout, outdir, stem=None):
    """Design drawings without analysis: annotated top-down plan and two elevations."""
    from .svg import KIND_FILL
    os.makedirs(outdir, exist_ok=True)
    stem = stem or layout.name
    figs = []
    m = MapSVG(layout_bounds(layout), title="%s - plan" % layout.name, subtitle=layout.meta.get("rationale", "Top-down layout plan."))
    m.elements(layout)
    if layout.track and layout.track.get("centerline"):
        cl = layout.track["centerline"]
        m.polyline([(p[0], p[2]) for p in cl + ([cl[0]] if layout.track.get("closed", True) else [])], "#1971c2", 1.6, "5 4", "track centreline")
    m.markers(layout)
    for e in layout.elements:
        if e.kind in ("platform", "ramp") and e.top > 2:
            m.text(m.X(e.pos[0]), m.Y(e.pos[2]) + 3, "+%.0f" % e.top, size=9, fill="#1c7ed6", anchor="middle", halo=True)
    m.note("Blue +N labels are surface heights in studs. Dashed red outlines mark geometry without collision.")
    fn = "%s.plan.svg" % stem
    m.save(os.path.join(outdir, fn))
    figs.append((fn, "Annotated top-down plan."))
    els = [e for e in layout.elements if e.layer != "debug" and e.kind not in ("killzone", "trigger", "zone")]
    if els:
        y0, y1 = min(e.bottom for e in els), max(e.top for e in els)
        for axis, (lo, hi, lab) in (("x", (0, 3, "X")), ("z", (2, 5, "Z"))):
            a0, a1 = min(e.aabb[lo] for e in els), max(e.aabb[hi] for e in els)
            if (y1 - y0) < 0.02 * (a1 - a0):
                continue
            m = MapSVG((a0, -y1, a1, -y0), title="%s - elevation along %s" % (layout.name, lab),
                       subtitle="Side view (every element projected onto the %s-Y plane, nearest drawn last)." % lab, pad=max(6.0, (a1 - a0) * 0.03))
            m.axis = ("%s (studs) &#8594;" % lab, "height Y (studs) &#8594;")
            m.neg_y = True
            depth = 2 if axis == "x" else 0
            for e in sorted(els, key=lambda e: -e.pos[depth]):
                x0, x1 = e.aabb[lo], e.aabb[hi]
                fill = KIND_FILL.get(e.kind, "#868e96")
                if e.shape == "wedge":
                    # show the slope: high edge is local +Z
                    hz = e.to_world_dir((0.0, 0.0, 1.0))
                    comp = hz[0] if axis == "x" else hz[2]
                    if abs(comp) > 0.5:
                        hi_x, lo_x = (x1, x0) if comp > 0 else (x0, x1)
                        pts = [(lo_x, -e.bottom), (hi_x, -e.bottom), (hi_x, -e.top)]
                        m.body.append('<polygon points="%s" fill="%s" fill-opacity="0.55" stroke="#495057" stroke-width="0.5"/>'
                                      % (" ".join("%.1f,%.1f" % (m.X(px), m.Y(py)) for px, py in pts), fill))
                        continue
                m.body.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="%s" fill-opacity="0.45" stroke="#495057" stroke-width="0.4"/>'
                              % (m.X(x0), m.Y(-e.top), (x1 - x0) * m.s, max(0.8, (e.top - e.bottom) * m.s), fill))
            for mk in layout.markers:
                m.dot((mk["pos"][0 if axis == "x" else 2], -mk["pos"][1]), TEAM_COL.get(str(mk.get("team")), "#f08c00") if mk.get("kind") == "spawn" else "#f08c00", 3.5,
                      "spawn" if mk.get("kind") == "spawn" else "marker")
            fn = "%s.elevation_%s.svg" % (stem, axis)
            m.save(os.path.join(outdir, fn))
            figs.append((fn, "Elevation along %s." % lab))
    return figs


def heat_figure(layout, pts, cell, path, title, sub, label, ramp="magma", analysis=None, fmt="%.0f"):
    m = MapSVG(layout_bounds(layout, analysis) if layout else _pts_bounds(pts), title=title, subtitle=sub)
    if layout:
        m.elements(layout, faded=True)
    m.heat(pts, cell, ramp, 0.0, None, label, fmt=fmt)
    if layout:
        m.markers(layout, labels=False)
    m.save(path)
    return path


def _pts_bounds(pts):
    xs, zs = [p[0] for p in pts] or [0], [p[1] for p in pts] or [0]
    return (min(xs), min(zs), max(xs), max(zs))


def compare_figures(layout_a, layout_b, cmp, outdir):
    os.makedirs(outdir, exist_ok=True)
    res = cmp["findings"]["resolved"]
    new = cmp["findings"]["new"]
    out = []
    for tag, lay, fs, col, lab in (("before", layout_a, res, "#2f9e44", "resolved by the change"), ("after", layout_b, new, "#c92a2a", "new after the change")):
        if lay is None:
            continue
        m = MapSVG(layout_bounds(lay), width_px=760, title="%s: %s" % (tag.upper(), lay.name), subtitle="Findings %s are highlighted." % lab)
        m.elements(lay, faded=False)
        m.markers(lay, labels=False)
        for f in fs:
            if f.get("pos"):
                m.dot((f["pos"][0], f["pos"][2]), col, 9, lab, 0.9)
                m.text(m.X(f["pos"][0]) + 11, m.Y(f["pos"][2]) + 4, f["type"], size=10, halo=True)
        fn = "compare_%s.svg" % tag
        m.save(os.path.join(outdir, fn))
        out.append((fn, "%s plan; findings %s." % (tag.capitalize(), lab)))
    return out


# ---------------------------------------------------------------------------------------------
def findings_table(fs):
    L = ["| ID | Severity | Type | Position (x, y, z) | Finding | Method |", "|---|---|---|---|---|---|"]
    for f in fs:
        L.append("| %s | %s | %s | %s | %s | %s |" % (f.get("id", ""), f["severity"], f["type"],
                                                    "-" if not f["pos"] else ", ".join("%g" % v for v in f["pos"]), f["title"].replace("|", "/"), f["method"]))
    return L


def analysis_markdown(an, figs=None, score=None, extra=None):
    L = ["# Map audit: %s" % an["layout"], ""]
    s = an.get("summary", {}).get("findings_by_severity", {})
    L.append("**%d findings** (%s). Profile: %s (%s), %s players max. Geometry source: `%s`." % (
        len(an["findings"]), ", ".join("%d %s" % (s[k], k) for k in ("critical", "major", "minor", "info") if k in s) or "none",
        an["profile"]["name"], an["profile"]["genre"], an["profile"]["players"]["max"], an["method"]["primary"]))
    L += ["", "> %s" % CAVEAT, ""]
    for n in an.get("notes", []):
        L += ["> NOTE: %s" % n, ""]
    if score:
        L.append("## Score")
        if score["overall"] is not None:
            L.append("**%.0f / 100** (heuristic; %s; range if unscored categories were 0 or 100: %s-%s)." % (
                score["overall"], score["overall_basis"], score["overall_range_if_unscored_extreme"][0], score["overall_range_if_unscored_extreme"][1]))
        else:
            L.append("**No overall score** - %s." % score["overall_basis"])
        L += ["", "| Category | Weight | Score | Evidence |", "|---|---|---|---|"]
        for c in score["categories"]:
            L.append("| %s | %g | %s | %s |" % (c["label"], c["weight"], "-" if c["score"] is None else "%.0f" % c["score"],
                                               c.get("missing") or ("%s, %d/%d metrics" % (c["evidence"], sum(1 for m in c["metrics"] if m["score"] is not None), len(c["metrics"])))))
        L += ["", "_%s_" % score["disclaimer"], ""]
    L.append("## Findings")
    if an["findings"]:
        L += findings_table(an["findings"])
        L.append("")
        for f in an["findings"]:
            L.append("### %s - %s (%s)" % (f.get("id", ""), f["title"], f["severity"]))
            if f["pos"]:
                L.append("- Position: `%s`%s" % (", ".join("%g" % v for v in f["pos"]), "" if f.get("level") is None else " (floor level %s)" % f["level"]))
            ev = {k: v for k, v in f["evidence"].items() if not isinstance(v, (list, dict)) or len(str(v)) < 160}
            L.append("- Evidence: %s" % ("; ".join("%s = %s" % (k, v) for k, v in ev.items()) or "-"))
            L.append("- Method: %s (confidence %s)" % (f["method"], f["confidence"]))
            if f.get("recommendation"):
                L.append("- Recommended fix: %s" % f["recommendation"])
            if f.get("false_positive_check"):
                L.append("- False-positive check: %s" % f["false_positive_check"])
            L.append("")
    else:
        L += ["No findings at the configured thresholds.", ""]
    if an.get("traversal"):
        L += ["## Travel times (estimates)", "", "| From | To | Archetype | Seconds | Via | Alternatives (s) |", "|---|---|---|---|---|---|"]
        for r in an["traversal"]["rows"]:
            L.append("| %s | %s | %s | %s | %s | %s |" % (r["from"], r["to"], r["archetype"], "unreachable" if r["seconds"] is None else r["seconds"], r["via"],
                                                        ", ".join(str(x) for x in r.get("alt_route_seconds", [])) or "-"))
        c = an["traversal"].get("contact")
        if c:
            L += ["", "Earliest possible team contact: **%.1f s** at `%s`." % (c["seconds"], c["pos"])]
        L.append("")
    if an.get("spawns"):
        L += ["## Spawns", "", "| Spawn | Team | Seen from (share) | Enemy LOS in (s) | Enemy reach (s) | Exits | Elevated overlooks |", "|---|---|---|---|---|---|---|"]
        for p in an["spawns"]["per_spawn"]:
            L.append("| %s | %s | %s | %s | %s | %s | %s |" % (p["id"], p.get("team"), p.get("visible_from_share"), p.get("enemy_time_to_line_of_sight"),
                                                              p.get("enemy_time_to_spawn"), p.get("exits"), p.get("elevated_overlooks")))
        sim = an["spawns"].get("simulation")
        if sim:
            L += ["", "Dynamic-spawn simulation: a safe spawn existed in **%.0f%%** of %d random placements of %d enemies (%s, seed %d)." % (
                sim["p_any_safe"] * 100, sim["trials"], sim["enemies"], sim["placement"], sim["seed"])]
        L.append("")
    L += ["## Metrics", "", "| Metric | Value |", "|---|---|"]
    for k in sorted(an["metrics"]):
        L.append("| %s | %s |" % (k, an["metrics"][k]))
    L.append("")
    if figs:
        L += ["## Figures", ""] + ["- [%s](%s) - %s" % (fn, fn, cap) for fn, cap in figs] + [""]
    L += ["## Method and assumptions", "",
          "- Nav grid: %s cells of %s studs; %s playable (%s); %d floor level(s) at y = %s." % (
              an["nav"]["cells"], an["nav"]["cell_size"], an["nav"].get("playable_cells"), an["nav"].get("playable_basis"), len(an.get("levels", [])), an.get("levels")),
          "- Sampling: %d fan samples, %d visibility-graph samples, quality `%s`. Run time %s s." % (
              an["nav"]["samples"], an["nav"]["vis_samples"], an["quality"], sum(an["timing_seconds"].values())),
          "- %d of %d elements are approximated by their bounding box (meshes, unions, cylinders, spheres)." % (an["method"]["approximated_elements"], an["method"]["elements"])]
    if an.get("assumptions"):
        L.append("- Assumed (not measured) profile values: " + ", ".join("`%s`" % a["field"] for a in an["assumptions"][:24]) + ".")
    L += ["- Result fingerprint: `%s` (identical inputs reproduce it)." % an["fingerprint"], ""]
    if extra:
        L += extra
    return "\n".join(L) + "\n"


def to_html(md_text, figs, outdir, title="Map audit"):
    """Small Markdown subset -> single HTML file with the SVG figures inlined."""
    out, in_table, in_list = [], False, False

    def inline(s):
        s = html.escape(s)
        import re
        s = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)
        s = re.sub(r"`(.+?)`", r"<code>\1</code>", s)
        s = re.sub(r"\[(.+?)\]\((.+?)\)", r'<a href="\2">\1</a>', s)
        return s

    for line in md_text.splitlines():
        if line.startswith("|"):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if all(set(c) <= set("-: ") for c in cells):
                continue
            if not in_table:
                out.append("<table>")
                in_table = True
                out.append("<tr>" + "".join("<th>%s</th>" % inline(c) for c in cells) + "</tr>")
            else:
                out.append("<tr>" + "".join("<td>%s</td>" % inline(c) for c in cells) + "</tr>")
            continue
        if in_table:
            out.append("</table>")
            in_table = False
        if line.startswith("- "):
            if not in_list:
                out.append("<ul>")
                in_list = True
            out.append("<li>%s</li>" % inline(line[2:]))
            continue
        if in_list:
            out.append("</ul>")
            in_list = False
        if line.startswith("### "):
            out.append("<h3>%s</h3>" % inline(line[4:]))
        elif line.startswith("## "):
            out.append("<h2>%s</h2>" % inline(line[3:]))
        elif line.startswith("# "):
            out.append("<h1>%s</h1>" % inline(line[2:]))
        elif line.startswith("> "):
            out.append("<blockquote>%s</blockquote>" % inline(line[2:]))
        elif line.strip():
            out.append("<p>%s</p>" % inline(line))
    if in_table:
        out.append("</table>")
    if in_list:
        out.append("</ul>")
    for fn, cap in figs or []:
        p = os.path.join(outdir, fn)
        if os.path.exists(p):
            with open(p, "r", encoding="utf-8") as f:
                out.append('<figure id="%s">%s<figcaption>%s</figcaption></figure>' % (html.escape(fn), f.read(), html.escape(cap)))
    css = ("body{font:15px/1.5 Segoe UI,Helvetica,Arial,sans-serif;color:#212529;max-width:1320px;margin:24px auto;padding:0 16px}"
           "table{border-collapse:collapse;margin:10px 0;font-size:13px}th,td{border:1px solid #dee2e6;padding:4px 8px;text-align:left;vertical-align:top}"
           "th{background:#f1f3f5}code{background:#f1f3f5;padding:1px 4px;border-radius:3px}blockquote{border-left:4px solid #f08c00;margin:8px 0;padding:4px 12px;background:#fff9db}"
           "figure{margin:28px 0;overflow-x:auto}figure svg{max-width:100%;height:auto}figcaption{font-size:13px;color:#495057}h3{margin-bottom:2px}")
    doc = "<!doctype html><html><head><meta charset='utf-8'><meta name='viewport' content='width=device-width, initial-scale=1'><title>%s</title><style>%s</style></head><body>%s</body></html>" % (
        html.escape(title), css, "\n".join(out))
    path = os.path.join(outdir, "report.html")
    with open(path, "w", encoding="utf-8") as f:
        f.write(doc)
    return path


def simple_markdown(title, intro, findings, metrics, figs=None, tables=None, notes=None):
    L = ["# %s" % title, "", intro, ""]
    L.append("## Findings")
    L += (findings_table(findings) if findings else ["No findings at the configured thresholds."]) + [""]
    for f in findings:
        L.append("- **%s**: %s Fix: %s%s" % (f["type"], f["title"], f.get("recommendation") or "-",
                                             (" False-positive check: " + f["false_positive_check"]) if f.get("false_positive_check") else ""))
    L.append("")
    for (ttl, header, rows) in tables or []:
        L += ["## %s" % ttl, "", "| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
        L += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows] + [""]
    L += ["## Metrics", "", "| Metric | Value |", "|---|---|"] + ["| %s | %s |" % (k, metrics[k]) for k in sorted(metrics)] + [""]
    if figs:
        L += ["## Figures", ""] + ["- [%s](%s) - %s" % (fn, fn, cap) for fn, cap in figs] + [""]
    for n in notes or []:
        L.append("> %s" % n)
    return "\n".join(L) + "\n"
