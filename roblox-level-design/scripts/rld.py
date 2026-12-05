#!/usr/bin/env python3
"""roblox-level-design command line. Standard library only (Pillow optional for `contrast`).

    python scripts/rld.py <command> --help

Exit codes: 0 ok, 1 findings at or above --fail-on, 2 bad input.
"""
import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rldlib import analyze as A  # noqa: E402
from rldlib import compare as C, layoutgen, obby, perf, racing, report, scoring, telemetry  # noqa: E402
from rldlib.model import Layout, load_profile, load_json, save_json, ProfileError  # noqa: E402
from rldlib.nav import build_nav  # noqa: E402

SKILL_ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))


class InputError(Exception):
    pass


def _layout(path):
    if not os.path.exists(path):
        raise InputError("file not found: %s" % path)
    try:
        return Layout.load(path)
    except (ValueError, KeyError, json.JSONDecodeError) as e:
        raise InputError("cannot read layout %s: %s" % (path, e))


def _profile(path):
    try:
        return load_profile(path)
    except ProfileError as e:
        raise InputError(str(e))


def _json(path):
    if not os.path.exists(path):
        raise InputError("file not found: %s" % path)
    try:
        return load_json(path)
    except json.JSONDecodeError as e:
        raise InputError("%s is not valid JSON: %s" % (path, e))


def _fail(findings, level):
    order = ["info", "minor", "major", "critical"]
    if not level or level == "never":
        return 0
    return 1 if any(order.index(f["severity"]) >= order.index(level) for f in findings) else 0


def _say(*a):
    print(*a)


def _kv(pairs):
    out = {}
    for p in pairs or []:
        if "=" not in p:
            raise InputError("expected key=value, got '%s'" % p)
        k, v = p.split("=", 1)
        try:
            out[k] = json.loads(v)
        except json.JSONDecodeError:
            out[k] = v
    return out


# ---------------------------------------------------------------------------------------------
def cmd_profile_init(a):
    src = os.path.join(SKILL_ROOT, "templates", "game-profile.template.json")
    doc = _json(src)
    doc["genre"] = a.genre
    save_json(doc, a.out)
    _say("wrote %s - replace every \"source\": \"assumed\" value with measured or user-confirmed ones" % a.out)


def cmd_profile_check(a):
    p = _profile(a.profile)
    prov = p["provenance"]
    by = {}
    for k, v in prov.items():
        by.setdefault(v["source"], []).append(k)
    _say("profile '%s' (%s), %d archetype(s)" % (p["name"], p["genre"], len(p["archetypes"])))
    for s in ("measured", "user", "assumed"):
        _say("  %-9s %d value(s)%s" % (s, len(by.get(s, [])), (": " + ", ".join(sorted(by[s])[:12]) + (" ..." if len(by.get(s, [])) > 12 else "")) if by.get(s) else ""))
    if a.out:
        save_json(p, a.out)


def cmd_metrics(a):
    p = _profile(a.profile)
    m = layoutgen.design_metrics(p)
    rec = m.pop("_recommended_templates")
    _say("Design metrics for '%s' (%s) - every value is derived from the profile:" % (p["name"], p["genre"]))
    for k, v in m.items():
        _say("  %-28s %10s %-9s %s" % (k, v["value"], v["unit"], v["basis"]))
    _say("Templates worth generating for this genre: %s" % ", ".join(rec))
    if a.out:
        save_json({"profile": p["name"], "metrics": m, "recommended_templates": rec}, a.out)


def cmd_generate(a):
    p = _profile(a.profile)
    try:
        b = layoutgen.generate(a.template, p, seed=a.seed, **_kv(a.param))
    except (ValueError, TypeError) as e:
        raise InputError(str(e))
    b.save(a.out)
    _say("wrote %s: %d elements, %d markers. %s" % (a.out, len(b.d["elements"]), len(b.d["markers"]), b.d["meta"].get("rationale", "")))
    if a.figures:
        figs = report.plan_figures(Layout(b.d), os.path.dirname(os.path.abspath(a.out)), os.path.splitext(os.path.basename(a.out))[0])
        _say("figures: " + ", ".join(f for f, _ in figs))


def cmd_plan(a):
    lay = _layout(a.layout)
    figs = report.plan_figures(lay, a.out, lay.name)
    _say("wrote " + ", ".join(os.path.join(a.out, f) for f, _ in figs))


