"""Report builder: turns an audit bundle into Markdown and self-contained HTML.

The report is assembled as a list of blocks so both renderers show the same
content. Sections follow the audit template in SKILL.md.
"""
from __future__ import annotations

import html
import math
import os
from xml.sax.saxutils import escape

from . import num, svg
from .findings import SEVERITIES, SEV_RANK, sort_findings
from .flows import DAY_ORDER

M = num.fmt_minutes
N = num.fmt


def _pct(v):
    return "n/a" if v is None else "%.0f%%" % (100 * v)


def _x(v):
    return "n/a" if v is None or not math.isfinite(v) else "%.2fx" % v


def flow_svg(profile, inflation=None, w=760):
    """Sources -> currencies -> sinks diagram. Line weight follows simulated share when available."""
    curs = [c["id"] for c in profile.get("currencies", [])]
    src, snk = {c: [] for c in curs}, {c: [] for c in curs}
    measured = (inflation or {}).get("currencies", {})
    for c in curs:
        ms, mk = measured.get(c, {}).get("sources") or {}, measured.get(c, {}).get("sinks") or {}
        if ms or mk:
            src[c] = [(k, v["share"]) for k, v in list(ms.items())[:6]]
            snk[c] = [(k.split(":", 1)[-1], v["share"]) for k, v in list(mk.items())[:6]]
    for s in profile.get("sources", []):
        if not measured.get(s["currency"], {}).get("sources") and len(src[s["currency"]]) < 6:
            src[s["currency"]].append((s["id"], None))
    for sec in ("upgrades", "unlocks", "prestige", "sinks"):
        for x in profile.get(sec, []):
            c = x.get("currency")
            if c in snk and not measured.get(c, {}).get("sinks") and len(snk[c]) < 6:
                snk[c].append((x["id"], None))
    for g in (profile.get("collectibles") or {}).get("gachas", []):
        c = g.get("currency")
        if c in snk and not measured.get(c, {}).get("sinks") and len(snk[c]) < 6:
            snk[c].append((g["id"], None))
    row_h, y, o = 22, 60, []
    col = (16, 300, 584)
    bw = 160
    for c in curs:
        n = max(len(src[c]), len(snk[c]), 1)
        cy = y + n * row_h / 2
        o.append('<rect x="%d" y="%.1f" width="%d" height="26" rx="6" fill="var(--s1)"/>' % (col[1], cy - 13, bw))
        o.append('<text x="%d" y="%.1f" text-anchor="middle" style="fill:#fff;font-weight:600">%s</text>' % (col[1] + bw / 2, cy + 4, escape(c)))
        for side, items, x_box, x_from, x_to in (("in", src[c], col[0], col[0] + bw, col[1]), ("out", snk[c], col[2], col[1] + bw, col[2])):
            for i, (name, share) in enumerate(items):
                iy = y + i * row_h + row_h / 2
                sw = 1.0 if share is None else max(1.0, min(8.0, 8.0 * share))
                label = name[:22] + ("" if share is None else "  %s" % _pct(share))
                o.append('<rect x="%d" y="%.1f" width="%d" height="18" rx="4" fill="none" stroke="var(--axis)"/>' % (x_box, iy - 9, bw))
                o.append('<text class="lb" x="%d" y="%.1f">%s</text>' % (x_box + 6, iy + 4, escape(label)))
                ya, yb = (iy, cy) if side == "in" else (cy, iy)
                o.append('<path d="M%d,%.1f C%d,%.1f %d,%.1f %d,%.1f" fill="none" stroke="%s" stroke-width="%.1f" opacity="0.55"/>'
                         % (x_from, ya, (x_from + x_to) / 2, ya, (x_from + x_to) / 2, yb, x_to, yb, "var(--s3)" if side == "in" else "var(--s2)", sw))
            if not items:
                o.append('<text class="ax" x="%d" y="%.1f">%s</text>' % (x_box + 6, cy + 4, "no source" if side == "in" else "no sink"))
        y += n * row_h + 18
    head = ('<text class="ax" x="%d" y="50">SOURCES</text><text class="ax" x="%d" y="50">CURRENCY</text><text class="ax" x="%d" y="50">SINKS</text>'
            % (col[0], col[1], col[2]))
    sub = "Line weight = share of simulated flow" if measured else "Structure from the profile (no simulation shares)"
    return svg._frame(w, y + 8, "Economic flow", sub, head + "\n".join(o))


