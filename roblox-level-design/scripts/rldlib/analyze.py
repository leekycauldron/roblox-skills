"""Full offline audit pipeline: layout + profile -> analysis JSON."""
import hashlib
import json
import time

from . import sight, spatial, spawns, traversal
from .findings import sort_findings, METHODS
from .model import load_profile
from .nav import build_nav, assign_levels, time_field, INF

SCHEMA = "rld.analysis/1"
QUALITY = {
    "fast": {"cell": 3.0, "n_az": 16, "max_samples": 500, "max_vis": 250, "max_columns": 20000},
    "normal": {"cell": 2.0, "n_az": 24, "max_samples": 1400, "max_vis": 450, "max_columns": 45000},
    "high": {"cell": 2.0, "n_az": 36, "max_samples": 4000, "max_vis": 800, "max_columns": 120000},
}
# Genres where sightline / cover / exposure findings describe a real problem. Elsewhere the same
# measurements are still reported as metrics, but not raised as findings.
COMBAT_GENRES = {"competitive_shooter", "hero_shooter", "battlegrounds", "minigame", "generic", "survival"}
COMBAT_ONLY = {"long_sightline", "exposed_area", "dominant_position", "exposed_crossing", "exposed_spawn", "spawn_sees_spawn",
               "spawn_rush", "spawn_single_exit", "instant_contact", "dynamic_spawn_unsafe", "spawn_clustering", "spawn_count",
               "chokepoint", "unequal_traversal", "mobility_shortcut"}