def cmd_candidates(a):
    p = _profile(a.profile)
    templates = [t for t in (a.templates.split(",") if a.templates else layoutgen.design_metrics(p)["_recommended_templates"])]
    seeds = [int(s) for s in a.seeds.split(",")]
    rub = scoring.load_rubric(a.rubric or p["genre"]) if (a.rubric or p["genre"] in scoring.list_rubrics()) else None
    rows = []
    os.makedirs(a.out, exist_ok=True)
    for t in templates:
        for s in seeds:
            try:
                b = layoutgen.generate(t, p, seed=s)
            except (ValueError, TypeError) as e:
                raise InputError(str(e))
            lay = Layout(b.d)
            path = b.save(os.path.join(a.out, "%s.layout.json" % lay.name))
            row = {"name": lay.name, "template": t, "seed": s, "layout": path, "rationale": b.d["meta"].get("rationale")}
            if t == "circuit":
                r = racing.analyse(lay, p)
                met, fs = r["metrics"], r["findings"]
            elif t == "obby_linear":
                r = obby.analyse(obby.course_from_layout(lay), p)
                met, fs = r["metrics"], r["findings"]
            else:
                r = A.run(lay, p, quality=a.quality)
                met, fs = r["metrics"], r["findings"]
                m = report._base(lay, r, "%s - candidate" % lay.name, b.d["meta"].get("rationale", ""), faded=False)
                m.markers(lay)
                m.findings(fs)
                m.save(os.path.join(a.out, "%s.svg" % lay.name))
                save_json(_strip(r), os.path.join(a.out, "%s.analysis.json" % lay.name))
            sc = scoring.score(met, rub, findings=fs) if rub else None
            sev = {}
            for f in fs:
                sev[f["severity"]] = sev.get(f["severity"], 0) + 1
            row.update({"score": sc["overall"] if sc else None, "coverage": sc["coverage"] if sc else None, "findings": sev,
                        "strengths": _pros(sc, True), "weaknesses": _pros(sc, False) + [f["title"] for f in fs if f["severity"] in ("critical", "major")][:3],
                        "metrics": met})
            rows.append(row)
    rows.sort(key=lambda r: (-(r["score"] if r["score"] is not None else -1), r["findings"].get("critical", 0), r["findings"].get("major", 0)))
    save_json({"schema": "rld.candidates/1", "profile": p["name"], "candidates": rows}, os.path.join(a.out, "candidates.json"))
    L = ["# Candidate layouts for %s" % p["name"], "",
         "Scores are heuristic rubric summaries of automated measurements (see scoring-rubrics.md); they rank greyboxes for further work, they do not predict fun.", "",
         "| Rank | Candidate | Score | Coverage | Critical | Major | Minor | Strengths | Weaknesses |", "|---|---|---|---|---|---|---|---|---|"]
    for k, r in enumerate(rows):
        L.append("| %d | %s | %s | %s | %d | %d | %d | %s | %s |" % (
            k + 1, r["name"], "-" if r["score"] is None else r["score"], "-" if r["coverage"] is None else "%.0f%%" % (r["coverage"] * 100),
            r["findings"].get("critical", 0), r["findings"].get("major", 0), r["findings"].get("minor", 0),
            "; ".join(r["strengths"]) or "-", "; ".join(r["weaknesses"]) or "-"))
    L += ["", "## Rationale"] + ["- **%s**: %s" % (r["name"], r["rationale"]) for r in rows]
    with open(os.path.join(a.out, "candidates.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")
    _say("\n".join(L[4:6 + len(rows)]))
    _say("wrote %s" % os.path.join(a.out, "candidates.md"))


def _pros(sc, best):
    if not sc:
        return []
    cats = [c for c in sc["categories"] if c["score"] is not None]
    cats.sort(key=lambda c: -c["score"] if best else c["score"])
    return ["%s %.0f" % (c["label"], c["score"]) for c in cats[:2] if (c["score"] >= 75 if best else c["score"] < 60)]


def _strip(an):
    return an


def cmd_analyze(a):
    lay = _layout(a.layout)
    p = _profile(a.profile)
    try:
        an = A.run(lay, p, quality=a.quality, cell=a.cell, opts=_json(a.options) if a.options else None,
                   sections=a.sections.split(",") if a.sections else None)
    except ValueError as e:
        raise InputError(str(e))
    extra_metrics = {}
    for path in a.merge or []:
        extra_metrics.update(_json(path).get("metrics", {}))
    an["metrics"].update(extra_metrics)
    os.makedirs(a.out, exist_ok=True)
    sc = None
    rub_name = a.rubric or (p["genre"] if p["genre"] in scoring.list_rubrics() else None)
    if rub_name:
        sc = scoring.score(an["metrics"], scoring.load_rubric(rub_name), human=_json(a.human) if a.human else None, findings=an["findings"])
        an["score"] = sc
    save_json(an, os.path.join(a.out, "analysis.json"))
    figs = [] if a.no_figures else report.analysis_figures(lay, an, a.out)
    md = report.analysis_markdown(an, figs, sc)
    with open(os.path.join(a.out, "report.md"), "w", encoding="utf-8") as f:
        f.write(md)
    report.to_html(md, figs, a.out, "Map audit: %s" % lay.name)
    s = an["summary"]["findings_by_severity"]
    _say("%s: %d findings (%s) in %.1f s -> %s" % (lay.name, len(an["findings"]), ", ".join("%d %s" % (v, k) for k, v in sorted(s.items())) or "none",
                                                  sum(an["timing_seconds"].values()), os.path.join(a.out, "report.md")))
    for f in an["findings"][:a.top]:
        _say("  %s %-8s %-22s %-22s %s" % (f["id"], f["severity"], f["type"], f["pos"], f["title"]))
    if sc:
        _say("score: %s (%s)" % (sc["overall"], sc["overall_basis"]))
    return _fail(an["findings"], a.fail_on)


def cmd_racing(a):
    lay = _layout(a.layout)
    p = _profile(a.profile)
    try:
        rc = racing.analyse(lay, p, _json(a.options) if a.options else None)
    except ValueError as e:
        raise InputError(str(e))
    from rldlib.findings import sort_findings
    sort_findings(rc["findings"])
    os.makedirs(a.out, exist_ok=True)
    save_json(rc, os.path.join(a.out, "racing.json"))
    figs = report.racing_figures(lay, rc, a.out)
    tables = [("Corners", ["#", "Kind", "Direction", "Angle", "Min radius", "Apex"],
               [[k + 1, c["kind"], c["direction"], c["angle_deg"], c["min_radius"], c["apex_pos"]] for k, c in enumerate(rc["corners"])]),
              ("Braking zones", ["Position", "Entry speed", "Exit speed", "Straight before", "Width", "Overtaking"],
               [[z["pos"], z["entry_speed"], z["exit_speed"], z["straight_before"], z["width"], "yes" if z["overtaking"] else "no"] for z in rc["braking_zones"]]),
              ("Jumps", ["Jump", "Ramp angle", "Case", "Speed", "Distance", "Air time", "Clear run after", "Problems"],
               [[j["id"], j["ramp_angle"], nm, j["speeds"][nm], (c or {}).get("distance"), (c or {}).get("air_time"), (c or {}).get("clear_run_after"),
                 "; ".join(pr for pr in j["problems"] if pr.startswith(nm)) or "-"] for j in rc["jumps"] for nm, c in j["cases"].items()])]
    md = report.simple_markdown("Track audit: %s" % lay.name,
                                "Vehicle model: %s. All numbers are point-mass estimates (`track-model`): calibrate against the real vehicle and validate with timed laps." % rc["vehicle"],
                                rc["findings"], rc["metrics"], figs, tables, [report.CAVEAT])
    with open(os.path.join(a.out, "report.md"), "w", encoding="utf-8") as f:
        f.write(md)
    report.to_html(md, figs, a.out, "Track audit: %s" % lay.name)
    _say("%s: lap ~%.1f s, %d findings -> %s" % (lay.name, rc["metrics"]["track.lap_seconds_racing_line"], len(rc["findings"]), os.path.join(a.out, "report.md")))
    for f in rc["findings"]:
        _say("  %-8s %-22s %s" % (f["severity"], f["type"], f["title"]))
    return _fail(rc["findings"], a.fail_on)


def cmd_obby(a):
    data = _json(a.course)
    p = _profile(a.profile)
    try:
        course = data if "platforms" in data else obby.course_from_layout(Layout(data))
        r = obby.analyse(course, p, _kv(a.set))
    except (ValueError, KeyError) as e:
        raise InputError(str(e))
    os.makedirs(a.out, exist_ok=True)
    save_json(r, os.path.join(a.out, "obby.json"))
    tables = [("Jumps", ["From", "To", "Gap", "Rise", "Reach", "% of reach", "Band", "Landing (player widths)"],
               [[x["from"], x["to"], x["gap"], x["rise"], x["reach"], x["percent_of_reach"], x["band"], x["landing_in_player_widths"]] for x in r["rows"]])]
    md = report.simple_markdown("Obstacle course audit", "Envelope: %s" % r["envelope"], r["findings"],
                                {k: v for k, v in r["metrics"].items()}, None, tables, [report.CAVEAT])
    with open(os.path.join(a.out, "report.md"), "w", encoding="utf-8") as f:
        f.write(md)
    _say("%d jumps, max %s%% of reach, %d findings -> %s" % (r["metrics"]["obby.jumps"], r["metrics"]["obby.max_percent"], len(r["findings"]), os.path.join(a.out, "report.md")))
    for f in r["findings"]:
        _say("  %-8s %-24s %s" % (f["severity"], f["type"], f["title"]))
    return _fail(r["findings"], a.fail_on)


def cmd_perf(a):
    data = _json(a.input)
    census = data if data.get("schema", "").startswith("rld.census") else perf.census_from_layout(Layout(data))
    r = perf.analyse(census, a.target, _json(a.budgets) if a.budgets else None)
    os.makedirs(a.out, exist_ok=True)
    save_json(r, os.path.join(a.out, "perf.json"))
    figs = []
    pts = [(c["x"], c["z"], c.get("parts", 0)) for c in r["cells"]]
    if pts:
        lay = Layout(data) if "elements" in data else None
        report.heat_figure(lay, pts, r["window"], os.path.join(a.out, "perf_hotspots.svg"), "Instance density",
                           "BaseParts per %.0f-stud window (static census, not a frame-rate measurement)." % r["window"], "parts per window", "magma")
        figs.append(("perf_hotspots.svg", "Instance density hotspots."))
    tables = [("Census vs heuristic budget (%s-first)" % a.target, ["Item", "Value", "Budget", "Ratio", "Status"],
               [[t["metric"], t["value"], t["budget"], t.get("ratio", "-"), t["status"]] for t in r["table"]])]
    md = report.simple_markdown("Performance census", r["disclaimer"] + " Census source: %s." % census.get("source", "Studio perf_census.luau"),
                                r["findings"], r["metrics"], figs, tables)
    with open(os.path.join(a.out, "report.md"), "w", encoding="utf-8") as f:
        f.write(md)
    _say("perf census (%s): %d over budget, %d findings -> %s" % (a.target, r["metrics"]["perf.over_budget"], len(r["findings"]), os.path.join(a.out, "report.md")))
    for f in r["findings"]:
        _say("  %-8s %-18s %s" % (f["severity"], f["type"], f["title"]))
    return _fail(r["findings"], a.fail_on)


def cmd_telemetry(a):
    events, meta, warns = telemetry.load_events(a.events) if os.path.exists(a.events) else ([], {}, None)
    if warns is None:
        raise InputError("file not found: %s" % a.events)
    if not events:
        raise InputError("no usable events in %s%s" % (a.events, (" (" + "; ".join(warns) + ")") if warns else ""))
    lay = _layout(a.layout) if a.layout else None
    an = _json(a.analysis) if a.analysis else None
    os.makedirs(a.out, exist_ok=True)
    summ = telemetry.summary(events, meta)
    fs = telemetry.telemetry_findings(events, summ)
    figs = []
    if a.action in ("heatmap", "all"):
        specs = [("traffic", ("pos",), "Player traffic", "position samples per cell", "viridis"),
                 ("deaths", ("death",), "Deaths", "deaths per cell", "magma"),
                 ("kills", ("kill",), "Eliminations (killer position)", "kills per cell", "magma"),
                 ("combat", ("damage", "kill", "death"), "Combat density", "combat events per cell", "magma"),
                 ("objectives", ("objective",), "Objective interactions", "interactions per cell", "viridis"),
                 ("falls", ("fall", "collision"), "Falls and collisions", "events per cell", "magma")]
        for (nm, types, title, label, ramp) in specs:
            g, pts = telemetry.grid(events, types, a.cell)
            if pts:
                report.heat_figure(lay, pts, a.cell, os.path.join(a.out, "telemetry_%s.svg" % nm), title,
                                   "%d events from %d session(s) over %.0f s. Empirical, from recorded play only." % (sum(g.values()), summ["players"], summ["duration_seconds"]),
                                   label, ramp, an)
                figs.append(("telemetry_%s.svg" % nm, title + " heatmap."))
        dw = telemetry.dwell(events)
        if dw:
            g = {}
            for d in dw:
                k = (int(d["p"][0] // a.cell), int(d["p"][2] // a.cell))
                g[k] = g.get(k, 0.0) + d["seconds"]
            pts = [((k[0] + 0.5) * a.cell, (k[1] + 0.5) * a.cell, v) for k, v in g.items()]
            report.heat_figure(lay, pts, a.cell, os.path.join(a.out, "telemetry_dwell.svg"), "Stationary time (camping / AFK / stuck)",
                               "Seconds players stayed within 6 studs for 8 s or longer.", "stationary seconds", "magma", an)
            figs.append(("telemetry_dwell.svg", "Dwell heatmap."))
        archs = sorted({e["arch"] for e in events if e.get("arch")})
        if len(archs) > 1:
            for ar in archs[:6]:
                g, pts = telemetry.grid([e for e in events if e.get("arch") == ar], ("pos",), a.cell)
                if pts:
                    report.heat_figure(lay, pts, a.cell, os.path.join(a.out, "telemetry_traffic_%s.svg" % ar), "Traffic: %s" % ar, "Position samples for one archetype.", "samples", "viridis", an)
                    figs.append(("telemetry_traffic_%s.svg" % ar, "Traffic for archetype %s." % ar))
    exp = None
    notes = list(warns) + summ["caveats"]
    tables = [("Archetypes", ["Archetype", "Sessions", "Kills", "Deaths", "K/D", "Ability uses"],
               [[r["archetype"], r["players"], r["kills"], r["deaths"], r["kd"], r["ability_uses"]] for r in summ["archetypes"]])]
    if summ["checkpoints"]:
        tables.append(("Checkpoints", ["Checkpoint", "Pass", "Fail", "Falls", "Fail rate"], [[r["checkpoint"], r["pass"], r["fail"], r["falls"], r["fail_rate"]] for r in summ["checkpoints"]]))
    if a.action in ("explain", "all"):
        if not an:
            raise InputError("telemetry explain needs --analysis analysis.json from `rld.py analyze` of the same map")
        exp = telemetry.explain(events, an)
        notes += exp["warnings"]
        tables.append(("Avoided areas and likely causes (correlation, not proof)", ["Centre", "Area (sq studs)", "Likely causes", "Suggested change"],
                       [[ar["centroid"], ar["area"], " / ".join(r["text"] for r in ar["reasons"]), " / ".join(r["fix"] for r in ar["reasons"][:2])] for ar in exp["areas"]]))
        if lay and exp["areas"]:
            g, pts = telemetry.grid(events, ("pos",), a.cell)
            from rldlib.svg import MapSVG, layout_bounds
            m = MapSVG(layout_bounds(lay, an), title="Avoided areas", subtitle="Traffic heatmap with unvisited playable areas circled; numbers match the table order.")
            m.elements(lay, faded=True)
            m.heat(pts, a.cell, "viridis", 0, None, "position samples per cell")
            for k, ar in enumerate(exp["areas"]):
                m.dot((ar["centroid"][0], ar["centroid"][2]), "#c92a2a", 10, "avoided area")
                m.text(m.X(ar["centroid"][0]), m.Y(ar["centroid"][2]) + 4, str(k + 1), size=10, fill="#fff", anchor="middle", bold=True)
            m.markers(lay, labels=False)
            m.save(os.path.join(a.out, "telemetry_avoided.svg"))
            figs.append(("telemetry_avoided.svg", "Avoided areas over the traffic heatmap."))
        save_json(exp, os.path.join(a.out, "explain.json"))
    save_json({"summary": summ, "findings": fs}, os.path.join(a.out, "telemetry.json"))
    metrics = {"telemetry.events": summ["events"], "telemetry.sessions": summ["players"], "telemetry.duration_seconds": summ["duration_seconds"],
               "telemetry.spawn_death_share": summ["deaths_within_5s_of_spawn"]["share"]}
    if exp:
        metrics["telemetry.used_area_share"] = exp["used_share"]
    md = report.simple_markdown("Telemetry report", "Empirical data from %d session(s), %.0f s, %d events. %s" % (summ["players"], summ["duration_seconds"], summ["events"], report.CAVEAT),
                                fs, metrics, figs, tables, notes)
    with open(os.path.join(a.out, "report.md"), "w", encoding="utf-8") as f:
        f.write(md)
    report.to_html(md, figs, a.out, "Telemetry report")
    _say("%d events, %d sessions, %.0f s -> %s" % (summ["events"], summ["players"], summ["duration_seconds"], os.path.join(a.out, "report.md")))
    for n in notes:
        _say("  note: %s" % n)
    if exp:
        for k, ar in enumerate(exp["areas"][:6]):
            _say("  avoided #%d at %s (%.0f sq studs): %s" % (k + 1, ar["centroid"], ar["area"], " / ".join(r["reason"] for r in ar["reasons"])))


def cmd_simulate(a):
    lay = _layout(a.layout)
    p = _profile(a.profile)
    nav = build_nav(lay.scene, p, cell=a.cell, markers=lay.markers)
    try:
        ev = telemetry.simulate(nav, lay, p, bots=a.bots, seconds=a.seconds, seed=a.seed)
    except ValueError as e:
        raise InputError(str(e))
    os.makedirs(os.path.dirname(os.path.abspath(a.out)) or ".", exist_ok=True)
    with open(a.out, "w", encoding="utf-8") as f:
        f.write(json.dumps({"meta": {"synthetic": True, "bots": a.bots, "seed": a.seed, "note": "route-following bots; not human behaviour"}}) + "\n")
        for e in ev:
            f.write(json.dumps(e) + "\n")
    _say("wrote %d synthetic events to %s (bots follow shortest routes; this is NOT a model of human choice)" % (len(ev), a.out))


def cmd_score(a):
    metrics, findings = {}, []
    for path in a.inputs:
        d = _json(path)
        metrics.update(d.get("metrics", {}))
        findings += d.get("findings", [])
    try:
        rub = scoring.load_rubric(a.rubric)
        sc = scoring.score(metrics, rub, human=_json(a.human) if a.human else None, findings=findings, weights=_kv(a.weight))
    except scoring.RubricError as e:
        raise InputError(str(e))
    if a.out:
        save_json(sc, a.out)
    _say("rubric %s: overall %s (%s)" % (sc["rubric"], sc["overall"], sc["overall_basis"]))
    for c in sc["categories"]:
        _say("  %-44s w%-3g %s" % (c["label"], c["weight"], "-   " + c.get("missing", "") if c["score"] is None else "%5.1f" % c["score"]))
    _say(sc["disclaimer"])


def cmd_compare(a):
    b0, b1 = _json(a.before), _json(a.after)
    for d, nm in ((b0, a.before), (b1, a.after)):
        if "metrics" not in d or "findings" not in d:
            raise InputError("%s is not an analysis file (run `rld.py analyze` first)" % nm)
    rub = None
    if a.rubric:
        try:
            rub = scoring.load_rubric(a.rubric)
        except scoring.RubricError as e:
            raise InputError(str(e))
    c = C.run(b0, b1, rub)
    os.makedirs(a.out, exist_ok=True)
    save_json(c, os.path.join(a.out, "compare.json"))
    figs = []
    if a.layout_before or a.layout_after:
        figs = report.compare_figures(_layout(a.layout_before) if a.layout_before else None, _layout(a.layout_after) if a.layout_after else None, c, a.out)
    md = C.to_markdown(c) + ("\n## Figures\n\n" + "\n".join("- [%s](%s) - %s" % (f, f, cap) for f, cap in figs) + "\n" if figs else "")
    with open(os.path.join(a.out, "compare.md"), "w", encoding="utf-8") as f:
        f.write(md)
    report.to_html(md, figs, a.out, "Map comparison")
    s = c["summary"]
    _say("fairness: %s | metrics +%d / -%d | findings resolved %d, new %d -> %s" % (
        c["competitive_fairness"]["verdict"], s["metrics_improved"], s["metrics_regressed"], s["findings_resolved"], s["findings_new"], os.path.join(a.out, "compare.md")))
    for r in s["regressions"]:
        _say("  regression: %s" % r)
    for w in c["warnings"]:
        _say("  warning: %s" % w)
    return 1 if (a.fail_on_regression and s["regressions"]) else 0


def cmd_contrast(a):
    from rldlib import contrast
    pairs = []
    for spec in a.pair or []:
        try:
            parts = spec.split(":")
            s, b = [tuple(int(v) for v in q.split(",")) for q in parts[:2]]
            pairs.append((s, b, parts[2] if len(parts) > 2 else "pair%d" % (len(pairs) + 1)))
        except (ValueError, IndexError):
            raise InputError("--pair expects x,y,w,h:x,y,w,h[:label]")
    if not os.path.exists(a.image):
        raise InputError("file not found: %s" % a.image)
    try:
        r = contrast.analyse(a.image, pairs)
    except RuntimeError as e:
        raise InputError(str(e))
    if a.out:
        save_json(r, a.out)
    for k, v in r["metrics"].items():
        _say("  %-32s %s" % (k, v))
    for pr in r["pairs"]:
        _say("  pair %-16s contrast %.2f:1 (%s)" % (pr["label"], pr["contrast_ratio"], pr["reading"]))
    for n in r["notes"]:
        _say("  note: %s" % n)
    _say("  (%s)" % r["method"])


def cmd_luau(a):
    from rldlib import luau
    try:
        cfg = _json(a.config) if a.config else {}
        cfg.update(_kv(a.set))
        if a.list:
            for name, path, doc in luau.list_tools():
                _say("  %-18s %-44s %s" % (name, os.path.relpath(path, SKILL_ROOT), doc))
            return
        if a.tool == "build_layout":
            if "elements" not in cfg and "layout" not in cfg:
                raise InputError("build_layout needs --config <layout.json>")
            lay = cfg if "elements" in cfg else cfg["layout"]
            chunks = luau.build_chunks(lay, _kv(a.set), a.chunk)
            if not a.out:
                raise InputError("build_layout writes one file per chunk: pass --out <directory>")
            os.makedirs(a.out, exist_ok=True)
            for k, code in enumerate(chunks):
                with open(os.path.join(a.out, "build_%03d.luau" % (k + 1)), "w", encoding="utf-8", newline="\n") as f:
                    f.write(code)
            _say("wrote %d build script(s) to %s (%d elements, %d per chunk). Run them IN ORDER with execute_luau (Edit datamodel). "
                 "This modifies the place: only with the user's authorization." % (len(chunks), a.out, len(lay.get("elements", [])), a.chunk))
            return
        if a.tool == "polish_pass" and isinstance(cfg.get("theme"), str):
            tp = cfg["theme"] if os.path.exists(cfg["theme"]) else os.path.join(SKILL_ROOT, "templates", "themes", cfg["theme"] + ".json")
            cfg["theme"] = _json(tp)
        code = luau.recall(a.tool, cfg) if a.recall else luau.bundle(a.tool, cfg)
    except (ValueError, FileNotFoundError) as e:
        raise InputError(str(e))
    if a.out:
        os.makedirs(os.path.dirname(os.path.abspath(a.out)) or ".", exist_ok=True)
        with open(a.out, "w", encoding="utf-8", newline="\n") as f:
            f.write(code)
        _say("wrote %s (%d lines, %d chars): pass its contents as the `code` of the Studio MCP execute_luau tool" % (a.out, code.count("\n") + 1, len(code)))
    else:
        sys.stdout.write(code)


def cmd_debug_config(a):
    from rldlib import luau
    an = _json(a.analysis)
    cfg = luau.verify_config(an) if a.verify else luau.debug_config(an, tuple(a.layers.split(",")))
    save_json(cfg, a.out)
    _say("wrote %s (%s). Next: rld.py luau %s --config %s --out <file.luau>" % (
        a.out, ", ".join("%d %s" % (len(v), k) for k, v in cfg.items()), "verify" if a.verify else "debug_draw", a.out))


def cmd_engine_report(a):
    """Figures and a short report from an ingested Studio result (sightlines, pathfinding, verify, boundary, probe)."""
    d = _json(a.result)
    lay = _layout(a.layout) if a.layout else None
    os.makedirs(a.out, exist_ok=True)
    figs, tables = [], []
    tool = d.get("tool", "result")
    if d.get("points") and d.get("columns"):
        cols = d["columns"]
        for name, ramp in (("exposure", "magma"), ("sight_mean", "viridis"), ("sight_max", "viridis")):
            if name in cols:
                k = cols.index(name)
                pts = [(p[0], p[2], p[k]) for p in d["points"]]
                fn = "engine_%s.svg" % name
                report.heat_figure(lay, pts, d.get("cell", 4), os.path.join(a.out, fn), "%s (engine raycast)" % name.replace("_", " "),
                                   "Measured in Studio against real collision geometry, %d samples." % len(pts), name, ramp,
                                   fmt="%.2f" if name == "exposure" else "%.0f")
                figs.append((fn, "%s measured with engine raycasts." % name))
    if d.get("spawns"):
        tables.append(("Spawns (engine raycast)", ["Spawn", "Team", "Visible from share", "Farthest threat", "Elevated overlooks", "Direct enemy spawn lines"],
                       [[s["id"], s.get("team"), s["visible_from_share"], s["farthest_threat"], s["elevated_overlooks"], len(s["direct_line_to_enemy_spawns"])] for s in d["spawns"]]))
    if d.get("longest"):
        tables.append(("Longest sightlines", ["Length", "From", "To", "Over limit"], [[L["length"], L["a"], L["b"], L.get("over_limit")] for L in d["longest"]]))
    if tool == "pathfinding":
        tables.append(("PathfindingService routes (simulated)", ["From", "To", "Status", "Length", "Seconds", "Jumps", "Detour ratio"],
                       [[r["from"], r["to"], r["status"], r.get("length"), r.get("seconds"), r.get("jumps"), r.get("detour_ratio")] for r in d["rows"]]))
    if tool == "verify":
        tables.append(("Engine verification of offline findings", ["Id", "Verdict", "Length", "Blocker"],
                       [[r["id"], r["verdict"], r["length"], r.get("blocker") or "-"] for r in d["rows"]]))
    from rldlib.findings import finding
    fs = [finding(f["type"], f["severity"], f.get("pos"), f["title"], f.get("evidence"), None, f.get("method", "engine-raycast"), "high") for f in d.get("findings", [])]
    md = report.simple_markdown("Studio measurement: %s" % tool, "Method: %s. %s" % (d.get("method", "see tool header"), d.get("caveat") or d.get("note") or ""),
                                fs, d.get("metrics", {}), figs, tables)
    with open(os.path.join(a.out, "report.md"), "w", encoding="utf-8") as f:
        f.write(md)
    report.to_html(md, figs, a.out, "Studio measurement: %s" % tool)
    _say("wrote %s (%d figure(s), %d table(s), %d finding(s))" % (os.path.join(a.out, "report.md"), len(figs), len(tables), len(fs)))


def cmd_ingest(a):
    from rldlib import luau
    try:
        doc = luau.ingest(a.inputs)
    except ValueError as e:
        raise InputError(str(e))
    save_json(doc, a.out)
    _say("wrote %s (%s)" % (a.out, ", ".join("%d %s" % (len(v), k) for k, v in doc.items() if isinstance(v, list))))


def cmd_bridge(a):
    from rldlib import luau
    luau.serve(a.dir, a.port)


def cmd_selftest(a):
    import unittest
    tests = os.path.join(SKILL_ROOT, "tests")
    suite = unittest.defaultTestLoader.discover(tests, pattern="test_*.py")
    res = unittest.TextTestRunner(verbosity=1).run(suite)
    return 0 if res.wasSuccessful() else 1


def main(argv=None):
    ap = argparse.ArgumentParser(prog="rld.py", description="Roblox level design: generate, analyse, score and compare maps offline.")
    sub = ap.add_subparsers(dest="cmd")

    def add(name, fn, help_):
        sp = sub.add_parser(name, help=help_, description=help_)
        sp.set_defaults(fn=fn)
        return sp

    s = add("profile-init", cmd_profile_init, "Write a game profile template to fill in.")
    s.add_argument("--genre", default="competitive_shooter"); s.add_argument("--out", required=True)
    s = add("profile-check", cmd_profile_check, "Validate a profile and list measured / user / assumed values.")
    s.add_argument("profile"); s.add_argument("--out")
    s = add("metrics", cmd_metrics, "Derive design dimensions (doors, cover, jump reach, lane sizes) from a profile.")
    s.add_argument("--profile"); s.add_argument("--out")
    s = add("generate", cmd_generate, "Generate one greybox layout from a topology template.")
    s.add_argument("template"); s.add_argument("--profile"); s.add_argument("--seed", type=int, default=1); s.add_argument("--out", required=True)
    s.add_argument("--param", action="append", help="template parameter key=value (repeatable)"); s.add_argument("--figures", action="store_true")
    s = add("plan", cmd_plan, "Render top-down and elevation plans of a layout (no analysis).")
    s.add_argument("layout"); s.add_argument("--out", required=True)
    s = add("candidates", cmd_candidates, "Generate several candidate layouts, audit and rank them.")
    s.add_argument("--profile"); s.add_argument("--templates"); s.add_argument("--seeds", default="1,2"); s.add_argument("--out", required=True)
    s.add_argument("--rubric"); s.add_argument("--quality", default="fast")
    s = add("analyze", cmd_analyze, "Full audit: sightlines, exposure, spawns, traversal, cover, chokepoints, access.")
    s.add_argument("layout"); s.add_argument("--profile"); s.add_argument("--out", required=True); s.add_argument("--quality", default="normal", choices=sorted(A.QUALITY))
    s.add_argument("--cell", type=float); s.add_argument("--sections"); s.add_argument("--options", help="JSON file: {spatial:{...}, spawns:{...}}")
    s.add_argument("--rubric"); s.add_argument("--human"); s.add_argument("--merge", action="append", help="extra result JSON whose metrics join the score (perf.json, contrast.json)")
    s.add_argument("--no-figures", action="store_true"); s.add_argument("--top", type=int, default=12); s.add_argument("--fail-on", default="never", choices=["never", "minor", "major", "critical"])
    s = add("racing", cmd_racing, "Track audit: curvature, speed, racing line, overtaking, jumps, checkpoints, shortcuts.")
    s.add_argument("layout"); s.add_argument("--profile"); s.add_argument("--out", required=True); s.add_argument("--options"); s.add_argument("--fail-on", default="never")
    s = add("obby", cmd_obby, "Jump-sequence audit against the measured jump envelope.")
    s.add_argument("course"); s.add_argument("--profile"); s.add_argument("--out", required=True); s.add_argument("--set", action="append"); s.add_argument("--fail-on", default="never")
    s = add("perf", cmd_perf, "Static complexity census vs heuristic budgets (not a runtime measurement).")
    s.add_argument("input", help="census JSON from perf_census.luau, or a layout"); s.add_argument("--target", default="mobile", choices=sorted(perf.BUDGETS))
    s.add_argument("--budgets"); s.add_argument("--out", required=True); s.add_argument("--fail-on", default="never")
    s = add("telemetry", cmd_telemetry, "Heatmaps, summaries and avoided-area explanations from recorded events.")
    s.add_argument("action", choices=["heatmap", "summary", "explain", "all"]); s.add_argument("events"); s.add_argument("--layout"); s.add_argument("--analysis")
    s.add_argument("--out", required=True); s.add_argument("--cell", type=float, default=4.0)
    s = add("simulate", cmd_simulate, "Synthetic route-following bots -> telemetry-format events (pipeline testing only).")
    s.add_argument("layout"); s.add_argument("--profile"); s.add_argument("--out", required=True); s.add_argument("--bots", type=int, default=8)
    s.add_argument("--seconds", type=float, default=240.0); s.add_argument("--seed", type=int, default=1); s.add_argument("--cell", type=float, default=2.0)
    s = add("score", cmd_score, "Score one or more result files against a genre rubric.")
    s.add_argument("inputs", nargs="+"); s.add_argument("--rubric", required=True); s.add_argument("--human"); s.add_argument("--weight", action="append"); s.add_argument("--out")
    s = add("compare", cmd_compare, "Before/after comparison of two analysis files.")
    s.add_argument("before"); s.add_argument("after"); s.add_argument("--out", required=True); s.add_argument("--rubric")
    s.add_argument("--layout-before"); s.add_argument("--layout-after"); s.add_argument("--fail-on-regression", action="store_true")
    s = add("contrast", cmd_contrast, "Screenshot readability proxies (needs Pillow).")
    s.add_argument("image"); s.add_argument("--pair", action="append", help="subject and background boxes x,y,w,h:x,y,w,h[:label]"); s.add_argument("--out")
    s = add("luau", cmd_luau, "Bundle a Luau tool with its config for the Studio MCP execute_luau tool.")
    s.add_argument("tool", nargs="?"); s.add_argument("--set", action="append"); s.add_argument("--config"); s.add_argument("--out"); s.add_argument("--list", action="store_true")
    s.add_argument("--chunk", type=int, default=150, help="build_layout only: elements per script")
    s.add_argument("--recall", action="store_true", help="emit the short re-run snippet for a tool already loaded in this Studio session")
    s = add("debug-config", cmd_debug_config, "Turn an analysis into config for the debug_draw (or, with --verify, the verify) Luau tool.")
    s.add_argument("analysis"); s.add_argument("--layers", default="findings,sightlines"); s.add_argument("--verify", action="store_true"); s.add_argument("--out", required=True)
    s = add("engine-report", cmd_engine_report, "Report and heatmaps from an ingested Studio tool result.")
    s.add_argument("result"); s.add_argument("--layout"); s.add_argument("--out", required=True)
    s = add("ingest", cmd_ingest, "Merge result text returned by Luau tools (one or more chunk files) into one JSON file.")
    s.add_argument("inputs", nargs="+"); s.add_argument("--out", required=True)
    s = add("bridge", cmd_bridge, "Optional localhost receiver so Studio can fetch tools and post large results (see workflows/build.md).")
    s.add_argument("--dir", required=True); s.add_argument("--port", type=int, default=0, help="0 = pick a free port")
    s = add("selftest", cmd_selftest, "Run the skill's automated tests.")
    a = ap.parse_args(argv)
    if not getattr(a, "fn", None):
        ap.print_help()
        return 2
    try:
        return a.fn(a) or 0
    except InputError as e:
        sys.stderr.write("error: %s\n" % e)
        return 2


if __name__ == "__main__":
    sys.exit(main())
