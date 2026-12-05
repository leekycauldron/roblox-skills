#!/usr/bin/env python3
"""Monetization and in-experience economy analysis.

From a normalized events table: payer conversion, ARPDAU, ARPPU, transaction value, purchase
frequency, time to first purchase, revenue by product, product exposure -> purchase conversion,
revenue concentration, co-purchase overlap, payer vs non-payer retention, and soft-currency
source/sink balance (inflation check).

From an aggregate products table (--products: product_id, sales, revenue_robux[, impressions]):
revenue share, concentration and exposure conversion only.

Robux amounts are reported on the basis they were recorded (see profile.revenue_basis):
'gross' = price paid by the player, 'earned' = after the platform fee. They are never mixed.

Examples:
  python analyze_monetization.py --events data/events.csv --profile game_profile.json --out out/
  python analyze_monetization.py --products data/products.csv --out out/
"""
from __future__ import annotations

import argparse
import sys
from collections import Counter, defaultdict
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ralib import charts, stats  # noqa: E402
from ralib.events import EventSet, load_events  # noqa: E402
from ralib.io import DataError, emit, load_json, md_table, num, pct, read_table, to_number  # noqa: E402
from ralib.metrics import safe_div  # noqa: E402

DEFAULT_THRESHOLDS = {  # proposed defaults; override in profile.thresholds
    "top_product_share_risk": 0.5, "min_viewers": 100, "low_conversion_vs_median": 0.5,
    "low_exposure_share": 0.10, "copurchase_jaccard": 0.5,
    "inflation_source_sink_ratio": 1.5, "inflation_weekly_balance_growth": 0.10,
}


def concentration(values: dict[str, float]) -> dict:
    ranked = sorted(values.values(), reverse=True)
    total = sum(ranked)
    if total <= 0:
        return {"top1_share": None, "top3_share": None, "hhi": None}
    return {"top1_share": ranked[0] / total, "top3_share": sum(ranked[:3]) / total, "hhi": stats.hhi(ranked)}


def product_flags(rows: list[dict], active_users: float | None, th: dict) -> None:
    convs = [r["view_to_purchase"] for r in rows if r.get("view_to_purchase") is not None and (r.get("viewers") or 0) >= th["min_viewers"]]
    med = stats.median(convs)
    for r in rows:
        flags = []
        if r["revenue_share"] is not None and r["revenue_share"] >= 0.25:
            flags.append("top earner")
        v, c = r.get("viewers"), r.get("view_to_purchase")
        if v and c is not None and med:
            if v >= th["min_viewers"] and c < th["low_conversion_vs_median"] * med:
                flags.append("exposed but rarely converts (check value, price, how it is explained)")
            if active_users and v / active_users < th["low_exposure_share"] and c >= med:
                flags.append("converts well but few players see it (check placement/timing)")
        r["flags"] = flags


