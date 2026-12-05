#!/usr/bin/env python3
"""Normalize and validate an analytics export into the skill's canonical tables.

Reads CSV / TSV / JSON / JSONL / XLSX (Creator Dashboard chart exports, Ads Manager reports,
your own event backend, hand-typed numbers), maps columns to canonical names, converts
timestamps to UTC, and reports data-quality problems before any analysis is run.

Examples:
  python import_analytics.py --table daily  --in dau.csv revenue.csv --out data/daily.csv
  python import_analytics.py --table events --in raw_events.jsonl --tz -08:00 --hash-ids SALT --out data/events.csv
  python import_analytics.py --table ads    --in ads_report.xlsx --map my_columns.json --out data/ads.csv

Read-only with respect to sources: inputs are never modified.
"""
from __future__ import annotations

import argparse
import hashlib
import re
import sys
from collections import Counter, defaultdict
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ralib import stats  # noqa: E402
from ralib.io import (DataError, emit, is_blank, md_table, parse_timestamp, read_table,  # noqa: E402
                      resolve_tz, to_number, to_rate, write_csv, load_json)

# canonical column -> aliases (compared after lowercasing and stripping non-alphanumerics)
ALIASES: dict[str, dict[str, list[str]]] = {
    "daily": {
        "date": ["date", "day", "time", "timestamp", "datetime", "period"],
        "dau": ["dau", "dailyactiveusers", "activeusers", "uniqueusers", "users"],
        "new_users": ["newusers", "newplayers", "firsttimeusers"],
        "returning_users": ["returningusers", "returningplayers"],
        "sessions": ["sessions", "visits", "plays"],
        "avg_session_seconds": ["avgsessionseconds", "averagesessiontimeseconds", "sessionseconds"],
        "avg_session_minutes": ["avgsessiontime", "averagesessiontime", "averagesessiontimeminutes",
                                "avgsessionminutes", "sessiontime", "averageplaytime"],
        "peak_ccu": ["peakccu", "maxccu", "peakconcurrentusers", "peakconcurrents"],
        "avg_ccu": ["avgccu", "averageccu", "ccu", "concurrentusers", "playing"],
        "impressions": ["impressions", "uniqueuserswithimpressions"],
        "clicks": ["clicks"],
        "qptr": ["qptr", "qualifiedplaythroughrate", "qualifiedendtoendcvr"],
        "ptr": ["ptr", "playthroughrate", "endtoendcvr"],
        "d1_retention": ["d1", "d1retention", "day1retention", "forwardd1retention"],
        "d7_retention": ["d7", "d7retention", "day7retention", "forwardd7retention"],
        "d30_retention": ["d30", "d30retention", "day30retention", "forwardd30retention"],
        "paying_users": ["payingusers", "payers", "uniquepayers"],
        "payer_conversion": ["payerconversion", "payerconversionrate", "payingusercvr", "payinguserscvr", "conversionrate"],
        "revenue_robux": ["revenue", "revenuerobux", "robux", "dailyrevenue", "earnedrobux", "robuxearned"],
        "gross_robux": ["grossrobux", "grosssales", "grossrevenue"],
        "purchases": ["purchases", "sales", "transactions", "salescount"],
        "arppu": ["arppu", "averagerevenueperpayinguser"],
        "arpdau": ["arpdau", "averagerevenueperuser", "averagerevenueperdailyactiveuser"],
        "ad_spend": ["adspend", "spend", "spent", "adcost"],
        "errors": ["errors", "errorcount"],
    },
    "events": {
        "timestamp": ["timestamp", "time", "ts", "datetime", "eventtime", "createdat"],
        "player_id": ["playerid", "userid", "user", "player", "uid"],
        "session_id": ["sessionid", "session"],
        "event_id": ["eventid", "id", "uuid"],
        "event": ["event", "eventname", "name", "type", "eventtype"],
        "funnel": ["funnel", "funnelname"],
        "step": ["step", "stepnumber", "funnelstep"],
        "step_name": ["stepname"],
        "value": ["value", "eventvalue", "duration"],
        "device": ["device", "platform", "devicetype", "os"],
        "source": ["source", "acquisitionsource", "trafficsource", "joinsource"],
        "campaign": ["campaign", "campaignname", "campaignid"],
        "creative": ["creative", "thumbnail", "adname", "creativeid"],
        "version": ["version", "gameversion", "placeversion", "build"],
        "region": ["region", "country", "countrycode"],
        "mode": ["mode", "gamemode"],
        "variant": ["variant", "experimentgroup", "group"],
        "product_id": ["productid", "sku", "itemsku", "product"],
        "product_type": ["producttype", "itemtype"],
        "robux": ["robux", "price", "robuxspent", "pricerobux"],
        "currency": ["currency", "currencytype", "resource"],
        "flow": ["flow", "flowtype"],
        "amount": ["amount"],
        "balance": ["balance", "endingbalance"],
        "transaction_type": ["transactiontype"],
    },
    "ads": {
        "date": ["date", "day"],
        "campaign": ["campaign", "campaignname"],
        "ad_set": ["adset", "adsetname"],
        "creative": ["creative", "ad", "adname", "thumbnail", "creativename"],
        "audience": ["audience", "targeting"],
        "device": ["device", "platform"],
        "objective": ["objective"],
        "game_version": ["gameversion", "version"],
        "impressions": ["impressions"],
        "clicks": ["clicks"],
        "plays": ["plays", "joins", "visits"],
        "spend": ["spend", "spent", "cost", "amountspent"],
        "spend_currency": ["spendcurrency", "currency", "paymentmethod"],
        "new_users": ["newusers", "acquiredusers", "newplayers"],
        "d1_retained": ["d1retained", "d1users"],
        "d7_retained": ["d7retained", "d7users"],
        "playtime_7d_hours": ["7dplaytime", "playtime7d", "7dplaytimeestimated", "playtime7dhours"],
        "attributed_robux": ["attributedrobux", "30drobuxearnings", "robuxearnings30d", "30drobuxearningsestimated",
                             "attributedrevenue", "robux30d"],
        "attribution_method": ["attributionmethod", "attribution"],
    },
    "cohorts": {
        "cohort_date": ["cohortdate", "cohort", "firstplaydate", "date", "installdate"],
        "segment": ["segment", "breakdown"],
        "cohort_size": ["cohortsize", "newusers", "users", "size"],
        "day": ["day", "dayn", "dayssincefirstplay"],
        "retained": ["retained", "retainedusers", "returningusers"],
        "retention": ["retention", "retentionrate", "rate"],
    },
    "products": {
        "date": ["date", "day"],
        "product_id": ["productid", "id", "sku", "assetid"],
        "product_name": ["productname", "name", "item"],
        "product_type": ["producttype", "type"],
        "price_robux": ["price", "pricerobux"],
        "sales": ["sales", "salescount", "purchases", "quantity"],
        "revenue_robux": ["revenue", "revenuerobux", "robux", "netrevenue"],
        "impressions": ["impressions", "views", "shopviews", "promptsshown"],
    },
}
REQUIRED = {
    "daily": ["date"], "events": ["timestamp", "player_id", "event"],
    "ads": ["impressions", "spend"], "cohorts": ["cohort_date", "cohort_size"], "products": ["product_id"],
}
KEY = {"daily": ["date"], "ads": ["date", "campaign", "ad_set", "creative", "audience", "device"],
       "cohorts": ["cohort_date", "segment", "day"], "products": ["date", "product_id"]}
