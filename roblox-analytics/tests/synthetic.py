#!/usr/bin/env python3
"""SYNTHETIC data generator for testing and demonstrating the roblox-analytics skill.

Everything produced here is invented by a seeded simulator. It describes no real experience and
must never be presented as real performance data. Each scenario plants one known problem so the
tests can check that the analysis tools find it.

  python tests/synthetic.py --list
  python tests/synthetic.py --scenario poor_onboarding --out examples/poor_onboarding
"""
from __future__ import annotations

import argparse
import copy
import json
import math
import random
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from ralib.io import write_csv  # noqa: E402

UTC = timezone.utc
START = date(2026, 9, 1)
PRODUCTS = [("vip_pass", "VIP Pass", 399, 0.25), ("coins_small", "Coin Pack S", 49, 0.5), ("speed_boost", "Speed Boost", 99, 0.25)]
FUNNEL = [("Joined", 1.0), ("First action", 0.88), ("First reward", 0.92), ("First upgrade", 0.86), ("Round complete", 0.88)]

BASE = {
    "seed": 11, "days": 35, "organic_per_day": 120, "creatives": [], "funnel": FUNNEL,
    "session_median": 620, "first_session_median": 600, "d1": 0.30, "decay": 0.75, "participation": 0.8,
    "shop_view_p": 0.35, "buy_p": 0.05, "source_rate": 100, "sink_rate": 92, "source_growth": 0.0,
    "update": None, "revenue_spike": None, "partial_last_day": True, "claimed_attribution": None,
}

SCENARIOS = {
    "healthy_baseline": {},
    "poor_onboarding": {"funnel": [("Joined", 1.0), ("First action", 0.42), ("First reward", 0.92), ("First upgrade", 0.86), ("Round complete", 0.88)],
                        "first_session_median": 130, "d1": 0.12},
    "low_first_session_engagement": {"first_session_median": 100, "session_median": 240, "participation": 0.22, "d1": 0.14},
    "high_session_weak_retention": {"session_median": 1500, "first_session_median": 1500, "d1": 0.08},
    "strong_retention_weak_monetization": {"d1": 0.46, "decay": 0.6, "buy_p": 0.0012},
    "unprofitable_acquisition": {"creatives": [{"name": "thumb_action", "campaign": "launch_push", "per_day": 150, "ctr": 0.012, "cpp": 0.55, "d1_mult": 0.9, "buy_mult": 1.0},
                                               {"name": "thumb_logo", "campaign": "launch_push", "per_day": 120, "ctr": 0.009, "cpp": 0.70, "d1_mult": 0.85, "buy_mult": 1.0}]},
    "economy_inflation": {"source_growth": 0.07, "sink_rate": 45},
    "misleading_attribution": {"creatives": [{"name": "thumb_gameplay", "campaign": "always_on", "per_day": 70, "ctr": 0.010, "cpp": 0.03, "d1_mult": 1.0, "buy_mult": 1.0},
                                             {"name": "thumb_clickbait", "campaign": "always_on", "per_day": 70, "ctr": 0.034, "cpp": 0.03, "d1_mult": 0.33, "buy_mult": 0.3}],
                               "claimed_attribution": "assumed_all_revenue"},
    "revenue_anomaly": {"revenue_spike": {"day": 26, "mult": 7.0}},
    "successful_update": {"d1": 0.22, "update": {"day": 18, "version": "v2", "label": "Daily quests + faster onboarding", "d1": 0.34}},
    "strong_launch_rapid_decline": {"days": 30, "organic_per_day": 60, "launch_burst": {"days": 6, "per_day": 600}, "d1": 0.07, "decay": 1.1},
}


def _lognormal(rng: random.Random, median: float, sigma: float = 0.6) -> float:
    return median * math.exp(rng.gauss(0, sigma))