def economy_analysis(es: EventSet, th: dict) -> dict:
    per: dict = defaultdict(lambda: {"source": 0.0, "sink": 0.0, "by_type": defaultdict(lambda: [0.0, 0.0]),
                                     "daily": defaultdict(lambda: [0.0, 0.0, [], set()])})
    for r in es.rows_of("economy"):
        cur, amt = r.get("currency") or "unknown", r.get("amount")
        if amt is None or r["date"] > es.last_complete_date:
            continue
        is_source = str(r.get("flow", "")).lower().startswith("so")
        c = per[cur]
        c["source" if is_source else "sink"] += amt
        c["by_type"][r.get("transaction_type") or "unspecified"][0 if is_source else 1] += amt
        d = c["daily"][r["date"]]
        d[0 if is_source else 1] += amt
        if r.get("balance") is not None:
            d[2].append(r["balance"])
        d[3].add(r["player_id"])
    out = {}
    for cur, c in per.items():
        days = sorted(c["daily"])
        bal = [stats.median(c["daily"][d][2]) for d in days if c["daily"][d][2]]
        src_pp = [c["daily"][d][0] / len(c["daily"][d][3]) for d in days if c["daily"][d][3]]
        weekly_growth = None
        if len(bal) >= 14:
            first, last = sum(bal[:7]) / 7, sum(bal[-7:]) / 7
            weeks = (len(bal) - 7) / 7
            if first > 0 and weeks > 0:
                weekly_growth = (last / first) ** (1 / weeks) - 1
        src_growth = None
        if len(src_pp) >= 14 and sum(src_pp[:7]) > 0:
            src_growth = (sum(src_pp[-7:]) / sum(src_pp[:7])) ** (1 / ((len(src_pp) - 7) / 7)) - 1
        ratio = safe_div(c["source"], c["sink"])
        inflating = bool((ratio is None and c["source"] > 0) or (ratio is not None and ratio >= th["inflation_source_sink_ratio"])) and \
            weekly_growth is not None and weekly_growth >= th["inflation_weekly_balance_growth"]
        out[cur] = {
            "total_sourced": c["source"], "total_sunk": c["sink"], "source_sink_ratio": ratio,
            "median_balance_first_week": (sum(bal[:7]) / 7) if len(bal) >= 7 else None,
            "median_balance_last_week": (sum(bal[-7:]) / 7) if len(bal) >= 7 else None,
            "weekly_balance_growth": weekly_growth, "weekly_source_per_player_growth": src_growth,
            "top_sources": sorted(((k, v[0]) for k, v in c["by_type"].items() if v[0]), key=lambda x: -x[1])[:5],
            "top_sinks": sorted(((k, v[1]) for k, v in c["by_type"].items() if v[1]), key=lambda x: -x[1])[:5],
            "inflation_flag": inflating, "days": len(days),
            "interpretation": ("Sources outpace sinks and typical balances are compounding: prices will feel cheap and rewards lose meaning. "
                               "Hand off to roblox-economy with this evidence." if inflating else
                               "No inflation signal at the configured thresholds."),
            "caveat": "Balances also rise as the player base ages. Confirm with age-matched balances before rebalancing.",
            "_daily": {d.isoformat(): {"sourced": c["daily"][d][0], "sunk": c["daily"][d][1],
                                       "median_balance": stats.median(c["daily"][d][2])} for d in days},
        }
    return out