RATES = {"qptr", "ptr", "d1_retention", "d7_retention", "d30_retention", "payer_conversion", "retention"}
TEXT = {"date", "timestamp", "cohort_date", "player_id", "session_id", "event_id", "event", "funnel", "step_name",
        "device", "source", "campaign", "creative", "version", "region", "mode", "variant", "product_id",
        "product_type", "product_name", "currency", "flow", "transaction_type", "ad_set", "audience", "objective",
        "game_version", "spend_currency", "attribution_method", "segment"}
PII_PATTERN = re.compile(r"username|displayname|email|e-mail|ipaddress|^ip$|chat|message|phone|birth|realname|address", re.I)


def norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", str(s).lower())


def build_mapping(columns: list[str], table: str, user_map: dict | None) -> tuple[dict, list[str]]:
    """Return ({source_col: canonical}, [unmapped source columns])."""
    lookup = {}
    for canon, aliases in ALIASES[table].items():
        lookup[norm(canon)] = canon
        for a in aliases:
            lookup.setdefault(a, canon)
    mapping, unmapped, used = {}, [], set()
    for col in columns:
        target = (user_map or {}).get(col)
        if target is None:
            n = norm(col)
            target = lookup.get(n) or lookup.get(re.sub(r"(robux|usd|percent|pct|rate)$", "", n))
        if target == "-":
            continue
        if target and target not in used:
            mapping[col] = target
            used.add(target)
        else:
            unmapped.append(col)
    return mapping, unmapped