def simulate(scenario: str = "healthy_baseline", **overrides) -> dict:
    """Returns {'events': [...typed rows...], 'ads': [...], 'profile': {...}, 'params': {...}}."""
    p = {**copy.deepcopy(BASE), **copy.deepcopy(SCENARIOS[scenario]), **overrides}
    rng = random.Random(p["seed"])
    days = p["days"]
    events: list[dict] = []
    ads: list[dict] = []
    daily_revenue = [0.0] * days
    cohort_stats: dict = {}
    pid = 0

    def emit(ts: datetime, player: dict, event: str, **kw):
        row = {"timestamp": ts.strftime("%Y-%m-%dT%H:%M:%SZ"), "ts": ts, "date": ts.date(), "player_id": player["id"], "event": event,
               "device": player["device"], "source": player["source"], "campaign": player.get("campaign"), "creative": player.get("creative"),
               "version": player["version"]}
        row.update(kw)
        events.append(row)

    def new_player(day: int, creative: dict | None) -> dict:
        nonlocal pid
        pid += 1
        upd = p["update"]
        pl = {"id": f"p{pid:06d}", "first": day, "device": rng.choices(["phone", "desktop", "tablet", "console"], [0.55, 0.3, 0.1, 0.05])[0],
              "version": upd["version"] if upd and day >= upd["day"] else "v1", "balance": 0.0, "d1_mult": 1.0, "buy_mult": 1.0}
        if creative:
            pl.update(source="sponsored", campaign=creative["campaign"], creative=creative["name"], d1_mult=creative["d1_mult"], buy_mult=creative["buy_mult"])
        else:
            pl["source"] = rng.choices(["home", "search", "friend"], [0.6, 0.25, 0.15])[0]
        return pl

    def play_day(pl: dict, day: int):
        d0 = datetime(START.year, START.month, START.day, tzinfo=UTC) + timedelta(days=day)
        t = d0 + timedelta(seconds=rng.uniform(0, 20 * 3600))
        first = day == pl["first"]
        dur = max(20.0, _lognormal(rng, p["first_session_median"] if first else p["session_median"]))
        dur = min(dur, 3 * 3600)
        sid = f"{pl['id']}-{day}"
        emit(t, pl, "session_start", session_id=sid)
        cursor = t
        if first:
            for i, (name, prob) in enumerate(p["funnel"], start=1):
                if i > 1 and rng.random() > prob:
                    break
                cursor = cursor + timedelta(seconds=rng.uniform(5, max(6, dur / (len(p["funnel"]) + 1))))
                emit(cursor, pl, "funnel_step", session_id=sid, funnel="onboarding", step=float(i), step_name=name)
        if rng.random() < p["participation"]:
            cursor = cursor + timedelta(seconds=rng.uniform(5, 60))
            emit(cursor, pl, "round_start", session_id=sid, mode="race")
            if rng.random() < 0.8:
                emit(cursor + timedelta(seconds=rng.uniform(20, 90)), pl, "round_complete", session_id=sid, mode="race")
        growth = 1 + p["source_growth"] * day
        gained = p["source_rate"] * growth * rng.uniform(0.5, 1.5)
        pl["balance"] += gained
        emit(cursor + timedelta(seconds=10), pl, "economy", session_id=sid, currency="Coins", flow="source", amount=round(gained, 1),
             balance=round(pl["balance"], 1), transaction_type="Gameplay")
        spend = min(pl["balance"], p["sink_rate"] * rng.uniform(0.5, 1.5))
        if spend > 1:
            pl["balance"] -= spend
            emit(cursor + timedelta(seconds=20), pl, "economy", session_id=sid, currency="Coins", flow="sink", amount=round(spend, 1),
                 balance=round(pl["balance"], 1), transaction_type="Shop")
        if rng.random() < p["shop_view_p"]:
            prod = rng.choices(PRODUCTS, [w for *_, w in PRODUCTS])[0]
            emit(cursor + timedelta(seconds=30), pl, "shop_impression", session_id=sid, product_id=prod[0])
            mult = pl["buy_mult"] * (p["revenue_spike"]["mult"] if p["revenue_spike"] and day == p["revenue_spike"]["day"] else 1.0)
            if rng.random() < min(1.0, p["buy_p"] * mult / p["shop_view_p"] * (2.2 if prod[0] == "coins_small" else 0.6)):
                emit(cursor + timedelta(seconds=45), pl, "purchase", session_id=sid, product_id=prod[0], product_type="developer_product" if prod[0] != "vip_pass" else "gamepass",
                     robux=float(prod[2]))
                daily_revenue[day] += prod[2]
                pl["revenue"] = pl.get("revenue", 0) + prod[2]
        emit(t + timedelta(seconds=dur), pl, "session_end", session_id=sid, value=round(dur, 1))

    for day in range(days):
        arrivals = [None] * (p["organic_per_day"] + (p.get("launch_burst", {}).get("per_day", 0) if day < p.get("launch_burst", {}).get("days", 0) else 0))
        for c in p["creatives"]:
            arrivals += [c] * c["per_day"]
        for creative in arrivals:
            pl = new_player(day, creative)
            upd = p["update"]
            d1 = (upd["d1"] if upd and day >= upd["day"] and "d1" in upd else p["d1"]) * pl["d1_mult"]
            play_day(pl, day)
            returned_d1 = False
            for n in range(1, days - day):
                if rng.random() < min(1.0, d1 * n ** (-p["decay"])):
                    play_day(pl, day + n)
                    returned_d1 = returned_d1 or n == 1
            if creative:
                cs = cohort_stats.setdefault((day, creative["name"]), {"new": 0, "d1": 0, "robux": 0.0})
                cs["new"] += 1
                cs["d1"] += returned_d1
                cs["robux"] += pl.get("revenue", 0)

    last_full = days - 1
    if p["partial_last_day"]:
        cutoff = datetime(START.year, START.month, START.day, 10, 0, tzinfo=UTC) + timedelta(days=days - 1)
        events = [e for e in events if e["ts"] <= cutoff]
        last_full = days - 2
    events.sort(key=lambda e: e["ts"])

    for c in p["creatives"]:
        for day in range(days):
            cs = cohort_stats.get((day, c["name"]), {"new": 0, "d1": 0, "robux": 0.0})
            plays = round(cs["new"] * 1.08)
            clicks = round(plays / 0.6)
            claimed, method = cs["robux"], "cohort_tracked"
            if p["claimed_attribution"] == "assumed_all_revenue":
                claimed, method = daily_revenue[day], "assumed_all_revenue"  # every creative "claims" the whole day's revenue
            ads.append({"date": (START + timedelta(days=day)).isoformat(), "campaign": c["campaign"], "creative": c["name"], "audience": "all",
                        "impressions": round(clicks / c["ctr"]), "clicks": clicks, "plays": plays, "spend": round(plays * c["cpp"], 2), "spend_currency": "USD",
                        "new_users": cs["new"], "d1_retained": cs["d1"] if day + 1 <= last_full else None,
                        "attributed_robux": round(claimed, 1), "attribution_method": method})
    profile = make_profile(scenario, p)
    return {"events": events, "ads": ads, "profile": profile, "params": p, "last_complete_date": START + timedelta(days=last_full)}


