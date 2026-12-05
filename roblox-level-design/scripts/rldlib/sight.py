"""Sightline, exposure and visibility-graph analysis (geometric visibility only).

Geometric visibility is NOT weapon effectiveness and NOT player behaviour: it says a
line exists, not that anyone will hold it. Thresholds come from the game profile.
"""
import math

from .findings import finding, cluster_points, centroid

INF = float("inf")


def directions(n):
    return [(math.cos(2 * math.pi * k / n), math.sin(2 * math.pi * k / n)) for k in range(n)]


def fans(nav, samples, arch, n_az=24, max_range=400.0, pitches=(0.0,)):
    """Radial ray fans per sample cell. Returns dict with eye / chest distance lists and headroom."""
    sc = nav.scene
    dirs = directions(n_az)
    eye_h, chest_h = arch["eye_height"], arch.get("chest_height", 2.5)
    eye, chest, head, up_max = {}, {}, {}, {}
    for i in samples:
        pe, pc = nav.pos(i, eye_h), nav.pos(i, chest_h)
        de, dc = [], []
        for (cx, sz) in dirs:
            h = sc.raycast(pe, (cx, 0.0, sz), max_range, "sight")
            de.append(h[0] if h else max_range)
            h = sc.raycast(pc, (cx, 0.0, sz), 12.0, "sight")
            dc.append(h[0] if h else 12.0)
        eye[i], chest[i] = de, dc
        h = sc.raycast(pe, (0.0, 1.0, 0.0), 200.0, "move")
        head[i] = (h[0] + eye_h) if h else 200.0
        if len(pitches) > 1:
            best = 0.0
            for pd in pitches:
                if pd == 0.0:
                    continue
                cp, sp = math.cos(math.radians(pd)), math.sin(math.radians(pd))
                for (cx, sz) in dirs[::2]:
                    h = sc.raycast(pe, (cx * cp, sp, sz * cp), max_range, "sight")
                    if h and h[0] > best:
                        best = h[0]
            up_max[i] = best
    return {"eye": eye, "chest": chest, "headroom": head, "pitched_max": up_max, "n_az": n_az, "max_range": max_range}


def visibility_graph(nav, samples, arch, fan, max_pairs_range=None):
    """Sampled visibility graph (VGA-style). sees[i] = set of sample cells whose body is visible from i's eye."""
    sc = nav.scene
    eye_h, chest_h = arch["eye_height"], arch.get("chest_height", 2.5)
    n_az = fan["n_az"]
    X, Y, Z = nav.X, nav.Y, nav.Z
    sees = {i: set() for i in samples}
    rays = 0
    slack = nav.cell * 2.5
    two_pi = 2 * math.pi
    for a_k, a in enumerate(samples):
        xa, ya, za = X[a], Y[a], Z[a]
        fa = fan["eye"][a]
        for b in samples[a_k + 1:]:
            dx, dz = X[b] - xa, Z[b] - za
            d = math.hypot(dx, dz)
            if max_pairs_range and d > max_pairs_range:
                continue
            dy = Y[b] - ya
            if abs(dy) < 2.0:
                # same storey: the horizontal fans already bound what can be seen
                ang = math.atan2(dz, dx) % two_pi
                k = ang / two_pi * n_az
                k0 = int(k) % n_az
                reach = max(fa[k0], fa[(k0 + 1) % n_az], fa[(k0 - 1) % n_az])
                if reach + slack < d:
                    continue
            rays += 1
            if sc.segment_clear((xa, ya + eye_h, za), (X[b], Y[b] + chest_h, Z[b]), "sight"):
                sees[a].add(b)
                if abs(dy) <= 3.0:
                    sees[b].add(a)
                    continue
            if abs(dy) > 3.0:
                rays += 1
                if sc.segment_clear((X[b], Y[b] + eye_h, Z[b]), (xa, ya + chest_h, za), "sight"):
                    sees[b].add(a)
    seen_by = {i: set() for i in samples}
    for a, s in sees.items():
        for b in s:
            seen_by[b].add(a)
    return {"sees": sees, "seen_by": seen_by, "rays": rays}


