"""Static complexity census -> budget check and density hotspots.

THIS IS NOT A RUNTIME MEASUREMENT. Roblox publishes no part / draw-call / triangle / memory
budgets, so every limit below is a configurable starting heuristic. Replace them with numbers
measured on the project's own baseline device (see references/performance.md).
"""
import math

from .findings import finding

BUDGETS = {
    "mobile": {
        "baseparts": 20000, "triangles_est": 500000, "unique_mesh_material": 400, "lights": 64, "shadow_lights": 8,
        "particle_emitters": 40, "semi_transparent": 300, "unanchored": 100, "precise_collision": 20, "textures_large": 10,
        "clutter_per_sqstud": 1.0 / 40.0,
    },
    "desktop": {
        "baseparts": 60000, "triangles_est": 1500000, "unique_mesh_material": 1200, "lights": 160, "shadow_lights": 24,
        "particle_emitters": 120, "semi_transparent": 900, "unanchored": 300, "precise_collision": 60, "textures_large": 40,
        "clutter_per_sqstud": 1.0 / 20.0,
    },
}
LABEL = {
    "baseparts": ("perf_instances", "BaseParts in the map", "Merge static detail into fewer MeshParts, delete unseen geometry, or stream it (StreamingEnabled with Atomic models)."),
    "triangles_est": ("perf_triangles", "estimated triangles", "Use RenderFidelity Automatic/Performance, lower-poly meshes for distant or small props, and reuse meshes."),
    "unique_mesh_material": ("perf_draw_calls", "unique mesh+material combinations (draw-call proxy)", "Reuse the same MeshId + material so the engine can instance them; tint with colour instead of new materials."),
    "lights": ("perf_lights", "light sources", "Remove lights that do not change the read of the space; shorten Range to what the space needs."),
    "shadow_lights": ("perf_shadows", "shadow-casting lights", "Disable Shadows on fill lights; keep them only on a few key lights."),
    "particle_emitters": ("perf_particles", "ParticleEmitters", "Lower Rate/Lifetime, cull by distance, replace ambient emitters with textures."),
    "semi_transparent": ("perf_transparency", "partially transparent parts", "Prefer Transparency 0 or 1; layered glass and fog cards cause overdraw."),
    "unanchored": ("perf_unanchored", "unanchored parts", "Anchor everything that is not meant to simulate."),
    "precise_collision": ("perf_collision", "meshes using PreciseConvexDecomposition", "Use Box/Hull fidelity or a simple invisible collision proxy."),
    "textures_large": ("perf_textures", "textures above 1024 px", "Downscale to 512 where it is not a hero asset (1024 costs 4x the memory of 512)."),
}


def census_from_layout(layout, window=64.0):
    """Best-effort census from a layout / exported spatial model (uses element attrs when present)."""
    tot = {k: 0 for k in ("baseparts", "triangles_est", "lights", "shadow_lights", "particle_emitters", "semi_transparent",
                          "unanchored", "precise_collision", "textures_large", "decor", "gameplay")}
    combos = set()
    cells = {}
    for e in layout.elements:
        if e.layer == "debug":
            continue
        a = e.attrs
        tot["baseparts"] += 1
        tris = a.get("triangles")
        if tris is None:
            tris = {"box": 12, "wedge": 8, "cylinder": 96, "ball": 320}.get(e.shape, 600)
        tot["triangles_est"] += int(tris)
        combos.add((a.get("mesh") or e.shape, e.material or "Plastic"))
        if 0.0 < e.transparency < 1.0:
            tot["semi_transparent"] += 1
        if a.get("anchored") is False:
            tot["unanchored"] += 1
        if a.get("collision_fidelity") == "PreciseConvexDecomposition":
            tot["precise_collision"] += 1
        if (a.get("texture_px") or 0) > 1024:
            tot["textures_large"] += 1
        tot["lights"] += int(a.get("lights", 0))
        tot["shadow_lights"] += int(a.get("shadow_lights", 0))
        tot["particle_emitters"] += int(a.get("particles", 0))
        small = max(e.size) <= 6.0
        is_decor = e.layer == "decor" or e.kind == "prop"
        tot["decor" if is_decor else "gameplay"] += 1
        key = (int(math.floor(e.pos[0] / window)), int(math.floor(e.pos[2] / window)))
        c = cells.setdefault(key, {"x": (key[0] + 0.5) * window, "z": (key[1] + 0.5) * window, "parts": 0, "triangles": 0, "small_props": 0, "lights": 0, "particles": 0})
        c["parts"] += 1
        c["triangles"] += int(tris)
        c["lights"] += int(a.get("lights", 0))
        c["particles"] += int(a.get("particles", 0))
        if small and is_decor:
            c["small_props"] += 1
    tot["unique_mesh_material"] = len(combos)
    if not any("texture_px" in e.attrs for e in layout.elements):
        tot["textures_large"] = None      # not recorded in this layout: unmeasured, not zero
    return {"schema": "rld.census/1", "source": "layout (offline, partial)", "window": window, "totals": tot, "cells": list(cells.values()),
            "streaming": layout.meta.get("streaming"), "lighting": layout.meta.get("lighting")}