def make_profile(scenario: str, p: dict) -> dict:
    prof = {
        "name": f"SYNTHETIC — {scenario}", "synthetic": True, "genre": "racing", "release_date": START.isoformat(), "development_stage": "launched", "track": 1,
        "supported_devices": ["phone", "tablet", "desktop", "console"], "core_loop": "race, earn coins, upgrade car, race again",
        "expected_session_minutes": 10, "revenue_basis": "gross",
        "gamepasses": [{"id": "vip_pass", "name": "VIP Pass", "price_robux": 399, "type": "gamepass"}],
        "developer_products": [{"id": "coins_small", "name": "Coin Pack S", "price_robux": 49, "type": "developer_product"},
                               {"id": "speed_boost", "name": "Speed Boost", "price_robux": 99, "type": "developer_product"}],
        "costs_usd_monthly": {"maintenance": 60, "infrastructure": 10},
        "benchmarks": {
            "_note": "SYNTHETIC thresholds chosen for the simulator; not industry benchmarks",
            "d1_retention": {"weak": 0.20, "strong": 0.35, "source": "synthetic test profile"},
            "d7_retention": {"weak": 0.05, "strong": 0.12, "source": "synthetic test profile"},
            "median_session_seconds": {"weak": 300, "strong": 600, "source": "synthetic test profile"},
            "median_first_session_seconds": {"weak": 300, "strong": 600, "source": "synthetic test profile"},
            "payer_conversion_daily": {"weak": 0.01, "strong": 0.04, "source": "synthetic test profile"},
            "onboarding_step_conversion": {"weak": 0.6, "strong": 0.85, "source": "synthetic test profile"},
        },
        "funnels": [{"name": "new_player", "window_hours": 24, "steps":
                     [{"name": n, "where": {"event": "funnel_step", "funnel": "onboarding", "step": i}} for i, (n, _) in enumerate(p["funnel"], start=1)]
                     + [{"name": "Saw shop", "where": {"event": "shop_impression"}, "expected_low": True},
                        {"name": "First purchase", "where": {"event": "purchase"}, "expected_low": True}]}],
        "assumptions": {"as_of": date.today().isoformat(), "_note": "SYNTHETIC placeholder rates for tests; look up real values before real use",
                        "creator_share": 0.7, "devex_usd_per_robux": 0.004, "devex_min_robux": 30000, "sales_hold_days": 7,
                        "devex_processing_days": 14, "devex_eligible": True, "ltv_horizon_days": 90},
        "update_history": [],
    }
    if p["update"]:
        prof["update_history"].append({"date": (START + timedelta(days=p["update"]["day"])).isoformat(), "version": p["update"]["version"], "label": p["update"]["label"]})
    return prof