def issue(issues, severity, code, message, count=None):
    issues.append({"severity": severity, "code": code, "message": message, "count": count})


def normalize(rows: list[dict], table: str, *, user_map=None, tz="UTC", dayfirst=None, hash_salt=None,
              keep_duplicates=False, as_of: date | None = None, source_name="input") -> tuple[list[dict], dict]:
    issues: list[dict] = []
    if not rows:
        raise DataError(f"{source_name}: no data rows")
    columns = list(rows[0].keys())
    mapping, unmapped = build_mapping(columns, table, user_map)
    pii = [c for c in columns if PII_PATTERN.search(str(c))]
    if pii:
        issue(issues, "warn", "pii_dropped", f"Columns that look like personal data were dropped and not written: {pii}")
        mapping = {k: v for k, v in mapping.items() if k not in pii}
        unmapped = [c for c in unmapped if c not in pii]
    if unmapped:
        issue(issues, "info", "unmapped_columns",
              f"Columns not recognised and ignored (schema change? supply --map to use them): {unmapped}", len(unmapped))
    have = set(mapping.values())
    missing = [c for c in REQUIRED[table] if c not in have]
    if missing:
        raise DataError(f"{source_name}: required column(s) {missing} for table '{table}' not found. "
                        f"Columns present: {columns}. Supply --map file.json with {{\"Source Column\": \"canonical\"}}; "
                        f"canonical names: {sorted(ALIASES[table])}")
    zone = resolve_tz(tz)
    time_col = "timestamp" if table == "events" else ("cohort_date" if table == "cohorts" else "date")
    out, blanks, bad, ambiguous_pct, tz_explicit, tz_naive, negative = [], Counter(), Counter(), Counter(), 0, 0, Counter()
    for i, r in enumerate(rows):
        row = {}
        for src, canon in mapping.items():
            v = r.get(src)
            if is_blank(v):
                blanks[canon] += 1
                row[canon] = None
                continue
            try:
                if canon == time_col:
                    ts, explicit = parse_timestamp(v, zone, dayfirst)
                    tz_explicit += explicit
                    tz_naive += (not explicit)
                    row[canon] = ts.isoformat().replace("+00:00", "Z") if table == "events" else ts.date().isoformat()
                elif canon in RATES:
                    val, amb = to_rate(v)
                    ambiguous_pct[canon] += amb
                    row[canon] = val
                elif canon in TEXT:
                    row[canon] = str(v).strip()
                else:
                    val = to_number(v)
                    if val is not None and val < 0:
                        negative[canon] += 1
                    row[canon] = val
            except ValueError as e:
                bad[canon] += 1
                row[canon] = None
                if bad[canon] == 1:
                    issue(issues, "warn", "unparseable_value", f"{canon}: {e} (row {i + 2}); further cases counted only")
        if table == "daily" and row.get("avg_session_minutes") is not None and row.get("avg_session_seconds") is None:
            row["avg_session_seconds"] = row["avg_session_minutes"] * 60
        row.pop("avg_session_minutes", None)
        if table == "events" and hash_salt and row.get("player_id"):
            row["player_id"] = hashlib.sha256((hash_salt + row["player_id"]).encode()).hexdigest()[:16]
        out.append(row)

    n_in = len(out)
    out = [r for r in out if r.get(time_col) or table in ("ads", "products")]
    if len(out) < n_in:
        issue(issues, "error" if (n_in - len(out)) / n_in > 0.02 else "warn", "missing_time",
              f"{n_in - len(out)} row(s) had no usable {time_col} and were dropped", n_in - len(out))
    if table == "events":
        # Event columns are sparse by design (a session row has no robux). Only blanks that break an
        # event's own meaning are problems.
        needs = {"purchase": "robux", "economy": "amount", "funnel_step": "step", "session_end": "value"}
        broken = Counter()
        for r in out:
            col = needs.get(r.get("event"))
            if col and col in have and r.get(col) is None:
                broken[(r["event"], col)] += 1
        for (ev, col), c in broken.items():
            issue(issues, "warn", "missing_values", f"{c} '{ev}' event(s) have no {col}; they are kept but cannot be counted in {col}-based metrics", c)
        for col in ("player_id", "event"):
            if blanks.get(col):
                issue(issues, "error", "missing_values", f"{col}: {blanks[col]} blank value(s); those rows cannot be used", blanks[col])
        blanks = Counter()
    for col, c in blanks.items():
        if c and col != time_col:
            share = c / n_in
            sev = "error" if col in REQUIRED[table] else ("warn" if share >= 0.01 else "info")
            issue(issues, sev, "missing_values", f"{col}: {c} blank value(s) ({share:.1%} of rows); kept as missing, not zero", c)
    for col, c in bad.items():
        issue(issues, "warn", "unparseable_count", f"{col}: {c} value(s) could not be parsed and were set to missing", c)
    for col, c in ambiguous_pct.items():
        if c:
            issue(issues, "warn", "ambiguous_percentage", f"{col}: {c} value(s) > 1 without a % sign were read as percentages", c)
    for col, c in negative.items():
        issue(issues, "warn", "negative_values", f"{col}: {c} negative value(s); check refunds/sign conventions", c)
    if tz_explicit and tz_naive:
        issue(issues, "warn", "mixed_time_zones",
              f"{tz_naive} timestamp(s) had no zone (read as {tz}) while {tz_explicit} carried an explicit zone", tz_naive)
    elif tz_naive and table == "events":
        issue(issues, "info", "assumed_time_zone", f"Timestamps carry no zone; interpreted as {tz}. Roblox analytics buckets in UTC.")

    # duplicates
    if table == "events":
        def sig(r):
            if r.get("event_id"):
                return ("id", r["event_id"])
            return tuple(r.get(k) for k in ("timestamp", "player_id", "session_id", "event", "funnel", "step",
                                            "product_id", "robux", "currency", "flow", "amount", "value"))
    else:
        keys = [k for k in KEY[table] if k in have]

        def sig(r):
            return tuple(r.get(k) for k in keys)
    seen, deduped, dup, conflicting = {}, [], 0, 0
    for r in out:
        s = sig(r)
        if s in seen:
            dup += 1
            if seen[s] != r:
                conflicting += 1
            if keep_duplicates:
                deduped.append(r)
            continue
        seen[s] = r
        deduped.append(r)
    if dup:
        action = "kept (--keep-duplicates)" if keep_duplicates else "removed, first occurrence kept"
        issue(issues, "warn", "duplicate_records", f"{dup} duplicate record(s) {action}"
              + (f"; {conflicting} had the same key but different values: reconcile the sources" if conflicting else ""), dup)
    out = deduped

    # coverage
    dates = sorted({str(r[time_col])[:10] for r in out if r.get(time_col)})
    coverage = {}
    if dates:
        d0, d1 = date.fromisoformat(dates[0]), date.fromisoformat(dates[-1])
        gaps = [(d0 + timedelta(days=i)).isoformat() for i in range((d1 - d0).days + 1)
                if (d0 + timedelta(days=i)).isoformat() not in set(dates)]
        coverage = {"first_date": dates[0], "last_date": dates[-1], "days_present": len(dates), "missing_dates": gaps}
        if gaps:
            issue(issues, "warn", "date_gaps", f"{len(gaps)} date(s) missing inside the range: {gaps[:10]}{'…' if len(gaps) > 10 else ''}", len(gaps))
        if as_of and (as_of - d1).days <= 0:
            issue(issues, "warn", "incomplete_window", f"Last date {d1} is the export day ({as_of}): that day is partial. Exclude it.")
        # volume heuristic for a partial final day
        per_day = Counter(str(r[time_col])[:10] for r in out) if table == "events" else None
        vol = ([per_day[d] for d in dates] if per_day else
               [next((r.get("dau") for r in out if r.get("date") == d), None) for d in dates] if table == "daily" else [])
        vol = [v for v in vol if v is not None]
        if len(vol) >= 8:
            med = stats.median(vol[-8:-1])
            if med and vol[-1] < 0.6 * med:
                issue(issues, "warn", "probable_partial_last_day",
                      f"Final date {dates[-1]} has {vol[-1]:,.0f} vs trailing median {med:,.0f}: likely a partial day or reporting delay")
                coverage["probable_partial_last_day"] = True

    order = [c for c in ALIASES[table] if any(c in r for r in out[:50])]
    order = [c for c in order if c != "avg_session_minutes"]
    if table == "daily" and "avg_session_seconds" not in order and any("avg_session_seconds" in r for r in out[:50]):
        order.append("avg_session_seconds")
    severities = Counter(i["severity"] for i in issues)
    quality = {
        "table": table, "source": source_name, "rows_in": n_in, "rows_out": len(out), "columns": order,
        "column_mapping": mapping, "coverage": coverage, "issues": issues,
        "status": "fail" if severities["error"] else ("warn" if severities["warn"] else "ok"),
    }
    return out, quality


