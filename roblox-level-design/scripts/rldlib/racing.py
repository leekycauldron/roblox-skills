"""Racing-track analysis on a point-mass vehicle model.

Everything here is an ANALYTICAL ESTIMATE ("track-model"). Roblox vehicle chassis, skating
controllers and drift systems differ widely: calibrate top_speed / accel / brake / lateral_accel
from the real vehicle (see workflows/audit.md) and validate lap times in Play mode.
"""
import math

from .findings import finding

INF = float("inf")
VEHICLE_DEFAULT = {"top_speed": 80.0, "accel": 40.0, "brake": 80.0, "lateral_accel": 60.0, "width": 6.0, "length": 9.0,
                   "drift": False, "offroad_factor": 0.6, "reaction_seconds": 1.0}


def vehicle_of(profile):
    v = dict(VEHICLE_DEFAULT)
    a = profile["archetypes"][0]
    if a.get("vehicle"):
        v.update(a["vehicle"])
    else:
        sp = float(a.get("sprint_speed") or a["walk_speed"])
        v.update({"top_speed": sp, "accel": sp * 2.0, "brake": sp * 4.0, "lateral_accel": sp * 3.0, "width": 2 * a["radius"], "length": 2.0})
    return v


def _catmull(p0, p1, p2, p3, t):
    t2, t3 = t * t, t * t * t
    return tuple(0.5 * ((2 * p1[k]) + (-p0[k] + p2[k]) * t + (2 * p0[k] - 5 * p1[k] + 4 * p2[k] - p3[k]) * t2
                        + (-p0[k] + 3 * p1[k] - 3 * p2[k] + p3[k]) * t3) for k in range(3))


def resample(points, closed=True, ds=4.0):
    """Smooth (Catmull-Rom) and resample a centreline at ~ds stud spacing."""
    pts = [tuple(float(v) for v in p) for p in points]
    n = len(pts)
    if n < 3:
        raise ValueError("a track centreline needs at least 3 points")
    dense = []
    segs = n if closed else n - 1
    for i in range(segs):
        if closed:
            p0, p1, p2, p3 = pts[(i - 1) % n], pts[i], pts[(i + 1) % n], pts[(i + 2) % n]
        else:
            p0, p1, p2, p3 = pts[max(i - 1, 0)], pts[i], pts[i + 1], pts[min(i + 2, n - 1)]
        L = math.dist(p1, p2)
        steps = max(2, int(L / 1.0))
        for k in range(steps):
            dense.append(_catmull(p0, p1, p2, p3, k / float(steps)))
    if not closed:
        dense.append(pts[-1])
    out = [dense[0]]
    acc = 0.0
    loop = dense + ([dense[0]] if closed else [])
    for a, b in zip(loop, loop[1:]):
        seg = math.dist(a, b)
        while acc + seg >= ds:
            t = (ds - acc) / seg
            a = tuple(a[k] + (b[k] - a[k]) * t for k in range(3))
            out.append(a)
            seg = math.dist(a, b)
            acc = 0.0
        acc += seg
    if closed and math.dist(out[-1], out[0]) < ds * 0.5:
        out.pop()
    return out