def far_sightlines(nav, samples, arch, min_dist, max_n=700, max_rays=160000):
    """Dedicated search for long lines: every pair of (thinned) samples at least min_dist apart is tested both
    ways, eye to body. The exposure graph uses fewer samples and would miss narrow long lines.
    Returns ([(dist, a, b)], rays, truncated)."""
    sc = nav.scene
    eye_h, chest_h = arch["eye_height"], arch.get("chest_height", 2.5)
    S = samples
    if len(S) > max_n:
        step = len(S) / float(max_n)
        S = [S[int(k * step)] for k in range(max_n)]
    X, Y, Z = nav.X, nav.Y, nav.Z
    out, rays = [], 0
    m2 = min_dist * min_dist
    truncated = False
    for k, a in enumerate(S):
        xa, ya, za = X[a], Y[a], Z[a]
        for b in S[k + 1:]:
            dx, dz = X[b] - xa, Z[b] - za
            d2 = dx * dx + dz * dz
            if d2 < m2:
                continue
            if rays >= max_rays:
                truncated = True
                break
            rays += 1
            if sc.segment_clear((xa, ya + eye_h, za), (X[b], Y[b] + chest_h, Z[b]), "sight"):
                out.append((math.sqrt(d2 + (Y[b] - ya) ** 2), a, b))
                continue
            rays += 1
            if sc.segment_clear((X[b], Y[b] + eye_h, Z[b]), (xa, ya + chest_h, za), "sight"):
                out.append((math.sqrt(d2 + (Y[b] - ya) ** 2), b, a))
        if truncated:
            break
    return out, rays, truncated