def experiment_rows(kind: str, seed: int = 5) -> tuple[dict, list[dict]]:
    """Per-user experiment data. kind: 'significant' | 'inconclusive' | 'srm' | 'guardrail'."""
    rng = random.Random(seed)
    cfg = {"significant": (9000, 9000, 0.300, 0.345, 600, 600), "inconclusive": (1500, 1500, 0.300, 0.312, 600, 600),
           "srm": (9000, 7600, 0.300, 0.345, 600, 600), "guardrail": (9000, 9000, 0.300, 0.345, 600, 480)}[kind]
    n_c, n_t, p_c, p_t, s_c, s_t = cfg
    spec = {
        "id": f"onboarding_{kind}", "experience": "SYNTHETIC", "area": "onboarding",
        "hypothesis": "If new players skip the long tutorial, D1 retention rises by about 10% because they reach the first race sooner.",
        "control": "control", "treatments": ["short_tutorial"], "allocation": {"control": 50, "short_tutorial": 50},
        "randomization_unit": "player", "population": "new players", "exposure_event": "first join",
        "primary_metric": {"name": "d1_returned", "type": "proportion", "baseline": 0.30, "mde_relative": 0.10, "direction": "increase"},
        "secondary_metrics": [{"name": "completed_first_race", "type": "proportion"}],
        "guardrails": [{"name": "first_session_seconds", "type": "mean", "direction": "increase", "max_relative_harm": 0.10}],
        "alpha": 0.05, "power": 0.8, "expected_daily_eligible_users": 1200, "min_duration_days": 14, "max_duration_days": 42,
        "stopping_criteria": ["planned sample reached and 14 days elapsed", "guardrail breach"], "confounders": ["weekend traffic mix", "ad campaign changes"],
        "implementation": "custom_assignment",
    }
    rows = []
    for variant, n, pr, sess in (("control", n_c, p_c, s_c), ("short_tutorial", n_t, p_t, s_t)):
        for i in range(n):
            rows.append({"player_id": f"{variant[:1]}{i}", "variant": variant,
                         "exposure_date": (START + timedelta(days=i % 15)).isoformat(),
                         "d1_returned": int(rng.random() < pr), "completed_first_race": int(rng.random() < (0.62 if variant == "control" else 0.66)),
                         "first_session_seconds": round(max(20.0, _lognormal(rng, sess)), 1)})
    return spec, rows


EVENT_COLUMNS = ["timestamp", "player_id", "session_id", "event", "funnel", "step", "step_name", "value", "device", "source", "campaign", "creative",
                 "version", "mode", "product_id", "product_type", "robux", "currency", "flow", "amount", "balance", "transaction_type"]


def write_dataset(sim: dict, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    write_csv(out / "events.csv", sim["events"], EVENT_COLUMNS)
    if sim["ads"]:
        write_csv(out / "ads.csv", sim["ads"])
    (out / "game_profile.json").write_text(json.dumps(sim["profile"], indent=2), encoding="utf-8")
    (out / "README.txt").write_text("SYNTHETIC DATA generated by tests/synthetic.py. Not a real experience. Do not cite these numbers.\n", encoding="utf-8")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--scenario", default="healthy_baseline", choices=sorted(SCENARIOS))
    ap.add_argument("--out")
    ap.add_argument("--days", type=int, help="override the number of simulated days")
    ap.add_argument("--organic-per-day", type=int, help="override organic new players per day")
    ap.add_argument("--experiment", choices=["significant", "inconclusive", "srm", "guardrail"],
                    help="write an experiment spec + per-user data instead of a game dataset")
    a = ap.parse_args(argv)
    if a.experiment:
        if not a.out:
            print("ERROR: --out is required", file=sys.stderr)
            return 1
        spec, rows = experiment_rows(a.experiment)
        out = Path(a.out)
        out.mkdir(parents=True, exist_ok=True)
        (out / f"experiment_{a.experiment}.json").write_text(json.dumps(spec, indent=2), encoding="utf-8")
        write_csv(out / f"experiment_{a.experiment}.csv", rows)
        print(f"SYNTHETIC experiment '{a.experiment}': {len(rows):,} users -> {out}")
        return 0
    if a.list:
        print("\n".join(sorted(SCENARIOS)))
        return 0
    if not a.out:
        print("ERROR: --out is required", file=sys.stderr)
        return 1
    overrides = {k: v for k, v in (("days", a.days), ("organic_per_day", a.organic_per_day)) if v}
    sim = simulate(a.scenario, **overrides)
    write_dataset(sim, Path(a.out))
    print(f"SYNTHETIC dataset '{a.scenario}': {len(sim['events']):,} events, {len(sim['ads'])} ad rows -> {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