def flow_mermaid(profile):
    lines = ["flowchart LR"]
    for c in profile.get("currencies", []):
        lines.append('  %s(["%s"])' % (c["id"], c.get("name", c["id"])))
    for s in profile.get("sources", []):
        lines.append('  src_%s["%s"] --> %s' % (s["id"], s.get("name", s["id"]), s["currency"]))
    for sec in ("upgrades", "unlocks", "prestige", "sinks"):
        for x in profile.get(sec, []):
            if x.get("currency"):
                lines.append('  %s --> snk_%s["%s"]' % (x["currency"], x["id"], x.get("name", x["id"])))
    for p in profile.get("prestige", []):
        for g in p.get("grants", []):
            lines.append("  snk_%s -. grants .-> %s" % (p["id"], g["currency"]))
    for g in (profile.get("collectibles") or {}).get("gachas", []):
        if g.get("currency"):
            lines.append('  %s --> snk_%s["%s"]' % (g["currency"], g["id"], g.get("name", g["id"])))
    return "\n".join(lines[:80])


def _finding_rows(fs):
    return [[f["severity"], f["title"], f.get("location") or "-", f.get("status", ""), f.get("confidence", "")] for f in fs]


def build_blocks(b, charts=None):
    charts = charts or b.get("charts") or []
    by_section = {}
    for c in charts:
        by_section.setdefault(c["section"], []).append(c)
    prof = b.get("profile") or {}
    pdata = b.get("profile_data") or {}
    F = sort_findings(b.get("findings") or [])
    counts = {s: sum(1 for f in F if f["severity"] == s) for s in SEVERITIES}
    rub = b.get("rubric") or {}
    prog, sim, infl = b.get("progression") or {}, b.get("simulation") or {}, b.get("inflation") or {}
    mon, price, coll = b.get("monetization") or {}, b.get("pricing") or {}, b.get("collection") or {}
    B = []
    add = B.append

    def imgs(section):
        for c in by_section.get(section, []):
            add(("img", c["file"], c["title"], c["caption"]))

    add(("h", 1, "%s - economy %s" % (prof.get("name", "Economy"), (b.get("mode") or "audit").lower())))
    add(("p", "Profile version %s (hash %s), genre %s. Generated %s by the roblox-economy skill. Read-only analysis: nothing in the game was changed."
         % (prof.get("version") or "unversioned", prof.get("hash", "?"), prof.get("genre", "?"), b.get("generated", ""))))

    # 1 executive summary
    add(("h", 2, "Executive summary"))
    lead = "%d findings: %s." % (len(F), ", ".join("%d %s" % (counts[s], s) for s in SEVERITIES))
    if rub.get("overall") is not None:
        lead += " Rubric score %s/100 (%s); the score is a design-risk heuristic, not a forecast." % (rub["overall"], rub.get("band"))
    add(("p", lead))
    top = [f for f in F if f["severity"] in ("Critical", "High")][:6]
    if top:
        add(("ul", ["**%s** - %s%s" % (f["severity"], f["title"], " (%s)" % f["location"] if f.get("location") else "") for f in top]))
    else:
        add(("p", "No Critical or High findings from the checks that ran."))
    pm = prog.get("measurements") or {}
    if pm:
        add(("ul", [
            "First purchase after %s of play; %s purchases in the first 15 minutes." % (M(pm.get("time_to_first_purchase")), pm.get("purchases_first_15_min")),
            "Longest stretch with nothing affordable: %s (at %s of play); typical time between purchases %s." % (M(pm.get("max_gap")), M(pm.get("max_gap_at")), M(pm.get("median_gap"))),
            "All main unlocks reached at %s." % M(pm.get("time_to_all_main_unlocks")) if pm.get("time_to_all_main_unlocks") is not None
            else "Main unlocks are not all reached within the %s reference horizon." % M(prog.get("horizon_minutes")),
        ]))

    # 2 current economy
    add(("h", 2, "Current economy assessment"))
    if pdata:
        cur_rows = []
        for c in pdata.get("currencies", []):
            ic = (infl.get("currencies") or {}).get(c["id"], {})
            cur_rows.append([c["id"], c.get("kind", "soft"), len(ic.get("static_sources", [])) if ic else "-",
                             len(ic.get("static_sinks", [])) if ic else "-", _pct(ic.get("sink_source_ratio")) if ic else "-"])
        add(("table", ["Currency", "Kind", "Sources", "Sinks", "Spent / earned (simulated)"], cur_rows))
        add(("p", "The profile defines %d sources, %d upgrades, %d unlocks, %d prestige loops and %d products. Economy type: %s."
             % (len(pdata.get("sources", [])), len(pdata.get("upgrades", [])), len(pdata.get("unlocks", [])), len(pdata.get("prestige", [])),
                len((b.get("pricing") or {}).get("products", [])), infl.get("economy_type", "fixed-price unless trading is enabled"))))
    if rub.get("categories"):
        rows = [[v["label"], v["score"] if v["assessed"] else "not assessed", v["weight"], v["explanation"]] for v in rub["categories"].values()]
        add(("table", ["Rubric category", "Score", "Weight", "Basis"], rows))
        imgs("rubric")
        add(("note", rub.get("note", "")))

    # 3 flow diagram
    add(("h", 2, "Economic flow diagram"))
    if pdata:
        add(("svg", "economic_flow.svg", flow_svg(pdata, infl), "Sources, currencies and sinks"))
        add(("code", "mermaid", flow_mermaid(pdata)))
    imgs("inflation")
    pp = infl.get("purchasing_power") or []
    if pp:
        add(("table", ["Checkpoint", "Median play", "Balance held (as income time)", "Wait for next purchase", "Nothing left to buy", "Spent / earned"],
             [[r["checkpoint"], M(r["play_minutes_p50"]), M(r["balance_in_minutes_of_income_p50"]), M(r["next_purchase_wait_p50"]),
               _pct(r["nothing_to_buy_share"]), _pct(r["sink_source_ratio"])] for r in pp]))
        add(("note", infl.get("interpretation", "")))

    # 4 progression
    add(("h", 2, "Progression analysis"))
    if prog:
        add(("p", "Reference player: %s. Horizon %s." % (prog.get("reference_player"), M(prog.get("horizon_minutes")))))
        imgs("progression")
        ph = prog.get("phase_gaps") or []
        if ph:
            add(("table", ["Phase", "Purchases", "Median time between purchases", "90th pct", "Longest forced wait (nothing affordable)"],
                 [[r["phase"], r["purchases"], M(r["median_gap"]), M(r["p90_gap"]), M(r["max_gap"])] for r in ph]))
        st = prog.get("stages") or []
        if st:
            add(("table", ["Stage", "Order", "Price", "Reached at"], [[s["id"], s.get("order", "-"), N(s["cost"]), M(s["reached_minute"])] for s in st]))
        ups = prog.get("upgrades") or []
        if ups:
            add(("table", ["Upgrade", "Levels bought", "First bought", "Payback (first)", "Payback (median)", "Share of spend", "Best-choice share", "Verdict"],
                 [[u["id"], u["levels_bought"], M(u["first_bought_minute"]), M(u["payback_first"]), M(u["payback_median"]), _pct(u["spend_share"]),
                   _pct(u["choice_share"]), u["verdict"]] for u in ups]))
        for pth in prog.get("paths") or []:
            add(("table", ["Option in '%s'" % pth["group"], "Final income (log10)", "All main unlocks", "Purchases"],
                 [[o["option"], "%.2f" % o["final_rate_log10"], M(o["all_main_unlocks"]), o["purchases"]] for o in pth["options"]]))
    else:
        add(("p", "Not run."))

    # 5 monetization
    add(("h", 2, "Monetization assessment"))
    if price.get("products"):
        add(("table", ["Product", "Type", "Category", "Price (R$)", "Tier", "Earned R$ / sale", "USD / sale"],
             [[p["id"], p["type"], p["category"], N(p["price_robux"]), p["tier"], N(p["earned_robux_per_sale"]),
               ("%.3f" % p["usd_per_sale"]) if p["usd_per_sale"] is not None else "n/a"] for p in price["products"]]))
        add(("note", "%s Rates as of %s (creator share %.0f%%, DevEx $%s per earned Robux). Re-verify before relying on money figures."
             % (price.get("note", ""), price.get("rates_as_of"), 100 * price.get("creator_share", 0), price.get("devex_usd_per_robux"))))
    if mon.get("products"):
        rows = []
        for p in mon["products"]:
            pi = p.get("progression_impact") or {}
            fa = p.get("free_alternative") or []
            rows.append([p["id"], p.get("gameplay_benefit") or "-", p.get("target_segment") or "undocumented",
                         _x(pi.get("speedup")) if pi else "-", p.get("competitive_impact") or "undocumented",
                         "; ".join("%s: %s" % (a.get("unlock") or a.get("description") or "alt", "paid only" if a.get("paid_only") else M(a.get("free_minutes"))) for a in fa) or "-"])
        add(("table", ["Product", "Benefit", "Target segment", "Progression speed-up", "Competitive impact", "Free alternative"], rows))
    sc = b.get("spending_comparison") or {}
    for aid, a in (sc.get("archetypes") or {}).items():
        add(("p", "**Free vs paying, archetype %s.** %s Median speed-up across milestones: %s (max %s); median Robux spent: %s."
             % (aid, a.get("assumption") or "", _x(a.get("median_speedup")), _x(a.get("max_speedup")), N(a.get("robux_spent_p50")))))
        rows = [[r["milestone"], M(r["free_p50_minutes"]), M(r["paid_p50_minutes"]), _x(r["speedup"])] for r in a["milestones"][:10]]
        if rows:
            add(("table", ["Milestone", "Free (median)", "Paying (median)", "Speed-up"], rows))
    if not price.get("products") and not mon.get("products"):
        add(("p", "No products in the profile or catalog; monetization was not assessed."))
    if coll.get("gachas"):
        add(("h", 3, "Collectibles"))
        imgs("collection")
        for g in coll["gachas"]:
            cr = g.get("completion_rolls")
            if cr:
                add(("p", "**%s**: %d items; expected %s rolls to complete (10th-90th percentile %s-%s); %s of those rolls are duplicates%s."
                     % (g["id"], len(g.get("items", [])), N(cr["expected"]), N(cr["p10"]), N(cr["p90"]), _pct(g.get("duplicate_share_at_completion")),
                        "; about %.0f hours at reference income" % g["completion_hours_at_reference_income"] if g.get("completion_hours_at_reference_income") else "")))
                add(("table", ["Item", "Rarity", "Chance", "Expected rolls", "Rolls for 90% chance"],
                     [[i["item"], i["rarity"], "%.4g%%" % (100 * i["probability"]), N(i["expected_rolls"]), N(i["rolls_for_90pct"])] for i in g["items"][:15]]))

    # 6 simulation
    add(("h", 2, "Simulation results"))
    if sim.get("overall"):
        cfg = sim.get("config", {})
        add(("p", "%s virtual players, %s days, seed %s, number mode %s. Distributions, not averages: p10 is the slowest tenth for times (the lowest tenth for balances)."
             % (cfg.get("players"), cfg.get("days"), cfg.get("seed"), cfg.get("number_mode"))))
        imgs("simulation")
        ms = sim["overall"].get("milestones", {})
        keys = sorted([k for k in ms if k.startswith(("unlock:", "prestige:", "all_main", "first_purchase", "collection_complete"))],
                      key=lambda k: ms[k]["play_minutes"]["p50"] or 0)[:16]
        add(("table", ["Milestone", "Reached by", "p10", "p25", "Median", "p75", "p90"],
             [[k, _pct(ms[k]["reached_share"])] + [M(ms[k]["play_minutes"][p]) for p in ("p10", "p25", "p50", "p75", "p90")] for k in keys]))
        cps = sim["overall"].get("checkpoints", {})
        labels = [l for l in DAY_ORDER if l in cps]
        primary = infl.get("primary_currency") or prog.get("primary_currency")
        if labels and primary:
            add(("table", ["Checkpoint", "Play time (median)", "Balance p10", "Balance median", "Balance p90", "Income/min median", "Purchases (median)"],
                 [[l, M(cps[l]["play_minutes"]["p50"]), N(cps[l]["bal"][primary]["p10"]), N(cps[l]["bal"][primary]["p50"]), N(cps[l]["bal"][primary]["p90"]),
                   N(cps[l]["rate"][primary]["p50"]), N(cps[l]["purchases"]["p50"])] for l in labels]))
        arows = []
        for aid, g in sim.get("archetypes", {}).items():
            if not g.get("n"):
                continue
            fm = g["milestones"].get("all_main_unlocks")
            arows.append([aid, g["n"], M(g["play_minutes"]["p50"]), N(g["purchases"]["p50"]), M(g["max_gap"]["p50"]),
                          (_pct(fm["reached_share"]) if fm else "0%"), _pct(g["stalled_share"]), _pct(g["payer_share"])])
        add(("table", ["Archetype", "Players", "Total play (median)", "Purchases", "Longest time between purchases (median)", "Reached all main unlocks", "Stalled", "Simulated payers"], arows))
    else:
        add(("p", "Not run."))

    # 7 risks
    add(("h", 2, "Major risks"))
    risks = [f for f in F if f["severity"] in ("Critical", "High")]
    if risks:
        for f in risks[:20]:
            add(("p", "**[%s] %s** %s%s" % (f["severity"], f["title"], f["detail"], " _Where: %s._" % f["location"] if f.get("location") else "")))
    else:
        add(("p", "None at Critical or High severity."))

    # 8 exploits
    add(("h", 2, "Exploit findings"))
    ex = b.get("exploits")
    exf = [f for f in F if f["category"] == "exploit_resistance"]
    if ex:
        add(("p", "%d files scanned (%d server-side), %d remote handlers inspected. %s" % (ex["files_scanned"], ex["server_files"], len(ex["handlers"]), ex["disclaimer"])))
    else:
        add(("p", "No source code was scanned in this run, so only profile-level exploit checks apply. Run exploit_analyzer.py on the game's Luau source for transaction-level findings."))
    if exf:
        add(("table", ["Severity", "Finding", "Where", "Status", "Confidence"], _finding_rows(exf)))
        for f in exf[:12]:
            snip = (f.get("evidence") or {}).get("snippet")
            if snip:
                add(("p", "**%s** (%s)" % (f["title"], f.get("location"))))
                add(("code", "lua", snip))
    else:
        add(("p", "No exploit findings from the checks that ran. That is not proof of safety."))

    # 9 recommendations + 10 benefits
    add(("h", 2, "Prioritized recommendations"))
    recs, groups = [], {}
    for f in F:
        if f["severity"] == "Low":
            continue
        if f["code"] in groups:
            if f.get("location") and f["location"] not in groups[f["code"]]:
                groups[f["code"]].append(f["location"])
            continue
        groups[f["code"]] = [f["location"]] if f.get("location") else []
        recs.append(f)
    recs.sort(key=lambda f: (SEV_RANK[f["severity"]], 0 if f.get("status") == "confirmed" else 1))

    def where(f):
        locs = groups[f["code"]]
        return (", ".join(locs[:3]) + (" (+%d more)" % (len(locs) - 3) if len(locs) > 3 else "")) or "-"

    if recs:
        add(("table", ["#", "Severity", "Change", "Where", "Confidence"],
             [[i + 1, f["severity"], f.get("recommendation") or ("Fix: %s. %s" % (f["title"], f["detail"].split(". ")[0])), where(f),
               "%s / %s" % (f.get("status"), f.get("confidence"))] for i, f in enumerate(recs[:20])]))
    else:
        add(("p", "No changes recommended by the checks that ran."))
    add(("h", 2, "Expected benefits"))
    opt = b.get("optimization")
    if opt and opt.get("changes"):
        add(("p", "Quantified by re-simulating the proposed profile (%s)." % opt["status"]))
        add(("table", ["Parameter", "Current", "Proposed", "Target", "Result"],
             [[c["parameter"], N(c["old_value"]), N(c["new_value"])] + (
                 ["%s = %.2f" % (c["metric"], c["target_minutes"]), "%.2f" % c["result_minutes"] if c.get("result_minutes") is not None else "n/a"]
                 if c["metric"] == "max_forced_wait_ratio" else ["%s = %s" % (c["metric"], M(c["target_minutes"])), M(c.get("result_minutes"))])
              for c in opt["changes"]]))
        bm, am = opt["before"]["measurements"], opt["after"]["measurements"]
        add(("table", ["Measure", "Before", "After"],
             [["First purchase", M(bm.get("time_to_first_purchase")), M(am.get("time_to_first_purchase"))],
              ["Longest wait", M(bm.get("max_gap")), M(am.get("max_gap"))],
              ["All main unlocks", M(bm.get("time_to_all_main_unlocks")), M(am.get("time_to_all_main_unlocks"))],
              ["Findings resolved", "-", ", ".join(opt.get("resolved_codes") or ["none"])],
              ["New findings", "-", ", ".join(opt.get("new_codes") or ["none"])]]))
    elif recs:
        items = []
        for f in recs[:10]:
            ev = f.get("evidence") or {}
            if "wait_minutes" in ev:
                items.append("%s: removes a %s wait (target %s) at %s of play." % (f.get("location") or f["code"], M(ev["wait_minutes"]), M(ev.get("allowed_minutes")), M(ev.get("start_minute"))))
            elif "payback_minutes" in ev and "typical_payback_minutes" in ev:
                items.append("%s: payback falls from %s toward the typical %s." % (f.get("location") or f["code"], M(ev["payback_minutes"]), M(ev["typical_payback_minutes"])))
            elif "speedup" in ev:
                items.append("%s: narrows the paid/free gap from %s." % (f.get("location") or f["code"], _x(ev["speedup"])))
            else:
                items.append("%s: closes '%s'." % (f.get("location") or f["code"], f["title"]))
        add(("ul", items))
        add(("note", "Benefits above restate the measured problem each change removes. To quantify a specific fix, run economy_optimizer.py or edit a copy of the profile and re-run the audit; do not treat these as retention or revenue predictions."))
    else:
        add(("p", "Nothing to quantify."))

    # extra sections when present
    fc = b.get("forecast")
    if fc:
        add(("h", 2, "Revenue scenarios"))
        add(("note", fc["disclaimer"]))
        cur = fc["currency"]
        rows = []
        for name, s in fc["scenarios"].items():
            m, be = s["monthly"], s["break_even"]
            rows.append([name, "{:,.0f}".format(s["daily"]["dau"]), N(m["gross_robux"]), N(m["earned_robux"]), "{:,.0f}".format(m["devex_cash"]),
                         "{:,.0f}".format(m["gross_profit"]), "{:,.0f}".format(m["operating_profit"]), "{:,.0f}".format(be["dau"]) if be.get("dau") else "n/a"])
        add(("table", ["Scenario", "DAU", "Gross R$ / month", "Earned R$ / month", "DevEx cash (%s)" % cur, "Gross profit", "Operating profit", "Break-even DAU"], rows))
        imgs("forecast")
        q = fc.get("ad_spend_question")
        if q:
            add(("table", ["Scenario", "Ad spend / day", "DAU to cover ads", "CCU to cover ads", "DAU to cover all costs", "CCU to cover all costs"],
                 [[n, "{:,.0f} {}".format(v["ads_only"].get("ad_spend_per_day", 0), cur), N(v["ads_only"].get("dau")), N(v["ads_only"].get("ccu")),
                   N(v["all_costs"].get("dau")), N(v["all_costs"].get("ccu"))] for n, v in q.items()]))
    ads = b.get("ads")
    if ads:
        add(("h", 2, "Advertising unit economics"))
        add(("note", ads["disclaimer"]))
        add(("table", ["Measure", "Value"],
             [["Spend", "{:,.2f} {}".format(ads["spend"], ads["currency"])], ["Plays acquired", N(ads["plays"])], ["Cost per play", "%.4f" % ads["cost_per_play"]],
              ["Cost per qualified player", "%.4f" % ads["cost_per_qualified_player"] if ads.get("cost_per_qualified_player") else "n/a"],
              ["LTV per acquired player (%d days)" % ads["horizon_days"], "%.4f" % ads["ltv_per_acquired_player"]], ["LTV : CAC", "%.2f" % ads["ltv_cac"]],
              ["ROAS", ", ".join("%s %.0f%%" % (k, 100 * v) for k, v in ads["roas"].items())],
              ["Payback day", ads["payback_day"] if ads["payback_day"] is not None else "not within horizon"],
              ["Break-even cost per play", "%.4f" % ads["break_even_cost_per_play"]], ["Cohort profit", "{:,.2f}".format(ads["cohort_profit"])],
              ["Sustainable daily spend", "{:,.2f}".format(ads["budget"]["sustainable_daily_spend"]) if ads["budget"].get("sustainable_daily_spend") else "set cash.max_drawdown to compute"]]))
        imgs("ads")
    up = b.get("update")
    if up:
        add(("h", 2, "Update impact"))
        add(("p", up["method"]))
        d = up["diff"]
        add(("p", "Added %d, removed %d, changed %d entries." % (len(d["added"]), len(d["removed"]), len(d["changed"]))))
        if up.get("requires_approval"):
            add(("p", "**Needs explicit approval before shipping:**"))
            add(("ul", up["requires_approval"]))
        imgs("update")
        rows = [[r["milestone"], M(r["before_p50"]), M(r["after_p50"]), _x(r["ratio"]), _pct(r["before_reached"]), _pct(r["after_reached"])]
                for r in up["new_players"]["milestones"][:16]]
        if rows:
            add(("table", ["Milestone (new players)", "Current", "Proposed", "Ratio", "Reached (current)", "Reached (proposed)"], rows))
        ve = up["veterans"]["end"]
        if ve:
            add(("table", ["Existing players, %s" % ve.get("checkpoint"), "Current", "Proposed"],
                 [["Median income / min", N(ve.get("income_p50_before")), N(ve.get("income_p50_after"))],
                  ["Wait for next purchase", M(ve.get("next_wait_before")), M(ve.get("next_wait_after"))],
                  ["Balance held (as income time)", M(ve.get("idle_minutes_before")), M(ve.get("idle_minutes_after"))],
                  ["Spent / earned", _pct(ve.get("sink_source_before")), _pct(ve.get("sink_source_after"))],
                  ["Nothing left to buy", _pct(ve.get("nothing_to_buy_before")), _pct(ve.get("nothing_to_buy_after"))]]))

    # 11 supporting calculations
    add(("h", 2, "Supporting calculations"))
    add(("ul", [
        "Payback (minutes) = price / (income per minute x relative income gain). Wait = (price - balance) / income per minute.",
        "A wait is flagged when it exceeds max(base, fraction x minutes played) and, for a cliff, a multiple of the preceding waits. Targets used: %s."
        % ", ".join("%s=%s" % (k, v) for k, v in sorted((prog.get("targets") or {}).items()) if k in ("max_wait_base_minutes", "max_wait_fraction_of_playtime", "cliff_ratio", "first_purchase_max_minutes")),
        "Purchasing power = balance / income per minute (how long the balance took to earn). Sink/source ratio = currency spent / currency earned.",
        "USD per sale = Robux price x creator share x DevEx rate; gross Robux, earned Robux and cash are kept separate throughout.",
        "Rubric category score = 100 - sum(severity penalty x status factor x confidence factor), repeated codes decayed; overall = weighted mean of assessed categories.",
    ]))
    if F:
        add(("table", ["Severity", "Code", "Finding", "Where", "Status", "Confidence"],
             [[f["severity"], f["code"], f["title"], f.get("location") or "-", f.get("status", ""), f.get("confidence", "")] for f in F]))

    # 12 sources
    add(("h", 2, "Relevant source references"))
    refs = []
    for d in (pdata.get("meta") or {}).get("discovered_from", []):
        refs.append("Profile built from: %s" % d)
    urls = sorted({f["source"] for f in F if f.get("source")})
    refs += ["Policy/documentation: %s" % u for u in urls]
    locs = sorted({f["location"].split(":")[0] if not f["location"].startswith(("profile:", "catalog:")) else f["location"] for f in F if f.get("location")})[:25]
    refs += ["Referenced: %s" % l for l in locs]
    if price.get("rates_as_of"):
        refs.append("Platform rates file dated %s (templates/platform_rates.json)." % price["rates_as_of"])
    add(("ul", refs or ["None recorded."]))

    # 13 confidence
    add(("h", 2, "Confidence levels"))
    st = {}
    for f in F:
        st[f.get("status", "confirmed")] = st.get(f.get("status", "confirmed"), 0) + 1
    add(("table", ["Area", "Confidence", "Why"], [
        ["Progression timings", "High for the model", "Deterministic arithmetic on the profile; as accurate as the profile is."],
        ["Profile accuracy", "High" if not (pdata.get("meta") or {}).get("unknowns") else "Medium",
         "%d unknowns recorded in the profile." % len((pdata.get("meta") or {}).get("unknowns", []))],
        ["Player distributions", "Medium", "Archetype behaviour is assumed, not measured."],
        ["Monetization impact", "Medium", "Uses the reference player and explicit spending assumptions."],
        ["Exploit findings", "Low to medium", "Static patterns; each needs the cited code read to confirm."],
        ["Revenue / advertising", "Low", "Entirely driven by input assumptions; shown as scenarios."],
    ]))
    add(("p", "Findings by status: %s." % (", ".join("%d %s" % (v, k) for k, v in sorted(st.items())) or "none")))

    # 14 assumptions, 15 limitations
    add(("h", 2, "Assumptions"))
    a = list(b.get("assumptions") or [])
    a += (pdata.get("meta") or {}).get("assumptions", [])
    for aid, g in (sim.get("archetypes") or {}).items():
        if g.get("spending_assumption"):
            a.append("Archetype %s: %s" % (aid, g["spending_assumption"]))
    add(("ul", list(dict.fromkeys(a)) or ["None recorded."]))
    add(("h", 2, "Limitations"))
    add(("ul", list(dict.fromkeys(list(b.get("limitations") or []) + list(b.get("warnings") or []))) or ["None recorded."]))
    return B