def analyse(census, target="mobile", budgets=None):
    b = dict(BUDGETS.get(target, BUDGETS["mobile"]))
    b.update(budgets or {})
    tot = census.get("totals", {})
    findings, table = [], []
    for key, (ftype, label, fix) in LABEL.items():
        v = tot.get(key)
        if v is None:
            table.append({"metric": key, "value": None, "budget": b[key], "status": "not measured"})
            continue
        ratio = v / float(b[key]) if b[key] else 0.0
        status = "over" if ratio > 1.0 else "near" if ratio > 0.8 else "ok"
        table.append({"metric": key, "value": v, "budget": b[key], "ratio": round(ratio, 2), "status": status})
        if ratio > 1.0:
            findings.append(finding(
                ftype, "major" if ratio > 1.5 else "minor", None, "%s %s vs %s-first heuristic budget %s (%.1fx)" % (_fmt(v), label, target, _fmt(b[key]), ratio),
                {"value": v, "budget": b[key], "ratio": round(ratio, 2), "budget_basis": "skill heuristic, not a Roblox limit"},
                fix, method="static-census", confidence="low",
                false_positive="Budgets are placeholders until measured on a baseline device; streaming reduces what is loaded at once."))
    window = float(census.get("window", 64.0))
    hot = []
    for c in census.get("cells", []):
        dens = c.get("small_props", 0) / (window * window)
        c["clutter_density"] = round(dens, 4)
        if dens > b["clutter_per_sqstud"]:
            hot.append(c)
    if hot:
        worst = max(hot, key=lambda c: c["clutter_density"])
        findings.append(finding(
            "clutter", "major" if len(hot) >= 3 else "minor", (worst["x"], 0.0, worst["z"]),
            "%d small decor props in a %.0f-stud window (1 per %.0f sq studs; heuristic limit 1 per %.0f) across %d window(s)"
            % (worst["small_props"], window, 1.0 / worst["clutter_density"], 1.0 / b["clutter_per_sqstud"], len(hot)),
            {"windows_over": len(hot), "worst_window_centre": [worst["x"], worst["z"]], "small_props": worst["small_props"],
             "total_decor": tot.get("decor")},
            "Cluster props into a few purposeful groups against walls and landmarks, clear the lanes, and merge clusters into single meshes.",
            method="static-census", confidence="medium",
            false_positive="Dense dressing outside the playable area (skybox city, backdrop) is fine if it is cheap and non-colliding."))
    st = census.get("streaming") or {}
    if st and st.get("enabled") is False and (tot.get("baseparts") or 0) > 0.5 * b["baseparts"]:
        findings.append(finding(
            "perf_streaming", "minor", None, "StreamingEnabled is off on a map with %s parts" % _fmt(tot.get("baseparts")),
            st, "Enable instance streaming (Studio-only setting) and mark gameplay-critical groups Atomic or Persistent.", method="static-census",
            false_positive="Small arenas that fit in memory can stay non-streamed; client scripts must not assume distant instances exist once enabled."))
    metrics = {"perf." + r["metric"]: r["value"] for r in table}
    metrics["perf.over_budget"] = sum(1 for r in table if r.get("status") == "over")
    metrics["perf.measured_items"] = sum(1 for r in table if r["value"] is not None)
    metrics["perf.clutter_windows"] = len(hot)
    return {"schema": "rld.perf/1", "target": target, "table": table, "findings": findings, "metrics": metrics,
            "cells": census.get("cells", []), "window": window,
            "disclaimer": "Static complexity estimate. No frame rate, memory or device claim is made; measure in Studio (MicroProfiler, Developer Console) or on device."}


def _fmt(v):
    return "{:,}".format(int(v)) if isinstance(v, (int, float)) else str(v)