class Track:
    def __init__(self, layout, profile, ds=4.0):
        t = layout.track or {}
        if not t.get("centerline"):
            t = dict(t, centerline=centerline_from_layout(layout))
        self.closed = bool(t.get("closed", True))
        self.P = resample(t["centerline"], self.closed, ds)
        # follow the driving surface (ramps, bridges) instead of the authored height
        sc = layout.scene
        if sc.elements:
            snapped = []
            for p in self.P:
                ys = [y for (y, nrm, e) in sc.column_surfaces(p[0], p[2])
                      if e.kind in ("road", "ramp", "floor", "platform", "terrain", "bridge") and y <= p[1] + 14.0]
                snapped.append((p[0], max(ys) if ys else p[1], p[2]))
            self.P = snapped
        n = self.n = len(self.P)
        self.ds = [math.dist(self.P[i], self.P[(i + 1) % n]) for i in range(n)]
        if not self.closed:
            self.ds[-1] = 0.0
        self.S = [0.0] * n
        for i in range(1, n):
            self.S[i] = self.S[i - 1] + self.ds[i - 1]
        self.length = self.S[-1] + self.ds[-1]
        w = t.get("width", 30.0)
        if isinstance(w, (list, tuple)):
            m = len(w)
            self.W = [float(w[min(m - 1, int(i * m / float(n)))]) for i in range(n)]
        else:
            self.W = [float(w)] * n
        self.T, self.N, self.K = [], [], []
        k = 2
        for i in range(n):
            a, b = self.P[self._i(i - 1)], self.P[self._i(i + 1)]
            dx, dz = b[0] - a[0], b[2] - a[2]
            L = math.hypot(dx, dz) or 1.0
            self.T.append((dx / L, dz / L))
            self.N.append((-dz / L, dx / L))
        for i in range(n):
            self.K.append(_menger(self.P[self._i(i - k)], self.P[i], self.P[self._i(i + k)]))
        self.K = _smooth(self.K, self.closed)
        self.layout, self.profile, self.veh = layout, profile, vehicle_of(profile)

    def _i(self, i):
        return i % self.n if self.closed else max(0, min(self.n - 1, i))

    def project(self, p):
        """Nearest centreline sample to a world point: (index, lateral distance)."""
        best, bd = 0, INF
        for i, q in enumerate(self.P):
            d = (q[0] - p[0]) ** 2 + (q[2] - p[2]) ** 2
            if d < bd:
                best, bd = i, d
        return best, math.sqrt(bd)

    def forward(self, i, j):
        """Distance driving forward from sample i to sample j."""
        d = self.S[j] - self.S[i]
        return d if d >= 0 or not self.closed else d + self.length


def _menger(a, b, c):
    """Signed curvature (1/studs) in the XZ plane; positive = turning towards +normal."""
    x1, z1, x2, z2 = b[0] - a[0], b[2] - a[2], c[0] - b[0], c[2] - b[2]
    cross = x1 * z2 - z1 * x2
    la, lb, lc = math.hypot(x1, z1), math.hypot(x2, z2), math.hypot(c[0] - a[0], c[2] - a[2])
    den = la * lb * lc
    return 2.0 * cross / den if den > 1e-9 else 0.0


def centerline_from_layout(layout):
    """Fallback centreline: checkpoints in index order, else road segments chained end to end."""
    cps = sorted(layout.of_kind("checkpoint"), key=lambda m: m.get("index", 0))
    if len(cps) >= 4:
        return [m["pos"] for m in cps]
    roads = [e for e in layout.elements if e.kind == "road" or "Track" in e.tags]
    if len(roads) < 3:
        raise ValueError("no track: provide layout.track.centerline, >= 4 checkpoints, or road elements tagged Track")
    segs = []
    for e in roads:
        axis = 0 if e.size[0] >= e.size[2] else 2
        d = e.to_world_dir((1.0, 0, 0) if axis == 0 else (0, 0, 1.0))
        h = e.size[axis] / 2.0
        top = e.top
        segs.append(((e.pos[0] - d[0] * h, top, e.pos[2] - d[2] * h), (e.pos[0] + d[0] * h, top, e.pos[2] + d[2] * h)))
    chain = [segs[0][0], segs[0][1]]
    left = segs[1:]
    while left:
        end = chain[-1]
        k = min(range(len(left)), key=lambda q: min(math.dist(end, left[q][0]), math.dist(end, left[q][1])))
        a, b = left.pop(k)
        chain.append(b if math.dist(end, a) <= math.dist(end, b) else a)
    return chain


def speed_profile(tr, K=None, ds=None, closed=None):
    v = tr.veh
    K = K if K is not None else tr.K
    ds = ds if ds is not None else tr.ds
    closed = tr.closed if closed is None else closed
    n = len(K)
    lim = [min(v["top_speed"], math.sqrt(v["lateral_accel"] / abs(k)) if abs(k) > 1e-6 else v["top_speed"]) for k in K]
    sp = list(lim)
    if not closed:
        sp[0] = min(sp[0], v["top_speed"] * 0.0 + 1.0)
    for _ in range(2 if closed else 1):
        for i in range(n if closed else n - 1):
            j = (i + 1) % n
            sp[j] = min(sp[j], lim[j], math.sqrt(sp[i] ** 2 + 2.0 * v["accel"] * ds[i]))
        for i in range(n - 1, -1 if closed else 0, -1):
            j = (i - 1) % n
            sp[j] = min(sp[j], math.sqrt(sp[i] ** 2 + 2.0 * v["brake"] * ds[j]))
    t = 0.0
    for i in range(n if closed else n - 1):
        j = (i + 1) % n
        t += ds[i] / max(0.5 * (sp[i] + sp[j]), 0.5)
    return sp, lim, t