# ------------------------------------------------------------------ renderers
def _md_cell(v):
    return str(v).replace("|", "\\|").replace("\n", " ")


def render_markdown(blocks, chart_dir="charts"):
    out = []
    for b in blocks:
        k = b[0]
        if k == "h":
            out.append("%s %s\n" % ("#" * b[1], b[2]))
        elif k == "p":
            out.append(b[1] + "\n")
        elif k == "note":
            if b[1]:
                out.append("> %s\n" % b[1])
        elif k == "ul":
            out.append("\n".join("- %s" % i for i in b[1]) + "\n")
        elif k == "table":
            out.append("| " + " | ".join(_md_cell(h) for h in b[1]) + " |")
            out.append("|" + "|".join(" --- " for _ in b[1]) + "|")
            for r in b[2]:
                out.append("| " + " | ".join(_md_cell(c) for c in r) + " |")
            out.append("")
        elif k == "img":
            out.append("![%s](%s/%s)\n\n*%s*\n" % (b[2], chart_dir, b[1], b[3]))
        elif k == "svg":
            out.append("![%s](%s/%s)\n" % (b[3], chart_dir, b[1]))
        elif k == "code":
            out.append("```%s\n%s\n```\n" % (b[1], b[2]))
    return "\n".join(out)


def _inline(text):
    t = html.escape(str(text))
    import re
    t = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", t)
    t = re.sub(r"(?<![\w*])_(.+?)_(?![\w])", r"<em>\1</em>", t)
    return t


