"""Builds the standard chart set from analysis results. Each chart is one SVG file
plus a caption that states the unit and the assumption behind it."""
from __future__ import annotations

import math
import os

from . import num, svg
from .flows import DAY_ORDER


def _mins(v):
    return num.fmt_minutes(v)


def _nice_key(k):
    return k.replace("unlock:", "").replace("upgrade:", "").replace("prestige:", "prestige ").replace("_", " ")


def _write(out_dir, name, content, title, caption, section, charts):
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, name)
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)
    charts.append({"file": name, "path": path, "title": title, "caption": caption, "section": section})


def progression_charts(p, out_dir, charts):
    tl = p.get("timeline") or []
    cur = p.get("primary_currency", "currency")
    ref = "Reference player: " + p.get("reference_player", "")
    stages = [(s["reached_minute"], s["id"]) for s in p.get("stages", []) if s.get("reached_minute") is not None]
    if len(tl) > 2:
        # floor at 1 unit: a balance spent down to (almost) zero would otherwise stretch the log axis
        bal = [(q["t"], max(0.0, q["bal_log10"]) if math.isfinite(q["bal_log10"]) else 0.0) for q in tl if q["bal_log10"] != math.inf]
        inc = [(q["t"], max(0.0, q["rate_log10"])) for q in tl if math.isfinite(q["rate_log10"])]
        _write(out_dir, "progression_income.svg",
               svg.line_chart([{"name": "Income per minute", "points": inc}, {"name": "Balance at purchase", "points": bal}],
                              title="Income and balance over time (%s)" % cur, subtitle="Log scale, floored at 1. Vertical guides mark stage unlocks.",
                              x_label="minutes of play", x_fmt=_mins, y_fmt=svg.fmt_pow10, step=True, markers=stages[:8]),
               "Income and balance over time", ref + ". Both series are in %s on a log10 axis." % cur, "progression", charts)
        pw = [(q["t"], math.log10(q["power"])) for q in tl if q.get("power") and q["power"] > 0]
        if pw:
            _write(out_dir, "progression_power.svg",
                   svg.line_chart([{"name": "Player power", "points": pw}], title="Player power over time",
                                  subtitle="Power stat if the profile defines one, otherwise income relative to the start. Log scale.",
                                  x_label="minutes of play", x_fmt=_mins, y_fmt=svg.fmt_pow10, step=True, markers=stages[:8]),
                   "Player power over time", ref + ".", "progression", charts)
    gaps = p.get("gaps") or []
    if len(gaps) > 2:
        pts = [(g["start"], g["gap"]) for g in gaps]
        T = p.get("targets", {})
        allowed = [(g["start"], max(T.get("max_wait_base_minutes", 6), T.get("max_wait_fraction_of_playtime", 0.2) * g["start"])) for g in gaps]
        _write(out_dir, "progression_waits.svg",
               svg.line_chart([{"name": "Forced wait", "points": pts}, {"name": "Allowed wait", "points": allowed}],
                              title="Waits with nothing affordable (minutes of play)", subtitle="Forced wait before each purchase against the target; spikes above the target line are cliffs.",
                              x_label="minutes of play when the wait started", y_label="minutes", x_fmt=_mins, y_fmt=_mins, y_zero=True),
               "Time between meaningful rewards", ref + ". Minutes of play between consecutive purchases against the configured target.", "progression", charts)
    ph = p.get("phase_gaps") or []
    if ph:
        _write(out_dir, "progression_frequency.svg",
               svg.bar_chart([r["phase"] for r in ph], [{"name": "Purchases", "values": [float(r["purchases"]) for r in ph]}],
                             title="Purchases per phase of play", subtitle="How often the player is rewarded with something new", x_label="purchases"),
               "Upgrade frequency", ref + ". Count of purchases started in each phase.", "progression", charts)
    ms = [m for m in p.get("milestones", []) if m["key"].startswith(("unlock:", "prestige:", "all_main")) and m["play_minutes"] > 0][:18]
    if ms:
        _write(out_dir, "progression_milestones.svg",
               svg.bar_chart([_nice_key(m["key"]) for m in ms], [{"name": "Minutes of play", "values": [m["play_minutes"] for m in ms]}],
                             title="Time to reach each milestone", value_fmt=_mins, x_label="play time"),
               "Unlock milestones", ref + ".", "progression", charts)
    ups = [u for u in p.get("upgrades", []) if u.get("payback_median") is not None][:16]
    if ups:
        _write(out_dir, "upgrade_payback.svg",
               svg.bar_chart([u["id"] for u in ups], [{"name": "Median payback", "values": [u["payback_median"] for u in ups]}],
                             title="Upgrade payback period", subtitle="Minutes of the extra income needed to earn back the price (median over purchased levels)",
                             value_fmt=_mins, x_label="payback"),
               "Upgrade payback periods", ref + ". Lower is a better deal; a wide spread means some upgrades are traps or no-brainers.", "progression", charts)
    curves = [c for c in p.get("curves", []) if c.get("kind") == "upgrade"][:8]
    if curves and p.get("_profile"):
        from .curves import Curve
        ser = []
        byid = {u["id"]: u for u in p["_profile"].get("upgrades", [])}
        for c in curves:
            u = byid.get(c["id"])
            if not u:
                continue
            cv = Curve(u["cost"])
            n = min(u.get("max_level") or 30, 30)
            ser.append({"name": c["id"], "points": [(float(i + 1), num.log10(cv.at(i))) for i in range(n)]})
        if ser:
            _write(out_dir, "upgrade_costs.svg",
                   svg.line_chart(ser, title="Upgrade cost by level", subtitle="Log scale, first 30 levels", x_label="level",
                                  x_fmt=lambda v: "%d" % v, y_fmt=svg.fmt_pow10),
                   "Upgrade cost curves", "Price of each level as configured in the profile.", "progression", charts)