def _smooth(vals, closed, w=3):
    n = len(vals)
    out = []
    for i in range(n):
        acc, cnt = 0.0, 0
        for d in range(-w, w + 1):
            j = i + d
            if closed:
                j %= n
            elif j < 0 or j >= n:
                continue
            acc += vals[j]
            cnt += 1
        out.append(acc / cnt)
    return out


def racing_line(tr, iters=500):
    """Minimum-curvature line (estimate): relax the bending energy of the path inside the track limits.

    Each point moves along the track normal towards (-p[i-2] + 4p[i-1] + 4p[i+1] - p[i+2]) / 6, the
    stationary point of the summed squared second differences, which produces outside-apex-outside lines.
    """
    n = tr.n
    margin = tr.veh["width"] / 2.0 + 1.0
    off = [0.0] * n

    def pt(i):
        i = tr._i(i)
        return tr.P[i][0] + tr.N[i][0] * off[i], tr.P[i][2] + tr.N[i][1] * off[i]

    for _ in range(iters):
        for i in range(n):
            if not tr.closed and (i < 2 or i > n - 3):
                continue
            a2, a1, b1, b2 = pt(i - 2), pt(i - 1), pt(i + 1), pt(i + 2)
            mx = (-a2[0] + 4 * a1[0] + 4 * b1[0] - b2[0]) / 6.0
            mz = (-a2[1] + 4 * a1[1] + 4 * b1[1] - b2[1]) / 6.0
            want = (mx - tr.P[i][0]) * tr.N[i][0] + (mz - tr.P[i][2]) * tr.N[i][1]
            lim = max(0.0, tr.W[i] / 2.0 - margin)
            off[i] = max(-lim, min(lim, off[i] + 0.6 * (want - off[i])))
    line = [(tr.P[i][0] + tr.N[i][0] * off[i], tr.P[i][1], tr.P[i][2] + tr.N[i][1] * off[i]) for i in range(n)]
    K = _smooth([_menger(line[tr._i(i - 2)], line[i], line[tr._i(i + 2)]) for i in range(n)], tr.closed)
    ds = [math.dist(line[i], line[(i + 1) % n]) for i in range(n)]
    if not tr.closed:
        ds[-1] = 0.0
    return line, off, K, ds


def corners(tr, K=None):
    K = K or tr.K
    n = tr.n
    thr = 1.0 / 400.0
    out, i = [], 0
    start = 0
    if tr.closed:
        while start < n and abs(K[start]) > thr:
            start += 1
        if start == n:
            start = 0
    idxs = [(start + q) % n for q in range(n)] if tr.closed else list(range(n))
    cur = None
    for i in idxs:
        k = K[i]
        if abs(k) > thr:
            sgn = 1 if k > 0 else -1
            if cur and cur["sign"] == sgn:
                cur["idx"].append(i)
            else:
                if cur:
                    out.append(cur)
                cur = {"sign": sgn, "idx": [i]}
        elif cur:
            out.append(cur)
            cur = None
    if cur:
        out.append(cur)
    res = []
    for c in out:
        ang = abs(sum(K[i] * tr.ds[i] for i in c["idx"]))
        if ang < math.radians(12):
            continue
        apex = max(c["idx"], key=lambda i: abs(K[i]))
        rmin = 1.0 / abs(K[apex])
        deg = math.degrees(ang)
        kind = "hairpin" if deg >= 150 else "tight" if rmin < 4 * tr.veh["width"] else "sweeper" if rmin > 12 * tr.veh["width"] else "medium"
        res.append({"start": c["idx"][0], "end": c["idx"][-1], "apex": apex, "apex_pos": [round(v, 1) for v in tr.P[apex]],
                    "angle_deg": round(deg, 1), "min_radius": round(rmin, 1), "direction": "left" if c["sign"] < 0 else "right",
                    "length": round(sum(tr.ds[i] for i in c["idx"]), 1), "kind": kind})
    for a, b in zip(res, res[1:]):
        if a["direction"] != b["direction"] and tr.forward(a["end"], b["start"]) < 3 * tr.veh["length"]:
            a["chicane_with_next"] = True
    return res