def merge_daily(tables: list[list[dict]]) -> list[dict]:
    """Outer-join several single-metric daily exports on date (later files fill, never overwrite)."""
    merged: dict[str, dict] = defaultdict(dict)
    for t in tables:
        for r in t:
            for k, v in r.items():
                if merged[r["date"]].get(k) is None:
                    merged[r["date"]][k] = v
    return [merged[d] for d in sorted(merged)]


def quality_markdown(q: dict) -> str:
    cov = q.get("coverage", {})
    lines = [f"# Data quality: `{q['table']}` ({q['status'].upper()})", "",
             f"- Source: {q['source']}", f"- Rows in / out: {q['rows_in']:,} / {q['rows_out']:,}",
             f"- Coverage: {cov.get('first_date', 'n/a')} → {cov.get('last_date', 'n/a')} ({cov.get('days_present', 0)} days present)",
             f"- Canonical columns: {', '.join(q['columns'])}", ""]
    if q["issues"]:
        lines.append(md_table(["Severity", "Check", "Detail"], [[i["severity"], i["code"], i["message"]] for i in q["issues"]]))
    else:
        lines.append("No issues detected by the automated checks.")
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--table", required=True, choices=sorted(ALIASES))
    ap.add_argument("--in", dest="inputs", nargs="+", required=True, help="one or more source files")
    ap.add_argument("--out", required=True, help="normalized CSV to write")
    ap.add_argument("--map", help="JSON {source column: canonical name or '-' to ignore}")
    ap.add_argument("--sheet", help="worksheet name for .xlsx")
    ap.add_argument("--tz", default="UTC", help="zone of timestamps that carry none (default UTC)")
    ap.add_argument("--dayfirst", action="store_true", help="read 03/04/2026 as 3 April")
    ap.add_argument("--monthfirst", action="store_true", help="read 03/04/2026 as March 4")
    ap.add_argument("--hash-ids", metavar="SALT", help="replace player_id with a salted hash (events table)")
    ap.add_argument("--keep-duplicates", action="store_true")
    ap.add_argument("--as-of", help="date the export was taken (YYYY-MM-DD), to flag a partial final day")
    ap.add_argument("--report-dir", help="where to write import_quality.json/.md (default: next to --out)")
    ap.add_argument("--strict", action="store_true", help="exit 2 when quality status is 'fail'")
    a = ap.parse_args(argv)
    try:
        user_map = load_json(a.map) if a.map else None
        dayfirst = True if a.dayfirst else (False if a.monthfirst else None)
        tables, qualities = [], []
        for path in a.inputs:
            rows = read_table(path, a.sheet)
            norm_rows, q = normalize(rows, a.table, user_map=user_map, tz=a.tz, dayfirst=dayfirst, hash_salt=a.hash_ids,
                                     keep_duplicates=a.keep_duplicates,
                                     as_of=date.fromisoformat(a.as_of) if a.as_of else None, source_name=str(path))
            tables.append(norm_rows)
            qualities.append(q)
        if a.table == "daily" and len(tables) > 1:
            rows = merge_daily(tables)
        else:
            rows = [r for t in tables for r in t]
        cols = []
        for q in qualities:
            cols += [c for c in q["columns"] if c not in cols]
        write_csv(a.out, rows, cols)
        result = {"output": a.out, "rows_written": len(rows), "files": qualities,
                  "status": "fail" if any(q["status"] == "fail" for q in qualities) else
                  ("warn" if any(q["status"] == "warn" for q in qualities) else "ok")}
        md = "\n".join(quality_markdown(q) for q in qualities) + f"\nWrote {len(rows):,} rows to `{a.out}`.\n"
        emit("import_quality", result, md, a.report_dir or str(Path(a.out).parent))
        return 2 if (a.strict and result["status"] == "fail") else 0
    except DataError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