def analyse(nav, samples, vis_samples, profile, arch, fan, vg, far=None):
    """Per-cell metrics, summary metrics and findings."""
    c = profile["combat"]
    short_r, mid_r, long_r, max_sl = c["short_range"], c["mid_range"], c["long_range"], c["max_sightline"]
    n_az = fan["n_az"]
    X, Y, Z = nav.X, nav.Y, nav.Z
    cellm = {"sight_mean": {}, "sight_max": {}, "isovist_area": {}, "cover_frac": {}, "exposure": {}, "headroom": {}}
    dth = 2 * math.pi / n_az
    for i in samples:
        de = fan["eye"][i]
        cellm["sight_mean"][i] = sum(de) / n_az
        cellm["sight_max"][i] = max(de)
        cellm["isovist_area"][i] = sum(0.5 * d * d * dth for d in de)
        cellm["cover_frac"][i] = sum(1 for d in fan["chest"][i] if d < 8.0) / float(n_az)
        cellm["headroom"][i] = fan["headroom"][i]
    nvis = float(len(vis_samples)) or 1.0
    for i in vis_samples:
        cellm["exposure"][i] = len(vg["seen_by"][i]) / nvis
    findings = []
    # ---- longest player-to-player sightlines ------------------------------------------
    pairs = []
    for a in vis_samples:
        for b in vg["sees"][a]:
            if a < b or a not in vg["sees"][b]:
                d = math.sqrt((X[a] - X[b]) ** 2 + (Y[a] - Y[b]) ** 2 + (Z[a] - Z[b]) ** 2)
                pairs.append((d, a, b))
    n_graph_pairs = len(pairs)
    pairs.sort(reverse=True)
    bins = [0, 0, 0, 0]
    for (d, a, b) in pairs:
        bins[0 if d <= short_r else 1 if d <= mid_r else 2 if d <= long_r else 3] += 1
    tot = float(sum(bins)) or 1.0
    if far:
        pairs = sorted(pairs + far, reverse=True)   # long-line search only feeds the longest-sightline list
    longest = []
    for (d, a, b) in pairs:
        if len(longest) >= 8:
            break
        pa, pb = nav.pos(a), nav.pos(b)
        dup = False
        for L in longest:
            if (_near(pa, L["a"], 16) and _near(pb, L["b"], 16)) or (_near(pa, L["b"], 16) and _near(pb, L["a"], 16)):
                dup = True
                break
        if not dup:
            longest.append({"length": round(d, 1), "a": [round(v, 1) for v in pa], "b": [round(v, 1) for v in pb]})
    for L in longest:
        if L["length"] > max_sl:
            findings.append(finding(
                "long_sightline", "major" if L["length"] > 1.25 * max_sl else "minor", L["a"],
                "Unbroken %.0f-stud sightline (limit %.0f)" % (L["length"], max_sl),
                {"length": L["length"], "from": L["a"], "to": L["b"], "limit": max_sl},
                "Break the line with a wall segment, height change or an offset doorway near its midpoint (%s); keep a shorter angled line if long-range play is wanted here."
                % [round((L["a"][k] + L["b"][k]) / 2.0, 1) for k in range(3)],
                false_positive="Intended sniper lane? Then check both ends have cover and a flank that arrives in under one time-to-kill of exposure."))
    # ---- over-exposed positions -----------------------------------------------------------
    exp = cellm["exposure"]
    vals = sorted(exp.values())
    if vals:
        p50 = vals[len(vals) // 2]
        p90 = vals[int(len(vals) * 0.9)]
        hot = [i for i in vis_samples if exp[i] >= 0.45 and cellm["cover_frac"].get(i, 0) < 0.15]
        for grp in cluster_points(hot, lambda i: nav.pos(i), nav.cell * 6)[:6]:
            if len(grp) < 3:
                continue
            worst = max(grp, key=lambda i: exp[i])
            findings.append(finding(
                "exposed_area", "minor", nav.pos(worst),
                "Open area visible from %.0f%% of the map with no nearby cover" % (exp[worst] * 100),
                {"exposure": round(exp[worst], 3), "cells": len(grp), "centroid": [round(v, 1) for v in centroid([nav.pos(i) for i in grp])],
                 "map_median_exposure": round(p50, 3)},
                "Add 2-3 pieces of cover at varied heights, or make this a deliberate transit space with cover at both edges.",
                level=nav.LV[worst],
                false_positive="Small arenas are legitimately visible from most places; compare against the map median."))
    else:
        p50 = p90 = 0.0
    # ---- dominant elevated positions -----------------------------------------------------
    dom = []
    for i in vis_samples:
        s = vg["sees"][i]
        if len(s) < 0.30 * nvis or len(s) < 8:
            continue
        adv = Y[i] - sum(Y[j] for j in s) / len(s)
        if adv < 5.0:
            continue
        higher = sum(1 for j in vg["seen_by"][i] if Y[j] >= Y[i] - 1.0)
        dom.append((i, adv, len(s) / nvis, higher))
    for grp in cluster_points([d[0] for d in dom], lambda i: nav.pos(i), nav.cell * 6)[:5]:
        best = max(grp, key=lambda i: len(vg["sees"][i]))
        rec = [d for d in dom if d[0] == best][0]
        contested = rec[3] >= 2
        findings.append(finding(
            "dominant_position", "minor" if contested else "major", nav.pos(best),
            "Elevated position overlooks %.0f%% of the map from %.0f studs above its targets" % (rec[2] * 100, rec[1]),
            {"sees_fraction": round(rec[2], 3), "height_advantage": round(rec[1], 1),
             "equal_or_higher_positions_with_line_on_it": rec[3], "cover_frac": round(cellm["cover_frac"].get(best, 0), 2)},
            "Give it counterplay: a second access route, a sightline onto it from equal height, reduced cover on top, or a shorter view cone."
            if not contested else "Counterplay exists (other high positions see it); verify access time in the traversal table.",
            level=nav.LV[best],
            false_positive="A power position is fine when it is contestable and costs time to reach."))
    area_w = [cellm["sight_mean"][i] for i in samples]
    n_s = float(len(samples)) or 1.0
    metrics = {
        "sight.longest": longest[0]["length"] if longest else 0.0,
        "sight.mean_of_mean": round(sum(area_w) / n_s, 1) if samples else 0.0,
        "sight.share_short": round(bins[0] / tot, 3),
        "sight.share_mid": round(bins[1] / tot, 3),
        "sight.share_long": round(bins[2] / tot, 3),
        "sight.share_over_long": round(bins[3] / tot, 3),
        "sight.close_quarters_area_share": round(sum(1 for v in area_w if v <= short_r) / n_s, 3),
        "sight.open_area_share": round(sum(1 for i in samples if cellm["sight_max"][i] >= long_r) / n_s, 3),
        "sight.exposure_median": round(p50, 3),
        "sight.exposure_p90": round(p90, 3),
        "sight.dominant_positions": sum(1 for f in findings if f["type"] == "dominant_position" and f["severity"] == "major"),
        "sight.over_limit_sightlines": sum(1 for f in findings if f["type"] == "long_sightline"),
        "sight.indoor_area_share": round(sum(1 for i in samples if fan["headroom"][i] < 14.0) / n_s, 3),
    }
    return {"cell": cellm, "longest": longest, "metrics": metrics, "findings": findings,
            "pairs_visible": n_graph_pairs}


def _near(a, b, r):
    return (a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2 <= r * r