def simulation_charts(s, out_dir, charts, primary=None):
    ov = s.get("overall", {})
    cfg = s.get("config", {})
    note = "%s simulated players over %s days, seed %s. Behaviour comes from configured archetypes." % (cfg.get("players"), cfg.get("days"), cfg.get("seed"))
    ms = ov.get("milestones", {})
    keys = [k for k in ms if k.startswith(("unlock:", "prestige:", "all_main", "first_purchase", "collection_complete")) and ms[k]["play_minutes"]["p50"] is not None]
    keys.sort(key=lambda k: ms[k]["play_minutes"]["p50"])
    rows = []
    for k in keys[:16]:
        m = ms[k]["play_minutes"]
        rows.append({"label": _nice_key(k), "p10": m["p10"], "p25": m["p25"], "p50": m["p50"], "p75": m["p75"], "p90": m["p90"],
                     "note": "%.0f%% reach it" % (100 * ms[k]["reached_share"])})
    if rows:
        usable = [r for r in rows if r["p10"] and r["p10"] > 0]
        _write(out_dir, "sim_milestones.svg",
               svg.range_chart(usable or rows, title="Play time needed to reach each milestone", value_fmt=_mins, x_label="minutes of play (log scale)", log=bool(usable)),
               "Player progression distributions", note + " Only players who reached the milestone are in its range.", "simulation", charts)
    arch = s.get("archetypes", {})
    pick = [k for k in keys if k.startswith("unlock:") or k == "all_main_unlocks"][:5]
    names = list(arch)[:4]
    if pick and len(names) >= 2:
        rows = []
        for k in pick:
            ser = []
            for a in names:
                m = arch[a].get("milestones", {}).get(k)
                if m and m["play_minutes"]["p50"]:
                    pm = m["play_minutes"]
                    ser.append({"name": a, "p10": pm["p10"], "p25": pm["p25"], "p50": pm["p50"], "p75": pm["p75"], "p90": pm["p90"]})
                else:
                    ser.append({"name": a, "p50": None})
            rows.append({"label": _nice_key(k), "series": ser})
        _write(out_dir, "sim_archetypes.svg",
               svg.range_chart(rows, title="Milestone timing by archetype", value_fmt=_mins, x_label="minutes of play (log scale)", log=True),
               "Progression by player archetype", note + " First four archetypes shown.", "simulation", charts)
    cps = ov.get("checkpoints", {})
    labels = [l for l in DAY_ORDER if l in cps and l != "end"]
    if primary and len(labels) >= 2:
        def series(field, pct):
            out = []
            for l in labels:
                v = cps[l][field][primary][pct]
                x = cps[l]["real_days"]["p50"]
                if v is not None and x is not None:
                    lg = num.log10(num.N(v))
                    if math.isfinite(lg):
                        out.append((x, lg))
            return out
        _write(out_dir, "sim_balances.svg",
               svg.line_chart([{"name": "Median balance", "points": series("bal", "p50")}, {"name": "Median income per minute", "points": series("rate", "p50")}],
                              bands=[{"name": "balance p10-p90", "lo": series("bal", "p10"), "hi": series("bal", "p90")},
                                     {"name": "income p10-p90", "lo": series("rate", "p10"), "hi": series("rate", "p90")}],
                              title="%s balance and income across the population" % primary, subtitle="Log scale. Shaded band = 10th to 90th percentile of players.",
                              x_label="days since first session", x_fmt=lambda v: "%.0f" % v, y_fmt=svg.fmt_pow10),
               "Currency balances over time", note, "simulation", charts)


