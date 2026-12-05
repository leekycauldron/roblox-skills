#!/usr/bin/env python3
"""Download daily metrics for YOUR OWN experience from Roblox's official Open Cloud Analytics Query API.

Official API (beta at time of writing): POST https://apis.roblox.com/analytics-query-api/v1/universes/{id}/metrics
Docs: https://create.roblox.com/docs/cloud/guides/analytics  (metric names: .../analytics/metrics)

Requirements, all set up by the experience owner, never by this script:
  * an Open Cloud API key with the `universe.analytics:read` operation (system `universe-analytics`)
    for this universe, supplied in the environment variable ROBLOX_ANALYTICS_API_KEY
  * the universe id

The key is read from the environment only, is never written to disk or printed, and only read
requests are made. The documented limit of 30 metric queries per minute is respected. Results are
bucketed in UTC. If you have no API key, export CSVs from the Creator Dashboard instead and use
import_analytics.py: every analysis works the same either way.

Examples:
  python fetch_roblox_analytics.py --universe-id 1234567890 --start 2026-10-01 --end 2026-11-01 --out data/daily.csv
  python fetch_roblox_analytics.py --universe-id 1234567890 --start 2026-10-01 --end 2026-11-01 \
      --metric DailyActiveUsers --breakdown Platform --out data/dau_by_platform.csv
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ralib.io import write_csv, write_json  # noqa: E402

BASE = "https://apis.roblox.com/analytics-query-api/"
# API metric name -> canonical daily column. Names verified against the official guide's examples
# and metric list; check the metrics page if a query returns error 2001.
DEFAULT_METRICS = {
    "DailyActiveUsers": "dau", "DailyRevenue": "revenue_robux", "Visits": "sessions",
    "ForwardD1Retention": "d1_retention", "ForwardD7Retention": "d7_retention", "ForwardD30Retention": "d30_retention",
    "PayingUsersCVR": "payer_conversion", "AverageRevenuePerUser": "arpdau",
}
MIN_INTERVAL = 2.1  # seconds between metric queries: 30 requests/minute documented limit


class ApiError(Exception):
    pass


def http_json(method: str, url: str, key: str, body: dict | None = None) -> tuple[int, dict]:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"x-api-key": key, "Content-Type": "application/json", "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return resp.status, json.loads(resp.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        text = e.read().decode(errors="replace")
        try:
            payload = json.loads(text)
        except json.JSONDecodeError:
            payload = {"raw": text[:300]}
        return e.code, payload


def query_metric(universe_id: str, key: str, metric: str, start: str, end: str, granularity: str = "OneDay",
                 breakdown: list[str] | None = None, transport=http_json, sleep=time.sleep) -> list[dict]:
    """Return the `values` list for one metric, following long-running operations and backing off on 429/503."""
    body = {"metric": metric, "granularity": granularity, "startTime": f"{start}T00:00:00Z", "endTime": f"{end}T00:00:00Z"}
    if breakdown:
        body["breakdown"] = breakdown
    url = f"{BASE}v1/universes/{universe_id}/metrics"
    for attempt in range(5):
        status, payload = transport("POST", url, key, body)
        if status in (429, 500, 503, 504) and attempt < 4:
            if status == 429 and (payload.get("error") or {}).get("code") == 3000:
                raise ApiError(f"{metric}: data point budget exceeded; shorten the date range or use coarser granularity")
            sleep(min(60, 5 * 2 ** attempt))
            continue
        break
    if status == 401:
        raise ApiError("401 Unauthorized: the API key is missing, revoked, or lacks universe.analytics:read for this universe. "
                       "The experience owner must grant it in Creator Dashboard > Credentials; this tool cannot.")
    while status in (200, 202) and not payload.get("done", True):
        sleep(2)
        status, payload = transport("GET", BASE + payload["path"], key, None)
    if payload.get("error"):
        raise ApiError(f"{metric}: API error {payload['error'].get('code')}: {payload['error'].get('message')}")
    if status != 200:
        raise ApiError(f"{metric}: HTTP {status} {str(payload)[:200]}")
    return (payload.get("response") or {}).get("values", [])


def fetch_daily(universe_id: str, key: str, start: str, end: str, metrics: dict[str, str], breakdown: list[str] | None = None,
                transport=http_json, sleep=time.sleep) -> tuple[list[dict], dict]:
    table: dict = {}
    notes = {"failed": {}, "status_flags": {}, "metrics": list(metrics)}
    for i, (metric, column) in enumerate(metrics.items()):
        if i:
            sleep(MIN_INTERVAL)
        try:
            values = query_metric(universe_id, key, metric, start, end, "OneDay", breakdown, transport, sleep)
        except ApiError as e:
            notes["failed"][metric] = str(e)
            if "401" in str(e):
                raise
            continue
        for series in values:
            seg = "|".join(b.get("displayValue") or b.get("value") for b in series.get("breakdowns", [])) or None
            for pt in series.get("dataPoints", []):
                day = pt["time"][:10]
                row = table.setdefault((day, seg), {"date": day, **({"segment": seg} if seg else {})})
                st = pt.get("status")
                if st and st != "Valid":
                    notes["status_flags"].setdefault(st, []).append(f"{metric} {day}")
                row[column] = None if st == "NotStatisticallySignificant" else pt.get("value")
    return [table[k] for k in sorted(table, key=lambda k: (k[0], k[1] or ""))], notes


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--universe-id", required=True)
    ap.add_argument("--start", required=True, help="YYYY-MM-DD inclusive (UTC)")
    ap.add_argument("--end", required=True, help="YYYY-MM-DD exclusive (UTC)")
    ap.add_argument("--metric", action="append", help="API metric name; repeatable. Default: a standard daily KPI set")
    ap.add_argument("--breakdown", action="append", help="dimension name, e.g. Platform, Country, IsNewUser")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    key = os.environ.get("ROBLOX_ANALYTICS_API_KEY")
    if not key:
        print("ERROR: environment variable ROBLOX_ANALYTICS_API_KEY is not set. Ask the experience owner for an Open Cloud key with "
              "universe.analytics:read, or export CSVs from the Creator Dashboard and use import_analytics.py.", file=sys.stderr)
        return 1
    metrics = {m: DEFAULT_METRICS.get(m, m) for m in a.metric} if a.metric else DEFAULT_METRICS
    try:
        rows, notes = fetch_daily(a.universe_id, key, a.start, a.end, metrics, a.breakdown)
    except ApiError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1
    write_csv(a.out, rows)
    notes.update({"universe_id": a.universe_id, "start": a.start, "end_exclusive": a.end, "rows": len(rows), "time_zone": "UTC",
                  "source": "Roblox Open Cloud Analytics Query API (official, beta)",
                  "revenue_note": "DailyRevenue is Robux earned by the creator (after platform fees): use revenue_basis 'earned'"})
    write_json(Path(a.out).with_suffix(".fetch.json"), notes)
    print(f"Wrote {len(rows)} rows to {a.out}")
    for m, err in notes["failed"].items():
        print(f"  WARNING {m} not fetched: {err}")
    for st, items in notes["status_flags"].items():
        print(f"  NOTE {len(items)} data point(s) flagged {st} (latest dates are often still Projected)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
