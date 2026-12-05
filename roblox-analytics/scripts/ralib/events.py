"""Player-level event log model. See schemas/analytics_dataset.json (table `events`).

An event log is only available from your own instrumentation backend or a raw-event export; the
Roblox Creator Dashboard itself provides aggregates. Scripts accept either where possible.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from .io import DataError, parse_timestamp, read_table, to_number, is_blank, parse_date

NUMERIC = ("value", "robux", "amount", "balance", "step")
ATTRS = ("device", "source", "campaign", "creative", "version", "region", "mode", "variant")


@dataclass
class Player:
    id: str
    first_ts: datetime
    first_date: date
    attrs: dict = field(default_factory=dict)
    active_dates: set = field(default_factory=set)
    session_seconds: list = field(default_factory=list)
    sessions: int = 0
    purchases: list = field(default_factory=list)  # (ts, product_id, robux)

    @property
    def is_payer(self) -> bool:
        return bool(self.purchases)

    @property
    def revenue(self) -> float:
        return sum(p[2] for p in self.purchases)


class EventSet:
    def __init__(self, rows: list[dict], last_complete_date: date | None = None, reporting_lag_days: int = 0):
        if not rows:
            raise DataError("The event table is empty.")
        self.rows = rows
        self.players: dict[str, Player] = {}
        rows.sort(key=lambda r: r["ts"])
        for r in rows:
            pid = r["player_id"]
            p = self.players.get(pid)
            if p is None:
                p = self.players[pid] = Player(pid, r["ts"], r["date"])
            p.active_dates.add(r["date"])
            for a in ATTRS:
                if a not in p.attrs and not is_blank(r.get(a)):
                    p.attrs[a] = str(r[a])
            ev = r["event"]
            if ev == "session_start":
                p.sessions += 1
            elif ev == "session_end" and r.get("value") is not None:
                p.session_seconds.append(r["value"])
            elif ev == "purchase" and r.get("robux"):
                p.purchases.append((r["ts"], str(r.get("product_id") or "unknown"), r["robux"]))
        self.min_date = rows[0]["date"]
        self.max_date = rows[-1]["date"]
        if last_complete_date is None:
            # The final calendar day is treated as partial unless events run past 23:00 UTC.
            last_ts = rows[-1]["ts"]
            last_complete_date = self.max_date if last_ts.hour >= 23 else self.max_date - timedelta(days=1)
            last_complete_date -= timedelta(days=reporting_lag_days)
        self.last_complete_date = last_complete_date

    # ----- helpers -----
    def segment_of(self, player: Player, segment: str | None) -> str:
        if not segment:
            return "all"
        if segment == "payer_status":
            return "payer" if player.is_payer else "non_payer"
        if segment == "acquisition_type":
            src = (player.attrs.get("source") or "").lower()
            paid = src in ("ad", "ads") or any(k in src for k in ("sponsor", "paid", "search_ad", "portal_ad"))
            return "paid" if paid else "organic"
        if segment == "first_week":
            monday = player.first_date - timedelta(days=player.first_date.weekday())
            return monday.isoformat()
        return player.attrs.get(segment, "unknown")

    def rows_of(self, event: str):
        return (r for r in self.rows if r["event"] == event)

    def dau(self) -> dict[date, int]:
        counts: dict[date, set] = defaultdict(set)
        for r in self.rows:
            counts[r["date"]].add(r["player_id"])
        return {d: len(s) for d, s in sorted(counts.items())}

    def complete_dates(self) -> list[date]:
        d, out = self.min_date, []
        while d <= self.last_complete_date:
            out.append(d)
            d += timedelta(days=1)
        return out


def load_events(path: str, tz: str | None = None, last_complete_date: str | None = None,
                reporting_lag_days: int = 0) -> EventSet:
    """Load a normalized events table (output of import_analytics.py --table events)."""
    from .io import resolve_tz
    raw = read_table(path)
    if not raw:
        raise DataError(f"{path}: no rows")
    missing = [c for c in ("timestamp", "player_id", "event") if c not in raw[0]]
    if missing:
        raise DataError(f"{path}: missing required column(s) {missing}. Run import_analytics.py --table events "
                        f"to normalize the file first (columns found: {list(raw[0])[:12]}).")
    zone = resolve_tz(tz)
    rows = []
    for i, r in enumerate(raw):
        try:
            ts, _ = parse_timestamp(r["timestamp"], zone)
        except ValueError as e:
            raise DataError(f"{path} row {i + 2}: {e}") from e
        if ts is None or is_blank(r.get("player_id")) or is_blank(r.get("event")):
            continue
        row = dict(r)
        row["ts"] = ts
        row["date"] = ts.date()
        row["player_id"] = str(r["player_id"])
        row["event"] = str(r["event"]).strip()
        for c in NUMERIC:
            if c in row:
                try:
                    row[c] = to_number(row[c])
                except ValueError:
                    row[c] = None
        rows.append(row)
    return EventSet(rows, parse_date(last_complete_date), reporting_lag_days)