_CSS = """
:root{--bg:#f9f9f7;--card:#fcfcfb;--ink:#0b0b0b;--ink2:#52514e;--line:#e1e0d9}
@media (prefers-color-scheme: dark){:root{--bg:#0d0d0d;--card:#1a1a19;--ink:#f0efec;--ink2:#c3c2b7;--line:#2c2c2a}}
body{background:var(--bg);color:var(--ink);font:15px/1.55 system-ui,-apple-system,"Segoe UI",sans-serif;margin:0}
main{max-width:920px;margin:0 auto;padding:32px 16px 80px}
h1{font-size:26px;margin:0 0 8px}h2{font-size:19px;margin:40px 0 10px;padding-top:16px;border-top:1px solid var(--line)}h3{font-size:16px}
p,li{color:var(--ink2)}strong{color:var(--ink)}
.tw{overflow-x:auto;margin:12px 0}table{border-collapse:collapse;width:100%;font-size:13px;font-variant-numeric:tabular-nums}
th,td{text-align:left;padding:6px 10px;border-bottom:1px solid var(--line);vertical-align:top}th{color:var(--ink2);font-weight:600}
figure{margin:16px 0;background:var(--card);border:1px solid var(--line);border-radius:8px;padding:8px;overflow-x:auto}
figcaption{font-size:12px;color:var(--ink2);padding:4px 8px}svg{max-width:100%;height:auto}
blockquote{margin:12px 0;padding:8px 14px;border-left:3px solid var(--line);color:var(--ink2);font-size:13px}
pre{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:12px;overflow-x:auto;font-size:12px}
.sev-Critical{color:#d03b3b;font-weight:600}.sev-High{color:#c8552c;font-weight:600}
"""