def simulate_jump(tr, scene, takeoff, heading, angle_deg, speed, g, dt=1.0 / 120.0):
    """Ballistic flight until the first collision. Returns dict or None (fell out of the world)."""
    hx, hz = heading[0], heading[2] if len(heading) == 3 else heading[1]
    L = math.hypot(hx, hz) or 1.0
    hx, hz = hx / L, hz / L
    th = math.radians(angle_deg)
    vx, vy, vz = speed * math.cos(th) * hx, speed * math.sin(th), speed * math.cos(th) * hz
    p = (takeoff[0], takeoff[1] + 0.5, takeoff[2])
    path = [p]
    t = 0.0
    apex = p[1]
    while t < 12.0:
        q = (p[0] + vx * dt, p[1] + vy * dt - 0.5 * g * dt * dt, p[2] + vz * dt)
        d = (q[0] - p[0], q[1] - p[1], q[2] - p[2])
        seg = math.sqrt(d[0] ** 2 + d[1] ** 2 + d[2] ** 2)
        if seg > 1e-9 and t > 0.05:
            hit = scene.raycast(p, (d[0] / seg, d[1] / seg, d[2] / seg), seg, "move")
            if hit:
                hp = (p[0] + d[0] / seg * hit[0], p[1] + d[1] / seg * hit[0], p[2] + d[2] / seg * hit[0])
                vyn = vy - g * dt * (hit[0] / seg)
                n = hit[2]
                vmag = math.sqrt(vx * vx + vyn * vyn + vz * vz)
                into = -(vx * n[0] + vyn * n[1] + vz * n[2])
                path.append(hp)
                return {"landing": hp, "air_time": round(t, 2), "distance": round(math.hypot(hp[0] - takeoff[0], hp[2] - takeoff[2]), 1),
                        "apex_height": round(apex - takeoff[1], 1), "impact_speed": round(vmag, 1),
                        "impact_normal_speed": round(max(into, 0.0), 1), "surface_normal_y": round(n[1], 2),
                        "surface": hit[1].id, "surface_kind": hit[1].kind, "path": path, "velocity": (vx, vyn, vz)}
        vy -= g * dt
        p = q
        apex = max(apex, p[1])
        t += dt
        if len(path) < 400 and int(t / dt) % 6 == 0:
            path.append(p)
        if p[1] < scene.min[1] - 200:
            break
    return None