def analyze_events(es: EventSet, profile: dict | None = None) -> dict:
    profile = profile or {}
    th = {**DEFAULT_THRESHOLDS, **(profile.get("thresholds") or {})}
    basis = profile.get("revenue_basis", "gross")
    catalog = {str(p.get("id")): p for p in (profile.get("gamepasses") or []) + (profile.get("developer_products") or [])}
    lc = es.last_complete_date
    players = [p for p in es.players.values() if p.first_date <= lc]
    dau = {d: n for d, n in es.dau().items() if d <= lc}
    dau_days = sum(dau.values())
    purchases = [(ts, pid, prod, rbx) for p in players for pid in [p.id] for ts, prod, rbx in p.purchases if ts.date() <= lc]
    revenue = sum(x[3] for x in purchases)
    payers = {x[1] for x in purchases}
    daily_payers: dict = defaultdict(set)
    daily_rev: dict = defaultdict(float)
    for ts, pid, _, rbx in purchases:
        daily_payers[ts.date()].add(pid)
        daily_rev[ts.date()] += rbx
    daily_conv = [len(daily_payers.get(d, ())) / n for d, n in dau.items() if n]
    per_payer = Counter(x[1] for x in purchases)
    spend_per_payer: dict = defaultdict(float)
    for _, pid, _, rbx in purchases:
        spend_per_payer[pid] += rbx
    ttf_days, ttf_sessions = [], []
    session_starts: dict = defaultdict(list)
    for r in es.rows_of("session_start"):
        session_starts[r["player_id"]].append(r["ts"])
    for p in players:
        if p.purchases:
            first = min(ts for ts, _, _ in p.purchases)
            ttf_days.append((first.date() - p.first_date).days)
            ttf_sessions.append(sum(1 for s in session_starts.get(p.id, []) if s <= first) or 1)
    ranked_spend = sorted(spend_per_payer.values(), reverse=True)
    top10 = ranked_spend[:max(1, len(ranked_spend) // 10)] if ranked_spend else []

    kpis = {
        "revenue_basis": basis, "revenue_robux": revenue, "purchases": len(purchases),
        "unique_active_users": len(players), "dau_days": dau_days, "average_dau": safe_div(dau_days, len(dau)),
        "payers": len(payers),
        "payer_conversion_period": safe_div(len(payers), len(players)),
        "payer_conversion_daily_avg": (sum(daily_conv) / len(daily_conv)) if daily_conv else None,
        "arpdau_robux": safe_div(revenue, dau_days),
        "arpu_period_robux": safe_div(revenue, len(players)),
        "arppu_period_robux": safe_div(revenue, len(payers)),
        "average_transaction_value_robux": safe_div(revenue, len(purchases)),
        "purchases_per_payer": safe_div(len(purchases), len(payers)),
        "repeat_payer_rate": safe_div(sum(1 for c in per_payer.values() if c >= 2), len(payers)),
        "median_days_to_first_purchase": stats.median(ttf_days),
        "share_first_purchase_on_day0": safe_div(sum(1 for d in ttf_days if d == 0), len(ttf_days)),
        "median_sessions_to_first_purchase": stats.median(ttf_sessions),
        "top10pct_payers_revenue_share": safe_div(sum(top10), revenue),
        "payer_spend_gini": stats.gini(ranked_spend),
    }
    definitions = {
        "payer_conversion_period": "unique payers / unique active users over the whole period",
        "payer_conversion_daily_avg": "mean over days of (paying users that day / DAU) - the Roblox dashboard definition",
        "arpdau_robux": "revenue / sum of daily active users (user-days)",
        "arppu_period_robux": "revenue / unique payers in the period (the dashboard's ARPPU is per day and will be lower)",
    }

    # products
    viewers: dict = defaultdict(set)
    for r in es.rows_of("shop_impression"):
        if r.get("product_id") and r["date"] <= lc:
            viewers[str(r["product_id"])].add(r["player_id"])
    by_prod: dict = defaultdict(lambda: {"sales": 0, "revenue": 0.0, "buyers": Counter(), "ages": []})
    first_date = {p.id: p.first_date for p in players}
    for ts, pid, prod, rbx in purchases:
        b = by_prod[prod]
        b["sales"] += 1
        b["revenue"] += rbx
        b["buyers"][pid] += 1
        b["ages"].append((ts.date() - first_date[pid]).days)
    rows = []
    for prod in sorted(set(by_prod) | set(viewers), key=lambda k: -by_prod[k]["revenue"] if k in by_prod else 0):
        b = by_prod.get(prod, {"sales": 0, "revenue": 0.0, "buyers": Counter(), "ages": []})
        v = viewers.get(prod)
        meta = catalog.get(prod, {})
        rows.append({
            "product_id": prod, "name": meta.get("name", prod), "type": meta.get("type"), "price_robux": meta.get("price_robux"),
            "sales": b["sales"], "buyers": len(b["buyers"]), "revenue_robux": b["revenue"],
            "revenue_share": safe_div(b["revenue"], revenue),
            "viewers": len(v) if v is not None else None,
            "view_to_purchase": safe_div(len(set(b["buyers"]) & v), len(v)) if v else None,
            "view_ci": stats.wilson_ci(len(set(b["buyers"]) & v), len(v)) if v else None,
            "repeat_buyer_rate": safe_div(sum(1 for c in b["buyers"].values() if c >= 2), len(b["buyers"])),
            "median_player_age_days_at_purchase": stats.median(b["ages"]),
        })
    product_flags(rows, len(players), th)
    conc = concentration({r["product_id"]: r["revenue_robux"] for r in rows})
    conc["risk"] = bool(conc["top1_share"] and conc["top1_share"] >= th["top_product_share_risk"])

    overlap = []
    buyer_sets = {p: set(b["buyers"]) for p, b in by_prod.items() if len(b["buyers"]) >= 20}
    keys = sorted(buyer_sets)
    for i, a in enumerate(keys):
        for b in keys[i + 1:]:
            inter = len(buyer_sets[a] & buyer_sets[b])
            j = inter / len(buyer_sets[a] | buyer_sets[b])
            if j >= th["copurchase_jaccard"] * 0.5:
                overlap.append({"a": a, "b": b, "shared_buyers": inter, "jaccard": j,
                                "note": "high overlap: bundle candidate, or products that duplicate each other's value" if j >= th["copurchase_jaccard"]
                                else "moderate overlap"})
    overlap.sort(key=lambda o: -o["jaccard"])

    # payer vs non-payer retention (descriptive only)
    ret = {}
    for label, group in (("payer", [p for p in players if p.is_payer]), ("non_payer", [p for p in players if not p.is_payer])):
        ret[label] = {}
        for n in (1, 7):
            mature = [p for p in group if p.first_date + timedelta(days=n) <= lc]
            k = sum(1 for p in mature if p.first_date + timedelta(days=n) in p.active_dates)
            ret[label][f"d{n}"] = {"rate": safe_div(k, len(mature)), "n": len(mature), "ci": stats.wilson_ci(k, len(mature))}

    # progression before first purchase
    prog = Counter()
    last_step: dict = {}
    first_purchase_ts = {p.id: min(ts for ts, _, _ in p.purchases) for p in players if p.purchases}
    for r in es.rows_of("funnel_step"):
        pid = r["player_id"]
        if pid in first_purchase_ts and r["ts"] <= first_purchase_ts[pid] and r.get("step") is not None:
            if r["step"] >= last_step.get(pid, (0, ""))[0]:
                last_step[pid] = (r["step"], r.get("step_name") or f"step {int(r['step'])}")
    for pid in first_purchase_ts:
        prog[last_step.get(pid, (0, "no funnel step recorded"))[1]] += 1

    return {
        "period": f"{es.min_date} to {lc} (UTC)", "source": "events", "kpis": kpis, "definitions": definitions,
        "daily": {d.isoformat(): {"dau": n, "revenue_robux": daily_rev.get(d, 0.0), "payers": len(daily_payers.get(d, ()))} for d, n in dau.items()},
        "products": rows, "concentration": conc, "copurchase_overlap": overlap[:10],
        "retention_by_payer_status": ret,
        "retention_caveat": "Payers retain better partly because engaged players are the ones who buy. This is not evidence that purchasing causes retention.",
        "progress_before_first_purchase": prog.most_common(8),
        "economy": economy_analysis(es, th), "thresholds": th,
        "limitations": [
            "Price sensitivity and regional-pricing effects cannot be measured from one price point; use Roblox Price Optimization or a controlled price test.",
            "Cannibalization needs a before/after or holdout around a product launch; co-purchase overlap alone does not prove it.",
            "Product exposure is only known where `shop_impression` events are instrumented.",
        ],
    }


def analyze_products_table(rows_in: list[dict], thresholds: dict | None = None) -> dict:
    th = {**DEFAULT_THRESHOLDS, **(thresholds or {})}
    agg: dict = defaultdict(lambda: {"sales": 0.0, "revenue": 0.0, "impressions": None, "name": None})
    for r in rows_in:
        pid = str(r.get("product_id"))
        a = agg[pid]
        a["name"] = r.get("product_name") or a["name"] or pid
        a["sales"] += to_number(r.get("sales")) or 0
        a["revenue"] += to_number(r.get("revenue_robux")) or 0
        imp = to_number(r.get("impressions"))
        if imp is not None:
            a["impressions"] = (a["impressions"] or 0) + imp
    revenue = sum(a["revenue"] for a in agg.values())
    rows = [{"product_id": pid, "name": a["name"], "sales": a["sales"], "buyers": None, "revenue_robux": a["revenue"],
             "revenue_share": safe_div(a["revenue"], revenue), "viewers": a["impressions"],
             "view_to_purchase": safe_div(a["sales"], a["impressions"]), "repeat_buyer_rate": None,
             "median_player_age_days_at_purchase": None, "type": None, "price_robux": None}
            for pid, a in sorted(agg.items(), key=lambda kv: -kv[1]["revenue"])]
    product_flags(rows, None, th)
    conc = concentration({r["product_id"]: r["revenue_robux"] for r in rows})
    conc["risk"] = bool(conc["top1_share"] and conc["top1_share"] >= th["top_product_share_risk"])
    return {"period": "as exported", "source": "products table", "kpis": {"revenue_robux": revenue, "purchases": sum(r["sales"] for r in rows)},
            "products": rows, "concentration": conc, "thresholds": th,
            "limitations": ["Aggregate table: impressions-to-sales is a per-impression rate, not per-viewer; payer-level metrics are unavailable."]}


def to_markdown(res: dict) -> str:
    k = res["kpis"]
    L = ["# Monetization analysis", "", f"- Period: {res['period']}  |  Source: {res['source']}"]
    if "revenue_basis" in k:
        L.append(f"- Robux basis: **{k['revenue_basis']}** ({'price paid by players, before the platform fee' if k['revenue_basis'] == 'gross' else 'earned Robux, after the platform fee'})")
        L += ["", md_table(["Metric", "Value"], [
            ["Revenue (Robux)", num(k["revenue_robux"])], ["Purchases", num(k["purchases"])],
            ["Unique active users / payers", f"{num(k['unique_active_users'])} / {num(k['payers'])}"],
            ["Payer conversion (period, unique)", pct(k["payer_conversion_period"], 2)],
            ["Payer conversion (daily average, dashboard definition)", pct(k["payer_conversion_daily_avg"], 2)],
            ["ARPDAU (Robux)", num(k["arpdau_robux"], 3)], ["ARPPU over period (Robux)", num(k["arppu_period_robux"], 1)],
            ["Average transaction value (Robux)", num(k["average_transaction_value_robux"], 1)],
            ["Purchases per payer", num(k["purchases_per_payer"], 2)], ["Repeat payer rate", pct(k["repeat_payer_rate"])],
            ["Median days to first purchase", num(k["median_days_to_first_purchase"], 1)],
            ["First purchases made on day 0", pct(k["share_first_purchase_on_day0"])],
            ["Top 10% of payers' share of revenue", pct(k["top10pct_payers_revenue_share"])],
        ])]
    L += ["", "## Products", md_table(
        ["Product", "Sales", "Revenue (R$)", "Share", "Viewers", "View→buy", "Repeat buyers", "Median player age at purchase (d)", "Flags"],
        [[r["name"], num(r["sales"]), num(r["revenue_robux"]), pct(r["revenue_share"]), num(r["viewers"]) if r["viewers"] is not None else "not tracked",
          pct(r["view_to_purchase"], 2), pct(r["repeat_buyer_rate"]), num(r["median_player_age_days_at_purchase"], 1), "; ".join(r["flags"])]
         for r in res["products"]])]
    c = res["concentration"]
    L += ["", f"**Revenue concentration:** top product {pct(c['top1_share'])}, top three {pct(c['top3_share'])}, HHI {num(c['hhi'], 2)}"
          + (" — concentration risk: one product carries most revenue." if c["risk"] else ".")]
    if res.get("copurchase_overlap"):
        L += ["", "## Co-purchase overlap"] + [f"- {o['a']} + {o['b']}: {o['shared_buyers']} shared buyers (Jaccard {o['jaccard']:.2f}) — {o['note']}" for o in res["copurchase_overlap"]]
    if res.get("retention_by_payer_status"):
        r = res["retention_by_payer_status"]
        L += ["", "## Retention by payer status",
              md_table(["Group", "D1", "D7"], [[g, f"{pct(v['d1']['rate'])} (n={v['d1']['n']:,})", f"{pct(v['d7']['rate'])} (n={v['d7']['n']:,})"] for g, v in r.items()]),
              "", f"_{res['retention_caveat']}_"]
    if res.get("progress_before_first_purchase"):
        L += ["", "## Furthest funnel step reached before first purchase"] + [f"- {name}: {n} payers" for name, n in res["progress_before_first_purchase"]]
    for cur, e in (res.get("economy") or {}).items():
        L += ["", f"## Economy: {cur}", f"- Sourced {num(e['total_sourced'])} vs sunk {num(e['total_sunk'])} (ratio {num(e['source_sink_ratio'], 2)})",
              f"- Median balance: first week {num(e['median_balance_first_week'])} → last week {num(e['median_balance_last_week'])} "
              f"({pct(e['weekly_balance_growth'])} per week); sources per active player {pct(e['weekly_source_per_player_growth'])} per week",
              f"- Top sources: {', '.join(f'{k} ({num(v)})' for k, v in e['top_sources']) or 'n/a'}; top sinks: {', '.join(f'{k} ({num(v)})' for k, v in e['top_sinks']) or 'none recorded'}",
              f"- **{'INFLATION FLAG' if e['inflation_flag'] else 'OK'}**: {e['interpretation']}", f"- _{e['caveat']}_"]
    L += ["", "## Limitations"] + [f"- {x}" for x in res["limitations"]]
    return "\n".join(L) + "\n"


def make_charts(res: dict, out: str) -> list[str]:
    if not charts.available():
        return []
    made = []
    prods = [r for r in res["products"] if r["revenue_robux"]][:12]
    if prods:
        made.append(charts.bar_chart(Path(out) / "product_revenue.png", "Revenue by product", [r["name"] for r in prods],
                                     [r["revenue_robux"] for r in prods], f"Robux ({res['kpis'].get('revenue_basis', 'as exported')})",
                                     charts.footer(res["period"], res["source"], f"{res['kpis'].get('purchases', 0):,.0f} purchases"),
                                     horizontal=True, annotations=[pct(r["revenue_share"]) for r in prods]))
    if res.get("daily"):
        from datetime import date as _d
        days = [_d.fromisoformat(d) for d in res["daily"]]
        made.append(charts.line_chart(Path(out) / "revenue_timeseries.png", "Daily revenue", days,
                                      {"Revenue": [v["revenue_robux"] for v in res["daily"].values()]},
                                      f"Robux per day ({res['kpis'].get('revenue_basis')})", charts.footer(res["period"], res["source"])))
    for cur, e in (res.get("economy") or {}).items():
        from datetime import date as _d
        days = [_d.fromisoformat(d) for d in e["_daily"]]
        made.append(charts.line_chart(Path(out) / f"economy_{cur}.png", f"Economy flow: {cur}", days,
                                      {"Sourced per day": [v["sourced"] for v in e["_daily"].values()],
                                       "Sunk per day": [v["sunk"] for v in e["_daily"].values()]},
                                      f"{cur} per day", charts.footer(res["period"], "economy events")))
    return [m for m in made if m]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--events")
    ap.add_argument("--products")
    ap.add_argument("--profile")
    ap.add_argument("--tz")
    ap.add_argument("--last-complete-date")
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    try:
        profile = load_json(a.profile) if a.profile else None
        if a.events:
            res = analyze_events(load_events(a.events, a.tz, a.last_complete_date), profile)
        elif a.products:
            res = analyze_products_table(read_table(a.products), (profile or {}).get("thresholds"))
        else:
            raise DataError("Provide --events or --products")
        if a.out:
            res["charts"] = make_charts(res, a.out)
        emit("monetization", res, to_markdown(res), a.out)
        return 0
    except DataError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
