#!/usr/bin/env python3
"""Snapshot public statistics for Roblox experiences (competitor research).

Reads only public, unauthenticated Roblox web endpoints, with a polite delay and back-off:
  games.roblox.com/v1/games?universeIds=            playing, visits, favorites, genre, created, updated
  games.roblox.com/v1/games/votes?universeIds=      up / down votes
  apis.roblox.com/game-passes/v1/universes/{id}/game-passes   pass names and prices (with --passes)

These endpoints are public but not part of the documented, stable Open Cloud surface: they can
change or rate-limit without notice. Each run appends timestamped rows to a CSV so you build
your own history; one snapshot says nothing about trend. Player counts and visits are NOT
revenue, and no revenue is estimated here.

Examples:
  python competitor_snapshot.py --universe-ids <id1> <id2> --out research/snapshots.csv
  python competitor_snapshot.py --ids-file competitors.txt --passes --out research/snapshots.csv
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

GAMES = "https://games.roblox.com/v1/games?universeIds={ids}"
VOTES = "https://games.roblox.com/v1/games/votes?universeIds={ids}"
PASSES = "https://apis.roblox.com/game-passes/v1/universes/{id}/game-passes?passView=Full&pageSize=100"
COLUMNS = ["captured_at_utc", "universe_id", "name", "creator", "genre", "subgenre", "playing", "visits", "favorites", "up_votes",
           "down_votes", "like_ratio", "max_players", "created", "updated", "days_since_update", "passes_for_sale", "pass_prices_robux",
           "source", "reliability"]


def get_json(url: str, delay: float, opener=urllib.request.urlopen, retries: int = 4):
    wait = delay
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "roblox-analytics-skill/1.0"})
            with opener(req, timeout=30) as resp:
                time.sleep(delay)
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503, 504) and attempt < retries:
                wait = min(60.0, max(wait, 1.0) * 2)
                time.sleep(wait)
                continue
            raise RuntimeError(f"{url} -> HTTP {e.code}. Not retried further; respect the rate limit and try later.") from e
        except urllib.error.URLError as e:
            raise RuntimeError(f"{url} -> network error: {e.reason}") from e
    return None


def snapshot(universe_ids: list[int], with_passes: bool = False, delay: float = 1.0, opener=urllib.request.urlopen,
             now: datetime | None = None) -> list[dict]:
    now = now or datetime.now(timezone.utc)
    rows = {}
    for i in range(0, len(universe_ids), 50):  # batches above 50 ids have been reported to fail
        ids = ",".join(str(x) for x in universe_ids[i:i + 50])
        for g in (get_json(GAMES.format(ids=ids), delay, opener) or {}).get("data", []):
            updated = g.get("updated")
            days = None
            if updated:
                days = (now - datetime.fromisoformat(updated.replace("Z", "+00:00"))).days
            rows[g["id"]] = {"captured_at_utc": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "universe_id": g["id"], "name": g.get("name"),
                             "creator": (g.get("creator") or {}).get("name"), "genre": g.get("genre_l1") or g.get("genre"),
                             "subgenre": g.get("genre_l2"), "playing": g.get("playing"), "visits": g.get("visits"),
                             "favorites": g.get("favoritedCount"), "max_players": g.get("maxPlayers"), "created": g.get("created"),
                             "updated": updated, "days_since_update": days, "source": "games.roblox.com (public, undocumented stability)",
                             "reliability": "official_public_point_in_time"}
        for v in (get_json(VOTES.format(ids=ids), delay, opener) or {}).get("data", []):
            if v["id"] in rows:
                up, down = v.get("upVotes") or 0, v.get("downVotes") or 0
                rows[v["id"]].update({"up_votes": up, "down_votes": down, "like_ratio": round(up / (up + down), 4) if up + down else None})
    if with_passes:
        for uid, row in rows.items():
            data = get_json(PASSES.format(id=uid), delay, opener) or {}
            prices = sorted(p["price"] for p in data.get("gamePasses", []) if p.get("isForSale") and p.get("price"))
            row["passes_for_sale"] = len(prices)
            row["pass_prices_robux"] = " ".join(str(p) for p in prices)
    missing = [u for u in universe_ids if u not in rows]
    if missing:
        print(f"WARNING: no data returned for universe id(s) {missing} (private, deleted, or a place id was given instead of a universe id)",
              file=sys.stderr)
    return list(rows.values())


def append_csv(path: str, rows: list[dict]) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    new = not p.exists()
    with p.open("a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS, extrasaction="ignore")
        if new:
            w.writeheader()
        for r in rows:
            w.writerow({k: ("" if r.get(k) is None else r.get(k)) for k in COLUMNS})


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--universe-ids", nargs="*", type=int, default=[])
    ap.add_argument("--ids-file", help="text file with one universe id per line (# comments allowed)")
    ap.add_argument("--passes", action="store_true", help="also list game-pass prices (one extra request per experience)")
    ap.add_argument("--delay", type=float, default=1.0, help="seconds between requests (default 1.0)")
    ap.add_argument("--out", required=True, help="CSV to append to")
    a = ap.parse_args(argv)
    ids = list(a.universe_ids)
    if a.ids_file:
        for line in Path(a.ids_file).read_text(encoding="utf-8").splitlines():
            line = line.split("#")[0].strip()
            if line:
                ids.append(int(line))
    if not ids:
        print("ERROR: supply --universe-ids or --ids-file", file=sys.stderr)
        return 1
    try:
        rows = snapshot(sorted(set(ids)), a.passes, a.delay)
    except RuntimeError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1
    append_csv(a.out, rows)
    print(f"Appended {len(rows)} snapshot row(s) to {a.out}")
    for r in rows:
        print(f"  {r['name']}: playing {r['playing']:,}, visits {r['visits']:,}, last updated {r['days_since_update']} day(s) ago")
    return 0


if __name__ == "__main__":
    sys.exit(main())