def inflation_charts(f, out_dir, charts):
    p = f.get("primary_currency")
    cur = f.get("currencies", {}).get(p, {})
    for kind, title in (("sources", "Where %s comes from" % p), ("sinks", "Where %s goes" % p)):
        items = list(cur.get(kind, {}).items())[:12]
        if items:
            _write(out_dir, "flow_%s.svg" % kind,
                   svg.bar_chart([k for k, _ in items], [{"name": "Share", "values": [v["share"] for _, v in items]}], title=title,
                                 subtitle="Share of all simulated %s" % ("income" if kind == "sources" else "spending"), value_fmt=svg.fmt_pct),
                   "Income sources" if kind == "sources" else "Currency sinks", "Totals across all simulated players.", "inflation", charts)
    pp = f.get("purchasing_power") or []
    pts_idle = [(r["play_minutes_p50"], r["balance_in_minutes_of_income_p50"]) for r in pp if r.get("balance_in_minutes_of_income_p50") is not None and r.get("play_minutes_p50")]
    pts_wait = [(r["play_minutes_p50"], r["next_purchase_wait_p50"]) for r in pp if r.get("next_purchase_wait_p50") is not None and r.get("play_minutes_p50") and math.isfinite(r["next_purchase_wait_p50"])]
    if len(pts_idle) >= 2:
        _write(out_dir, "purchasing_power.svg",
               svg.line_chart([{"name": "Balance held", "points": pts_idle}, {"name": "Wait for next", "points": pts_wait}],
                              title="Purchasing power over a player's life (as time at current income)", subtitle="Median player. Rising held balance with nothing to wait for means saturation, not healthy growth.",
                              x_label="median minutes played", y_label="minutes", x_fmt=_mins, y_fmt=_mins, y_zero=True),
               "Player purchasing power", "Both series are measured in minutes of the player's own income, so they are comparable across stages.", "inflation", charts)


def collection_charts(c, out_dir, charts):
    for g in c.get("gachas", [])[:4]:
        tot = g.get("rarity_totals")
        if tot:
            order = [r for r in c.get("rarities", []) if r in tot] or list(tot)
            _write(out_dir, "rarity_%s.svg" % g["id"],
                   svg.bar_chart(order, [{"name": "Chance per roll", "values": [tot[r] for r in order]}],
                                 title="Rarity distribution: %s" % g["id"], subtitle="Chance that one roll gives an item of each rarity", value_fmt=svg.fmt_pct),
                   "Rarity distribution (%s)" % g["id"], "Normalised odds from the profile.", "collection", charts)


def forecast_charts(f, out_dir, charts):
    sc = f.get("scenarios", {})
    cur = f.get("currency", "USD")
    money = lambda v: "{:,.0f}".format(v)
    if sc:
        names = list(sc)
        _write(out_dir, "revenue_scenarios.svg",
               svg.bar_chart(names, [{"name": "DevEx cash", "values": [sc[n]["monthly"]["devex_cash"] for n in names]},
                                     {"name": "Operating profit", "values": [sc[n]["monthly"]["operating_profit"] for n in names]}],
                             title="Monthly cash and operating profit by scenario (%s)" % cur, subtitle="Hypothetical scenarios, not predictions", value_fmt=money),
               "Revenue scenarios", "Monthly figures in %s after the creator share and DevEx conversion." % cur, "forecast", charts)
    sens = f.get("sensitivity")
    if sens and sens.get("rows"):
        rows = [{"label": r["parameter"].replace("_", " "), "low": r["profit_low"], "high": r["profit_high"]} for r in sens["rows"][:10]]
        _write(out_dir, "sensitivity.svg",
               svg.tornado(rows, sens["base_monthly_operating_profit"], title="Sensitivity of monthly operating profit (%s)" % cur,
                           subtitle="Each input moved %.0f%% down and up, others held at base" % (100 * sens["swing"]), value_fmt=money),
               "Sensitivity analysis", "One-at-a-time sensitivity around the base scenario.", "forecast", charts)
    cf = f.get("cashflow", {})
    if cf:
        ser = [{"name": n, "points": [(float(r["month"]), r["cumulative_cash"]) for r in c["rows"]]} for n, c in list(cf.items())[:4]]
        _write(out_dir, "cashflow.svg",
               svg.line_chart(ser, title="Cumulative cash by scenario (%s)" % cur, subtitle="Includes the DevEx payout delay", x_label="month",
                              x_fmt=lambda v: "%d" % v, y_fmt=money, hline=(0.0, "break-even")),
               "Cash-flow projection", "Cumulative cash position month by month.", "forecast", charts)