def analyse(layout, profile, opts=None):
    opts = opts or {}
    tr = Track(layout, profile, ds=float(opts.get("ds", 4.0)))
    veh = tr.veh
    g = profile["world"]["gravity"]
    scene = layout.scene
    findings = []
    sp_c, lim_c, t_c = speed_profile(tr)
    line, off, K_l, ds_l = racing_line(tr)
    sp, lim, t_l = speed_profile(tr, K_l, ds_l)
    cs = corners(tr)
    n = tr.n
    vt = veh["top_speed"]

    # ---- width ----------------------------------------------------------------------------------
    ratio = [w / veh["width"] for w in tr.W]
    imin = min(range(n), key=lambda i: ratio[i])
    need = float(opts.get("min_width_vehicles", 3.0))
    if ratio[imin] < need:
        findings.append(finding(
            "narrow_track", "major" if ratio[imin] < 2.0 else "minor", tr.P[imin],
            "Track is %.1f vehicle-widths wide here (%.0f studs)" % (ratio[imin], tr.W[imin]),
            {"width": tr.W[imin], "vehicle_width": veh["width"], "ratio": round(ratio[imin], 2), "target_ratio": need},
            "Widen to >= %.0f studs for side-by-side racing, or make it a short deliberate pinch after a wide braking zone." % (need * veh["width"]),
            method="track-model"))

    # ---- braking zones / overtaking --------------------------------------------------------------
    zones, i = [], 0
    while i < n:
        j = i
        # a braking zone may contain a sample or two of coasting
        while j < n - 1 and (sp[(j + 1) % n] < sp[j] - 1e-6 or (j > i and sp[min(j + 3, n - 1)] < sp[j] - 0.5)):
            j += 1
        if j > i:
            dv = sp[i] - sp[j]
            if dv >= 0.15 * vt:
                # full-throttle run before the zone
                k, run = i, 0.0
                while run < tr.length and sp[tr._i(k - 1)] <= sp[tr._i(k)] + 1e-6 and abs(tr.K[tr._i(k - 1)]) < 1.0 / 120.0:
                    k = tr._i(k - 1)
                    run += tr.ds[k]
                    if k == i:
                        break
                w_entry = tr.W[j]
                zones.append({"start": i, "end": j, "pos": [round(v, 1) for v in tr.P[i]], "entry_speed": round(sp[i], 1),
                              "exit_speed": round(sp[j], 1), "length": round(tr.forward(i, j), 1), "straight_before": round(run, 1),
                              "width": w_entry, "overtaking": bool(dv >= 0.25 * vt and run >= 1.5 * vt and w_entry >= 2.5 * veh["width"])})
            i = j + 1
        else:
            i += 1
    overtakes = [z for z in zones if z["overtaking"]]
    if not overtakes:
        findings.append(finding(
            "no_overtaking", "major", tr.P[0], "No overtaking zone: no heavy braking point follows a long, wide straight",
            {"braking_zones": len(zones), "top_speed": vt, "rule": "speed drop >= 25% of top speed, >= 1.5 s of flat-out running before it, >= 2.5 vehicle widths"},
            "Add a long straight into a tight corner (hairpin or <= 90 degree medium corner) with a wide entry.", method="track-model",
            false_positive="Item-based or drafting-based passing is not modelled; boost pads and alternate lines also create passes."))

    # ---- drifting ---------------------------------------------------------------------------------
    drift = [c for c in cs if c["angle_deg"] >= 60 and c["length"] >= 0.8 * min(lim_c[c["apex"]], vt)]
    if veh.get("drift") and len(drift) < 2:
        findings.append(finding(
            "few_drift_corners", "minor", tr.P[0], "%d corner(s) long enough to hold a drift" % len(drift),
            {"corners": len(cs), "drift_corners": len(drift), "rule": ">= 60 degrees and >= 0.8 s at corner speed"},
            "Add sustained 90-180 degree corners with constant or opening radius; chain two with a short straight for drift-boost rhythm.",
            method="track-model"))

    # ---- jumps ----------------------------------------------------------------------------------
    jumps = []
    for m in layout.of_kind("jump"):
        i0, lat = tr.project(m["pos"])
        ang = float(m.get("ramp_angle", 20.0))
        heading = m.get("heading") or (tr.T[i0][0], 0.0, tr.T[i0][1])
        v_fast = float(m.get("speed") or sp[i0])
        v_slow = float(m.get("min_speed") or max(0.55 * v_fast, 0.35 * vt))
        rec = {"id": m["id"], "pos": m["pos"], "ramp_angle": ang, "speeds": {"slow": round(v_slow, 1), "fast": round(v_fast, 1)}, "cases": {}, "problems": []}
        for name, v in (("slow", v_slow), ("fast", v_fast)):
            r = simulate_jump(tr, scene, m["pos"], heading, ang, v, g)
            if r is None:
                rec["cases"][name] = None
                rec["problems"].append("%s speed (%.0f): never lands (falls out of the world)" % (name, v))
                continue
            j, latj = tr.project(r["landing"])
            run = scene.raycast((r["landing"][0], r["landing"][1] + 2.0, r["landing"][2]),
                                _unit_xz(r["velocity"]), 400.0, "move")
            clear = run[0] if run else 400.0
            hv = math.hypot(r["velocity"][0], r["velocity"][2])
            stop_need = hv * veh["reaction_seconds"]
            case = {k: r[k] for k in ("air_time", "distance", "apex_height", "impact_speed", "impact_normal_speed", "surface", "surface_kind")}
            case.update({"landing": [round(q, 1) for q in r["landing"]], "lateral_offset": round(latj, 1), "clear_run_after": round(clear, 1),
                         "needed_run": round(stop_need, 1), "path": [[round(q, 1) for q in p] for p in r["path"][::3] + [r["path"][-1]]]})
            rec["cases"][name] = case
            if latj > tr.W[j] / 2.0:
                rec["problems"].append("%s speed: lands %.0f studs off the centreline (track half-width %.0f)" % (name, latj, tr.W[j] / 2.0))
            if r["surface_kind"] not in ("road", "ramp", "floor", "platform", "terrain"):
                rec["problems"].append("%s speed: lands on '%s' (%s), not driving surface" % (name, r["surface"], r["surface_kind"]))
            if clear < stop_need:
                rec["problems"].append("%s speed: only %.0f studs clear after landing; %.0f needed for a %.1f s reaction" % (name, clear, stop_need, veh["reaction_seconds"]))
            hard = math.sqrt(2.0 * g * float(opts.get("max_landing_drop", 24.0)))
            if r["impact_normal_speed"] > hard:
                rec["problems"].append("%s speed: hard landing (%.0f studs/s into the surface, like a %.0f-stud fall)"
                                       % (name, r["impact_normal_speed"], r["impact_normal_speed"] ** 2 / (2.0 * g)))
            ls, ll = m.get("landing_start"), m.get("landing_length")
            if ls and ll:
                hu = _unit_xz(heading)
                along = (r["landing"][0] - ls[0]) * hu[0] + (r["landing"][2] - ls[2]) * hu[2]
                case["landing_zone_offset"] = round(along, 1)
                if along < 0:
                    rec["problems"].append("%s speed: lands %.0f studs short of the landing zone" % (name, -along))
                elif along > ll:
                    rec["problems"].append("%s speed: overshoots the landing zone by %.0f studs" % (name, along - ll))
        if ang > float(opts.get("max_ramp_angle", 30.0)):
            rec["problems"].append("ramp angle %.0f degrees exceeds %.0f" % (ang, float(opts.get("max_ramp_angle", 30.0))))
        jumps.append(rec)
        if rec["problems"]:
            findings.append(finding(
                "unsafe_jump", "major", m["pos"], "Jump '%s': %s" % (m["id"], rec["problems"][0]),
                {"problems": rec["problems"], "ramp_angle": ang, "speeds": rec["speeds"],
                 "cases": {k: ({q: v for q, v in c.items() if q != "path"} if c else None) for k, c in rec["cases"].items()}},
                "Lower the ramp angle, lengthen/widen the landing zone so both the slowest and fastest arcs land on it, and keep at least %.1f s of clear road after touchdown."
                % veh["reaction_seconds"], method="track-model",
                false_positive="Air control, boost pads and suspension are not modelled: confirm with a Play-mode jump test at min and max speed."))

    # ---- checkpoints ------------------------------------------------------------------------------
    cps = sorted(layout.of_kind("checkpoint"), key=lambda m: m.get("index", 0))
    cp_rows = []
    for m in cps:
        i, lat = tr.project(m["pos"])
        row = {"id": m["id"], "index": m.get("index"), "s": round(tr.S[i], 1), "i": i, "lateral": round(lat, 1),
               "width": m.get("width"), "track_width": tr.W[i]}
        cp_rows.append(row)
        if lat > tr.W[i] / 2.0 + 4.0:
            findings.append(finding(
                "checkpoint_off_track", "major", m["pos"], "Checkpoint '%s' is %.0f studs from the track centreline" % (m["id"], lat),
                {"lateral_distance": round(lat, 1), "track_half_width": tr.W[i] / 2.0}, "Move it onto the track and span the full width.",
                method="track-model", confidence="high"))
            row["off_track"] = True
        elif m.get("width") is not None and float(m["width"]) < tr.W[i] - 1.0:
            findings.append(finding(
                "checkpoint_narrow", "major", m["pos"], "Checkpoint '%s' gate is %.0f wide on a %.0f-stud track: it can be driven around"
                % (m["id"], float(m["width"]), tr.W[i]),
                {"gate_width": float(m["width"]), "track_width": tr.W[i]}, "Widen the trigger past both track edges (and above jump height).",
                method="track-model", confidence="high"))
        if m.get("yaw") is not None:
            ty = math.degrees(math.atan2(-tr.T[i][1], tr.T[i][0]))
            dyaw = abs((float(m["yaw"]) - ty + 180) % 360 - 180)
            if 45 < dyaw < 135:
                findings.append(finding("checkpoint_facing", "info", m["pos"], "Checkpoint '%s' is turned %.0f degrees from the track direction" % (m["id"], dyaw),
                                        {"yaw": m["yaw"], "track_yaw": round(ty, 1)}, "Align respawn facing with the track direction.", method="track-model"))
    on = [r for r in cp_rows if not r.get("off_track")]
    if len(on) >= 3:
        # order must be a single forward lap (allow one wrap)
        wraps = sum(1 for a, b in zip(on, on[1:] + on[:1]) if b["s"] < a["s"])
        if wraps > 1:
            bad = [b for a, b in zip(on, on[1:]) if b["s"] < a["s"]]
            findings.append(finding(
                "checkpoint_order", "critical", tr.P[bad[0]["i"]] if bad else tr.P[0],
                "Checkpoint indices do not follow the track direction (out of order near '%s')" % (bad[0]["id"] if bad else "?"),
                {"sequence": [(r["id"], r["index"], r["s"]) for r in on]}, "Renumber checkpoints in driving order.", method="track-model", confidence="high"))
    gaps = []
    if on:
        ss = sorted(on, key=lambda r: r["s"])
        for a, b in zip(ss, ss[1:] + (ss[:1] if tr.closed else [])):
            d = tr.forward(a["i"], b["i"]) if a is not b else tr.length
            tgap = sum(tr.ds[tr._i(a["i"] + q)] / max(sp[tr._i(a["i"] + q)], 1.0) for q in range(int(round(d / (tr.length / n)))))
            gaps.append((tgap, a, b))
        worst = max(gaps, key=lambda q: q[0])
        max_gap = float(opts.get("max_checkpoint_gap_seconds", 12.0))
        if worst[0] > max_gap:
            findings.append(finding(
                "checkpoint_gap", "minor", tr.P[worst[1]["i"]], "%.0f s between checkpoints '%s' and '%s' at racing speed" % (worst[0], worst[1]["id"], worst[2]["id"]),
                {"seconds": round(worst[0], 1), "limit": max_gap}, "Add a checkpoint so a mistake costs under ~%.0f s of progress." % max_gap, method="track-model"))
    elif tr.length > 200:
        findings.append(finding("checkpoint_missing", "major", tr.P[0], "No checkpoints on the track", {}, "Add ordered full-width checkpoints.", method="track-model"))

    # ---- shortcuts --------------------------------------------------------------------------------
    cp_idx = sorted(r["i"] for r in on)
    cuts = []
    min_skip = max(80.0, 0.08 * tr.length)
    step = max(1, n // 160)
    for i in range(0, n, step):
        for j in range(0, n, step):
            if i == j:
                continue
            fwd = tr.forward(i, j) if tr.closed else tr.S[j] - tr.S[i]
            if fwd < min_skip or fwd > 0.75 * tr.length:
                continue
            de = math.hypot(tr.P[i][0] - tr.P[j][0], tr.P[i][2] - tr.P[j][2])
            cut_max = float(opts.get("max_cut", 1.5)) * (tr.W[i] + tr.W[j]) / 2.0
            if de > cut_max:
                continue
            a = (tr.P[i][0], tr.P[i][1] + 2.0, tr.P[i][2])
            b = (tr.P[j][0], tr.P[j][1] + 2.0, tr.P[j][2])
            if abs(a[1] - b[1]) > 6.0 or not scene.segment_clear(a, b, "move"):
                continue
            # the ground between them must exist
            mid = ((a[0] + b[0]) / 2.0, max(a[1], b[1]) + 2.0, (a[2] + b[2]) / 2.0)
            if not scene.raycast(mid, (0.0, -1.0, 0.0), 12.0, "move"):
                continue
            v_avg = fwd / max(sum(tr.ds[tr._i(i + q)] / max(sp[tr._i(i + q)], 1.0) for q in range(int(fwd / (tr.length / n)))), 0.1)
            saved = fwd / v_avg - de / max(veh["offroad_factor"] * v_avg, 1.0)
            if saved < 2.0:
                continue
            skipped = [c for c in cp_idx if 0 < tr.forward(i, c) < fwd] if tr.closed else [c for c in cp_idx if i < c < j]
            cuts.append({"from": i, "to": j, "saved": saved, "cut_length": de, "skipped_track": fwd, "checkpoints_skipped": len(skipped)})
    cuts.sort(key=lambda c: (c["checkpoints_skipped"] > 0, -c["saved"]))
    reported = []
    for c in cuts:
        pa = tr.P[c["from"]]
        if any(math.dist(pa, tr.P[r["from"]]) < 60 for r in reported):
            continue
        reported.append(c)
        if len(reported) >= 4:
            break
    for c in reported:
        pa, pb = tr.P[c["from"]], tr.P[c["to"]]
        mid = [(pa[k] + pb[k]) / 2.0 for k in range(3)]
        prot = c["checkpoints_skipped"] > 0
        findings.append(finding(
            "track_shortcut", "minor" if prot else "major", mid,
            ("Cut of %.0f studs skips %.0f studs of track (~%.1f s)" % (c["cut_length"], c["skipped_track"], c["saved"]))
            + ("; only checkpoint order prevents it" if prot else " and misses no checkpoint"),
            {"from": [round(v, 1) for v in pa], "to": [round(v, 1) for v in pb], "seconds_saved": round(c["saved"], 1),
             "cut_length": round(c["cut_length"], 1), "skipped_track": round(c["skipped_track"], 1), "checkpoints_skipped": c["checkpoints_skipped"]},
            "Put a wall, drop or slow surface between the two sections" + ("." if prot else ", or add a mandatory checkpoint in the skipped section."),
            method="track-model",
            false_positive="An intended risk/reward shortcut: then it should cost something (narrow, off-road, needs a boost) and save a bounded amount."))

    # ---- sight distance at speed -------------------------------------------------------------------
    blind = []
    cam_up = float(opts.get("camera_height", 5.0))
    jump_pos = [m["pos"] for m in layout.of_kind("jump")]
    for i in range(0, n, max(1, n // 120)):
        needd = sp[i] * veh["reaction_seconds"]
        if any(math.hypot(tr.P[i][0] - jp[0], tr.P[i][2] - jp[2]) < max(60.0, 2.2 * needd) for jp in jump_pos):
            continue  # a jump lip always hides its landing; jumps are judged by the trajectory check instead
        seen = 0.0
        q = i
        while seen < max(needd * 2.0, 60.0):
            q2 = tr._i(q + 2)
            if q2 == q:
                break
            if not scene.segment_clear((tr.P[i][0], tr.P[i][1] + cam_up, tr.P[i][2]), (tr.P[q2][0], tr.P[q2][1] + 1.5, tr.P[q2][2]), "sight"):
                break
            seen += tr.ds[q] + tr.ds[tr._i(q + 1)]
            q = q2
        if seen < needd:
            blind.append((i, seen, needd))
    if blind:
        i, seen, needd = min(blind, key=lambda b: b[1] / b[2])
        findings.append(finding(
            "blind_section", "minor", tr.P[i], "Only %.0f studs of track visible at %.0f studs/s (%.0f needed for a %.1f s reaction)"
            % (seen, sp[i], needd, veh["reaction_seconds"]),
            {"visible": round(seen, 1), "needed": round(needd, 1), "speed": round(sp[i], 1), "sections": len(blind)},
            "Open the inside of the corner, lower the crest, or signpost the turn early with chevrons / a landmark on the outside.",
            method="track-model", false_positive="Third-person cameras see over low walls; set camera_height to the real camera."))

    straights = _straights(tr)
    recov = max([g_[0] for g_ in gaps], default=None)
    metrics = {
        "track.length": round(tr.length, 1),
        "track.lap_seconds_centerline": round(t_c, 2),
        "track.lap_seconds_racing_line": round(t_l, 2),
        "track.corners": len(cs),
        "track.hairpins": sum(1 for c in cs if c["kind"] == "hairpin"),
        "track.longest_straight": round(max(straights or [0.0]), 1),
        "track.full_throttle_share": round(sum(tr.ds[i] for i in range(n) if sp[i] >= 0.97 * vt) / tr.length, 3),
        "track.min_width_ratio": round(ratio[imin], 2),
        "track.overtaking_zones": len(overtakes),
        "track.drift_corners": len(drift),
        "track.jumps": len(jumps),
        "track.jumps_unsafe": sum(1 for j in jumps if j["problems"]),
        "track.checkpoints": len(cps),
        "track.checkpoint_issues": sum(1 for f in findings if f["type"].startswith("checkpoint_") and f["severity"] != "info"),
        "track.max_checkpoint_gap_seconds": round(recov, 1) if recov is not None else None,
        "track.shortcuts_unprotected": sum(1 for f in findings if f["type"] == "track_shortcut" and f["severity"] == "major"),
        "track.shortcuts": sum(1 for f in findings if f["type"] == "track_shortcut"),
        "track.blind_sections": len(blind),
    }
    return {
        "metrics": metrics, "findings": findings, "corners": cs, "braking_zones": zones, "jumps": jumps, "checkpoints": cp_rows,
        "vehicle": veh,
        "centerline": [[round(v, 1) for v in p] for p in tr.P], "racing_line": [[round(v, 1) for v in p] for p in line],
        "speed": [round(v, 1) for v in sp], "curvature": [round(k, 5) for k in tr.K], "width": tr.W, "closed": tr.closed,
    }


def _unit_xz(v):
    x, z = v[0], v[2] if len(v) > 2 else v[1]
    L = math.hypot(x, z) or 1.0
    return (x / L, 0.0, z / L)


def _straights(tr):
    out, run = [], 0.0
    for i in range(tr.n):
        if abs(tr.K[i]) < 1.0 / 400.0:
            run += tr.ds[i]
        else:
            if run > 0:
                out.append(run)
            run = 0.0
    if run > 0:
        out.append(run)
    return out
