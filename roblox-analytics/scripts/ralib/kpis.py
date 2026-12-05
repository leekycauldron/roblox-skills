"""KPI snapshot for a date window, and window-over-window comparison, from an EventSet."""
from __future__ import annotations

from datetime import date, timedelta

from . import stats
from .events import EventSet
from .metrics import safe_div


def period_kpis(es: EventSet, start: date, end: date) -> dict:
    """KPIs for [start, end] inclusive (UTC dates). Counts are kept so rates can be tested."""
    lc = es.last_complete_date
    end = min(end, lc)
    days = (end - start).days + 1
    if days <= 0:
        return {"days": 0}
    active: dict = {}
    sessions = 0
    durations, revenue, purchases, payers_by_day, participants = [], 0.0, 0, {}, set()
    errors = 0
    for r in es.rows:
        d = r["date"]
        if d < start or d > end:
            continue
        active.setdefault(d, set()).add(r["player_id"])
        ev = r["event"]
        if ev == "session_start":
            sessions += 1
        elif ev == "session_end" and r.get("value") is not None:
            durations.append(r["value"])
        elif ev == "purchase" and r.get("robux"):
            revenue += r["robux"]
            purchases += 1
            payers_by_day.setdefault(d, set()).add(r["player_id"])
        elif ev in ("round_start", "round_complete"):
            participants.add(r["player_id"])
        elif ev == "error":
            errors += 1
    dau_days = sum(len(s) for s in active.values())
    uniques = set().union(*active.values()) if active else set()
    new = [p for p in es.players.values() if start <= p.first_date <= end]
    first_sessions = [p.session_seconds[0] for p in new if p.session_seconds]
    out = {
        "start": start.isoformat(), "end": end.isoformat(), "days": days,
        "avg_dau": safe_div(dau_days, days), "dau_days": dau_days, "unique_users": len(uniques),
        "new_users": len(new), "new_users_per_day": len(new) / days,
        "sessions": sessions, "sessions_per_user_day": safe_div(sessions, dau_days),
        "median_session_seconds": stats.median(durations), "avg_session_seconds": safe_div(sum(durations), len(durations)),
        "median_first_session_seconds": stats.median(first_sessions),
        "short_first_session_share": safe_div(sum(1 for s in first_sessions if s < 180), len(first_sessions)),
        "revenue_robux": revenue, "purchases": purchases,
        "payer_days": sum(len(s) for s in payers_by_day.values()),
        "payer_conversion_daily": safe_div(sum(len(s) for s in payers_by_day.values()), dau_days),
        "arpdau_robux": safe_div(revenue, dau_days),
        "participation_rate": safe_div(len(participants & uniques), len(uniques)) if participants else None,
        "errors_per_session": safe_div(errors, sessions) if errors else None,
    }
    for n in (1, 7, 30):
        mature = [p for p in new if p.first_date + timedelta(days=n) <= lc]
        k = sum(1 for p in mature if p.first_date + timedelta(days=n) in p.active_dates)
        out[f"d{n}_retention"] = safe_div(k, len(mature))
        out[f"d{n}_k"], out[f"d{n}_n"] = k, len(mature)
    return out


RATE_COUNTS = {"d1_retention": ("d1_k", "d1_n"), "d7_retention": ("d7_k", "d7_n"), "payer_conversion_daily": ("payer_days", "dau_days")}
COMPARE = ["avg_dau", "new_users_per_day", "sessions_per_user_day", "median_session_seconds", "median_first_session_seconds",
           "d1_retention", "d7_retention", "payer_conversion_daily", "arpdau_robux", "revenue_robux", "participation_rate"]


def compare_periods(cur: dict, prev: dict) -> list[dict]:
    rows = []
    for m in COMPARE:
        a, b = prev.get(m), cur.get(m)
        row = {"metric": m, "previous": a, "current": b, "change": safe_div((b - a), a) if (a not in (None, 0) and b is not None) else None,
               "p_value": None, "note": ""}
        if m in RATE_COUNTS and a is not None and b is not None:
            kc, nc = RATE_COUNTS[m]
            if prev.get(nc) and cur.get(nc):
                t = stats.two_proportion_test(prev[kc], prev[nc], cur[kc], cur[nc])
                row["p_value"] = t["p_value"]
                if m == "payer_conversion_daily":
                    row["note"] = "user-days are not independent; p-value is optimistic"
        if m == "revenue_robux" and cur.get("days") != prev.get("days"):
            row["note"] = "windows differ in length"
        rows.append(row)
    return rows