def ads_charts(a, out_dir, charts):
    cum = a.get("cumulative_revenue_per_player") or []
    if cum:
        step = max(1, len(cum) // 120)
        pts = [(float(d), cum[d]) for d in range(0, len(cum), step)]
        _write(out_dir, "ad_payback.svg",
               svg.line_chart([{"name": "Cumulative revenue per acquired player", "points": pts}],
                              title="Revenue per acquired player versus cost (%s)" % a.get("currency"), subtitle="Retention beyond the last measured day is extrapolated",
                              x_label="days since acquisition", x_fmt=lambda v: "%d" % v, y_fmt=lambda v: "%.4f" % v,
                              hline=(a["cost_per_play"], "cost per play %.4f" % a["cost_per_play"]), y_zero=True),
               "Acquisition profitability", "Cash per acquired player after creator share and DevEx. The campaign pays back where the curve crosses the cost line.", "ads", charts)


def update_charts(u, out_dir, charts):
    rows = [r for r in u.get("new_players", {}).get("milestones", []) if r["before_p50"] and r["after_p50"]][:14]
    if rows:
        _write(out_dir, "update_milestones.svg",
               svg.bar_chart([_nice_key(r["milestone"]) for r in rows],
                             [{"name": "Current", "values": [r["before_p50"] for r in rows]}, {"name": "Proposed", "values": [r["after_p50"] for r in rows]}],
                             title="Median time to milestone, before and after", subtitle="New players, identical archetypes and seeds", value_fmt=_mins),
               "Before-and-after progression", "Median minutes of play for simulated new players.", "update", charts)
    arch = u.get("veterans", {}).get("by_archetype", {})
    items = [(a, v["income_ratio"]) for a, v in arch.items() if v.get("income_ratio") and math.isfinite(v["income_ratio"])]
    if items:
        _write(out_dir, "update_veterans.svg",
               svg.bar_chart([a for a, _ in items], [{"name": "Income ratio", "values": [math.log10(v) for _, v in items]}],
                             title="Change in veteran income after the update", subtitle="Proposed / current for the same players; 1x = no change (log scale)",
                             value_fmt=lambda v: "%.3gx" % (10 ** v)),
               "Winners and losers", "Income of existing players after the update relative to continuing on the current version.", "update", charts)


def rubric_chart(r, out_dir, charts):
    cats = [(v["label"], v["score"]) for v in r.get("categories", {}).values() if v["assessed"]]
    if cats:
        colors = [svg.STATUS["good"] if s >= 85 else svg.STATUS["warning"] if s >= 70 else svg.STATUS["serious"] if s >= 50 else svg.STATUS["critical"] for _, s in cats]
        _write(out_dir, "rubric.svg",
               svg.bar_chart([c for c, _ in cats], [{"name": "Score", "values": [s for _, s in cats]}], title="Economy rubric: %s / 100" % r.get("overall"),
                             subtitle="Heuristic category scores (100 = no findings). Colour bands: 85+, 70+, 50+, below 50.",
                             value_fmt=lambda v: "%.0f" % v, colors=colors),
               "Rubric scores", "Heuristic design-risk scores, not predictions of commercial success.", "rubric", charts)


def build_all(bundle, out_dir):
    charts = []
    if bundle.get("progression"):
        p = dict(bundle["progression"])
        p["_profile"] = bundle.get("profile_data")
        progression_charts(p, out_dir, charts)
    if bundle.get("simulation"):
        simulation_charts(bundle["simulation"], out_dir, charts, (bundle.get("inflation") or bundle.get("progression") or {}).get("primary_currency"))
    if bundle.get("inflation"):
        inflation_charts(bundle["inflation"], out_dir, charts)
    if bundle.get("collection"):
        collection_charts(bundle["collection"], out_dir, charts)
    if bundle.get("forecast"):
        forecast_charts(bundle["forecast"], out_dir, charts)
    if bundle.get("ads"):
        ads_charts(bundle["ads"], out_dir, charts)
    if bundle.get("update"):
        update_charts(bundle["update"], out_dir, charts)
    if bundle.get("rubric"):
        rubric_chart(bundle["rubric"], out_dir, charts)
    return charts