def render_html(blocks, chart_dir, title="Economy report"):
    o = ['<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">',
         "<title>%s</title><style>%s</style></head><body><main>" % (html.escape(title), _CSS)]
    for b in blocks:
        k = b[0]
        if k == "h":
            o.append("<h%d>%s</h%d>" % (b[1], _inline(b[2]), b[1]))
        elif k == "p":
            o.append("<p>%s</p>" % _inline(b[1]))
        elif k == "note":
            if b[1]:
                o.append("<blockquote>%s</blockquote>" % _inline(b[1]))
        elif k == "ul":
            o.append("<ul>%s</ul>" % "".join("<li>%s</li>" % _inline(i) for i in b[1]))
        elif k == "table":
            o.append('<div class="tw"><table><thead><tr>%s</tr></thead><tbody>' % "".join("<th>%s</th>" % _inline(h) for h in b[1]))
            for r in b[2]:
                o.append("<tr>%s</tr>" % "".join('<td%s>%s</td>' % (' class="sev-%s"' % c if c in ("Critical", "High") else "", _inline(c)) for c in r))
            o.append("</tbody></table></div>")
        elif k in ("img", "svg"):
            if k == "svg":
                content, cap = b[2], b[3]
            else:
                path = os.path.join(chart_dir, b[1])
                if os.path.exists(path):
                    with open(path, encoding="utf-8") as fh:
                        content = fh.read()
                else:
                    content = "<p>missing chart %s</p>" % html.escape(b[1])
                cap = b[3]
            o.append("<figure>%s<figcaption>%s</figcaption></figure>" % (content, _inline(cap)))
        elif k == "code":
            if b[1] == "mermaid":
                o.append("<details><summary>Mermaid source for the flow diagram</summary><pre>%s</pre></details>" % html.escape(b[2]))
            else:
                o.append("<pre>%s</pre>" % html.escape(b[2]))
    o.append("</main></body></html>")
    return "\n".join(o)


def write_report(bundle, out_dir, charts=None, basename="report"):
    """Writes report.md, report.html and charts/economic_flow.svg. Returns paths."""
    os.makedirs(out_dir, exist_ok=True)
    chart_dir = os.path.join(out_dir, "charts")
    os.makedirs(chart_dir, exist_ok=True)
    blocks = build_blocks(bundle, charts)
    for b in blocks:
        if b[0] == "svg":
            with open(os.path.join(chart_dir, b[1]), "w", encoding="utf-8") as f:
                f.write(b[2])
    md = os.path.join(out_dir, basename + ".md")
    ht = os.path.join(out_dir, basename + ".html")
    with open(md, "w", encoding="utf-8") as f:
        f.write(render_markdown(blocks))
    with open(ht, "w", encoding="utf-8") as f:
        f.write(render_html(blocks, chart_dir, "%s - economy report" % (bundle.get("profile") or {}).get("name", "Economy")))
    return {"markdown": md, "html": ht, "charts": chart_dir}