def run(layout, profile=None, quality="normal", cell=None, opts=None, sections=None):
    """sections: subset of {"sight","spawns","traversal","spatial"}; default all."""
    opts = dict(opts or {})
    if quality not in QUALITY:
        raise ValueError("quality must be one of %s" % ", ".join(sorted(QUALITY)))
    q = dict(QUALITY[quality])
    if cell:
        if cell <= 0:
            raise ValueError("cell size must be positive")
        q["cell"] = float(cell)
    profile = profile if isinstance(profile, dict) and "provenance" in profile else load_profile(profile)
    arch = profile["archetypes"][0]
    sections = set(sections or ("sight", "spawns", "traversal", "spatial"))
    timing = {}
    t0 = time.time()
    bounds = layout.bounds
    notes = []
    sc = layout.scene
    area = max(1.0, (sc.max[0] - sc.min[0]) * (sc.max[2] - sc.min[2]))
    if not cell and area / (q["cell"] ** 2) > q["max_columns"]:
        import math
        auto = math.ceil(math.sqrt(area / q["max_columns"]))
        notes.append("Map footprint is %.0f sq studs: nav cell raised from %g to %g studs to keep the run fast. Widths and gaps smaller than "
                     "%g studs are not resolved; analyse a sub-region with layout.bounds or pass --cell for detail." % (area, q["cell"], auto, auto))
        q["cell"] = float(auto)
    nav = build_nav(layout.scene, profile, cell=q["cell"], bounds=bounds, markers=layout.markers)
    timing["nav"] = round(time.time() - t0, 2)
    if len(nav) == 0:
        raise ValueError("no walkable surface found: check the layout has collidable floor elements and the profile's agent height fits")
    # playable set: everything some archetype can reach on foot from a spawn (wall and prop tops drop out)
    playable = None
    spawn_time = None
    seeds = [c for c in (nav.nearest(m["pos"]) for m in layout.spawns()) if c is not None]
    if seeds:
        playable = [False] * len(nav)
        for a in profile["archetypes"]:
            f = time_field(nav, a, seeds, g=profile["world"]["gravity"])
            if a is arch:
                spawn_time = [None if v == INF else round(v, 1) for v in f]
            for i in range(len(nav)):
                if f[i] < INF:
                    playable[i] = True
        if sum(playable) < 20:
            playable = None
        else:
            assign_levels(nav, arch["height"], playable)
            nav.stats["levels"] = nav.levels
    stride = 1
    while len(nav.samples(stride, allowed=playable)) > q["max_samples"]:
        stride += 1
    samples = nav.samples(stride, allowed=playable)
    # the visibility graph uses an evenly thinned subset of the fan samples
    vstride = max(1, -(-len(samples) // q["max_vis"]))
    vis_samples = samples[::vstride]
    result = {
        "schema": SCHEMA, "layout": layout.name, "quality": quality,
        "profile": {"name": profile["name"], "genre": profile["genre"], "players": profile["players"],
                    "archetypes": [a["name"] for a in profile["archetypes"]], "combat": profile["combat"]},
        "assumptions": [{"field": k, **v} for k, v in sorted(profile["provenance"].items()) if v["source"] == "assumed"],
        "method": {"primary": layout.meta.get("geometry_source", "offline-obb-raycast"), "definitions": METHODS,
                   "approximated_elements": sum(1 for e in layout.elements if e.approx),
                   "elements": len(layout.elements), "markers": len(layout.markers)},
        "nav": dict(nav.stats, sample_stride=stride, samples=len(samples), vis_stride=vstride, vis_samples=len(vis_samples),
                    playable_cells=sum(playable) if playable else len(nav),
                    playable_basis="reachable from spawns" if playable else "all walkable (no spawns)"),
        "metrics": {}, "findings": [], "notes": notes,
    }
    findings = []
    t0 = time.time()
    max_range = max(profile["combat"]["max_sightline"] * 2.0, 200.0)
    fan = sight.fans(nav, samples, arch, n_az=q["n_az"], max_range=max_range)
    vg = sight.visibility_graph(nav, vis_samples, arch, fan)
    far, far_rays, far_trunc = sight.far_sightlines(nav, samples, arch, 0.85 * profile["combat"]["max_sightline"],
                                                    max_n={"fast": 350, "normal": 700, "high": 1400}[quality],
                                                    max_rays={"fast": 60000, "normal": 160000, "high": 600000}[quality])
    if far_trunc:
        notes.append("Long-sightline search stopped at its ray budget (%d rays): sight.longest may be underestimated on this map." % far_rays)
    sres = sight.analyse(nav, samples, vis_samples, profile, arch, fan, vg, far)
    timing["sight"] = round(time.time() - t0, 2)
    if "sight" in sections:
        findings += sres["findings"]
        result["metrics"].update(sres["metrics"])
        result["sightlines"] = {"longest": sres["longest"], "visible_pairs": sres["pairs_visible"], "rays": vg["rays"],
                                "long_line_rays": far_rays, "long_line_search_truncated": far_trunc}
    t0 = time.time()
    tres = traversal.analyse(nav, layout, profile, vis_samples, opts)
    timing["traversal"] = round(time.time() - t0, 2)
    key_cells = tres["key_cells"]
    if "traversal" in sections:
        findings += tres["findings"]
        result["metrics"].update(tres["metrics"])
        result["traversal"] = {"rows": tres["rows"], "contact": tres["contact"], "sources": tres["sources"],
                               "routes": [[[round(nav.X[i], 1), round(nav.Y[i], 1), round(nav.Z[i], 1)] for i in r[::2] + r[-1:]] for r in tres["routes"]]}
    t0 = time.time()
    pres = spatial.analyse(nav, layout, profile, arch, key_cells, tres["routes"], opts.get("spatial"), playable)
    timing["spatial"] = round(time.time() - t0, 2)
    if "spatial" in sections:
        findings += pres["findings"]
        result["metrics"].update(pres["metrics"])
        g = pres["graph"]
        result["graph"] = {"nodes": g["nodes"], "edges": [{k: v for k, v in e.items() if k not in ("fwd", "rev")} for e in g["edges"]]}
        # route diversity on the region graph between spawn groups
        srcs = sorted(tres["sources"])
        div = []
        for a_k, a in enumerate(srcs):
            for b in srcs[a_k + 1:]:
                ra = [pres["marker_region"].get(m) for m in tres["sources"][a]]
                rb = [pres["marker_region"].get(m) for m in tres["sources"][b]]
                ra, rb = [r for r in ra if r is not None], [r for r in rb if r is not None]
                if ra and rb:
                    div.append(spatial.disjoint_paths(pres["gadj"], ra[0], rb[0]))
        result["metrics"]["space.route_diversity_min"] = min(div) if div else None
    t0 = time.time()
    if "spawns" in sections and layout.spawns():
        wres = spawns.analyse(nav, layout, profile, arch, vis_samples, key_cells, sres["cell"]["exposure"], opts.get("spawns"))
        findings += wres["findings"]
        result["metrics"].update(wres["metrics"])
        result["spawns"] = {"per_spawn": [{k: v for k, v in p.items() if k != "cell"} for p in wres["spawns"]], "simulation": wres["simulation"]}
        result["_spawn_vis"] = {sid: [[round(nav.X[j], 1), round(nav.Y[j], 1), round(nav.Z[j], 1)] for (j, d) in lst[:60]]
                                for sid, lst in wres["vis_by_spawn"].items()}
    timing["spawns"] = round(time.time() - t0, 2)
    # ---- per-cell layers for heatmaps --------------------------------------------------------
    cm = sres["cell"]
    result["cells"] = {
        "size": nav.cell,
        "all": {"x": [round(v, 2) for v in nav.X], "y": [round(v, 2) for v in nav.Y], "z": [round(v, 2) for v in nav.Z],
                "level": list(nav.LV),
                "width": [round(v, 1) for v in pres["width"]],
                "cover_distance": [None if v == float("inf") else round(v, 1) for v in pres["cover_distance"]],
                "region": pres["region_of"], "route_usage": pres["usage"], "spawn_time": spawn_time,
                "playable": [1 if (playable is None or playable[i]) else 0 for i in range(len(nav))]},
        "sample_index": samples, "sample_stride": stride,
        "sample": {k: [round(cm[k][i], 3) for i in samples] for k in ("sight_mean", "sight_max", "cover_frac", "headroom")},
        "vis_index": vis_samples, "vis_stride": vstride,
        "vis": {"exposure": [round(cm["exposure"][i], 3) for i in vis_samples]},
    }
    result["levels"] = nav.levels
    combat = opts.get("combat")
    if combat is None:
        combat = profile.get("genre") in COMBAT_GENRES
    if not combat:
        dropped = sum(1 for f in findings if f["type"] in COMBAT_ONLY)
        findings = [f for f in findings if f["type"] not in COMBAT_ONLY]
        if dropped:
            notes.append("%d combat-only finding(s) (sightlines, cover, spawn exposure, chokepoints) were not raised because the genre is '%s'. "
                         "The metrics are still reported; pass options {\"combat\": true} to raise them." % (dropped, profile.get("genre")))
    result["combat_findings"] = bool(combat)
    # the same problem can be reached by two passes: keep one record per (type, place)
    uniq, seen = [], set()
    for f in findings:
        key = (f["type"], tuple(round(v / 3.0) for v in f["pos"]) if f["pos"] else None)
        if key in seen:
            continue
        seen.add(key)
        uniq.append(f)
    findings = uniq
    result["findings"] = sort_findings(findings)
    sev = {}
    for f in findings:
        sev[f["severity"]] = sev.get(f["severity"], 0) + 1
    result["summary"] = {"findings_by_severity": sev, "findings": len(findings)}
    result["timing_seconds"] = timing
    stable = json.dumps({"m": result["metrics"], "f": [(f["type"], f["pos"], f["severity"]) for f in findings]}, sort_keys=True)
    result["fingerprint"] = hashlib.sha256(stable.encode()).hexdigest()[:16]
    return result
