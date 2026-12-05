"""File IO, parsing and small formatting helpers (stdlib only; openpyxl optional for .xlsx)."""
from __future__ import annotations

import csv
import json
import re
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

UTC = timezone.utc


class DataError(Exception):
    """Raised for unusable input. The message says what to fix."""


# ---------- reading ----------

def read_table(path: str | Path, sheet: str | None = None) -> list[dict]:
    """Read CSV/TSV/JSON/JSONL/XLSX into a list of dict rows (values kept as read)."""
    p = Path(path)
    if not p.exists():
        raise DataError(f"File not found: {p}")
    ext = p.suffix.lower()
    if ext in (".csv", ".tsv", ".txt"):
        text = p.read_text(encoding="utf-8-sig")
        if not text.strip():
            return []
        first = text.splitlines()[0]
        delim = "\t" if ext == ".tsv" or first.count("\t") > first.count(",") else (
            ";" if first.count(";") > first.count(",") else ",")
        return [dict(r) for r in csv.DictReader(text.splitlines(), delimiter=delim)]
    if ext == ".jsonl":
        return [json.loads(line) for line in p.read_text(encoding="utf-8-sig").splitlines() if line.strip()]
    if ext == ".json":
        data = json.loads(p.read_text(encoding="utf-8-sig"))
        if isinstance(data, list):
            return data
        if isinstance(data, dict):
            for key in ("rows", "data", "records", "values"):
                if isinstance(data.get(key), list):
                    return data[key]
            if data and all(isinstance(v, list) for v in data.values()):
                keys = list(data)
                return [dict(zip(keys, vals)) for vals in zip(*data.values())]
        raise DataError(f"{p}: JSON must be a list of objects, or an object with a 'rows' list")
    if ext in (".xlsx", ".xlsm"):
        try:
            import openpyxl  # type: ignore
        except ImportError as e:
            raise DataError(f"{p}: reading .xlsx needs openpyxl (pip install openpyxl), "
                            "or re-export the sheet as CSV") from e
        wb = openpyxl.load_workbook(p, read_only=True, data_only=True)
        ws = wb[sheet] if sheet else wb.worksheets[0]
        rows = list(ws.iter_rows(values_only=True))
        if not rows:
            return []
        header = [str(h).strip() if h is not None else f"col{i}" for i, h in enumerate(rows[0])]
        return [dict(zip(header, r)) for r in rows[1:] if any(c is not None for c in r)]
    raise DataError(f"{p}: unsupported file type '{ext}'. Use CSV, TSV, JSON, JSONL or XLSX.")


def load_json(path: str | Path) -> dict:
    p = Path(path)
    if not p.exists():
        raise DataError(f"File not found: {p}")
    try:
        return json.loads(p.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as e:
        raise DataError(f"{p}: invalid JSON ({e})") from e


def write_csv(path: str | Path, rows: list[dict], columns: list[str] | None = None) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    if columns is None:
        columns = []
        for r in rows:
            for k in r:
                if k not in columns:
                    columns.append(k)
    with p.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=columns, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({k: ("" if r.get(k) is None else r.get(k)) for k in columns})


def _default(o):
    if isinstance(o, (datetime, date)):
        return o.isoformat()
    if isinstance(o, (set, frozenset)):
        return sorted(o)
    return str(o)


def write_json(path: str | Path, obj) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, indent=2, default=_default), encoding="utf-8")


def emit(name: str, result: dict, markdown: str, out_dir: str | None, quiet: bool = False) -> None:
    """Standard script output: <out>/<name>.json + <out>/<name>.md, markdown echoed to stdout."""
    if out_dir:
        write_json(Path(out_dir) / f"{name}.json", result)
        (Path(out_dir) / f"{name}.md").write_text(markdown, encoding="utf-8")
    if not quiet:
        try:
            sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
        except Exception:
            pass
        print(markdown)


# ---------- parsing ----------

_NUM_JUNK = re.compile(r"[,\s$€£]|R\$|Robux|robux")


def is_blank(v) -> bool:
    return v is None or (isinstance(v, str) and v.strip().lower() in ("", "na", "n/a", "null", "none", "nan", "-", "--"))


def to_number(v):
    """Parse a number; returns None for blanks, raises ValueError for garbage."""
    if is_blank(v):
        return None
    if isinstance(v, bool):
        return float(v)
    if isinstance(v, (int, float)):
        return float(v)
    s = _NUM_JUNK.sub("", str(v))
    pct = s.endswith("%")
    if pct:
        s = s[:-1]
    x = float(s)
    return x / 100 if pct else x


def to_rate(v):
    """Parse a rate into 0..1. Returns (value, was_ambiguous).

    '12%' -> 0.12. A bare number > 1 (e.g. 12.5) is read as a percentage and flagged ambiguous.
    """
    if is_blank(v):
        return (None, False)
    if isinstance(v, str) and v.strip().endswith("%"):
        return (to_number(v), False)
    x = to_number(v)
    if x is not None and x > 1:
        return (x / 100, True)
    return (x, False)


def resolve_tz(name: str | None):
    """'UTC', '+02:00', '-0500', or an IANA name (needs the tzdata package on Windows)."""
    if not name or name.upper() in ("UTC", "Z", "GMT"):
        return UTC
    m = re.fullmatch(r"([+-])(\d{2}):?(\d{2})", name)
    if m:
        sign = 1 if m.group(1) == "+" else -1
        return timezone(sign * timedelta(hours=int(m.group(2)), minutes=int(m.group(3))))
    try:
        from zoneinfo import ZoneInfo
        return ZoneInfo(name)
    except Exception as e:
        raise DataError(f"Unknown time zone '{name}'. Use 'UTC', an offset like '-08:00', or install "
                        "tzdata (pip install tzdata) for IANA names.") from e


_DATE_FORMATS = ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d", "%Y/%m/%d", "%Y%m%d",
                 "%b %d, %Y", "%B %d, %Y", "%d %b %Y", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M:%S.%f")


def parse_timestamp(v, default_tz=UTC, dayfirst: bool | None = None):
    """Parse to an aware UTC datetime. Returns (datetime | None, had_explicit_tz).

    Naive values are interpreted in default_tz. Slash dates like 03/04/2026 are ambiguous:
    pass dayfirst=True/False, otherwise ValueError is raised rather than guessing.
    """
    if is_blank(v):
        return (None, False)
    if isinstance(v, datetime):
        return ((v if v.tzinfo else v.replace(tzinfo=default_tz)).astimezone(UTC), v.tzinfo is not None)
    if isinstance(v, date):
        return (datetime(v.year, v.month, v.day, tzinfo=default_tz).astimezone(UTC), False)
    if isinstance(v, (int, float)) or re.fullmatch(r"\d{10}(\.\d+)?|\d{13}", str(v).strip()):
        x = float(v)
        if x > 1e11:
            x /= 1000
        return (datetime.fromtimestamp(x, UTC), True)
    s = str(v).strip()
    try:
        d = datetime.fromisoformat(s.replace("Z", "+00:00"))
        return ((d if d.tzinfo else d.replace(tzinfo=default_tz)).astimezone(UTC), d.tzinfo is not None)
    except ValueError:
        pass
    m = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})(.*)", s)
    if m:
        a, b, y, rest = int(m.group(1)), int(m.group(2)), int(m.group(3)), m.group(4).strip()
        if dayfirst is None:
            if a > 12 and b <= 12:
                dayfirst = True
            elif b > 12 and a <= 12:
                dayfirst = False
            else:
                raise ValueError(f"ambiguous date '{s}': pass --dayfirst or --monthfirst")
        day, month = (a, b) if dayfirst else (b, a)
        hh = mm = ss = 0
        if rest:
            t = datetime.strptime(rest, "%H:%M:%S" if rest.count(":") == 2 else "%H:%M")
            hh, mm, ss = t.hour, t.minute, t.second
        return (datetime(y, month, day, hh, mm, ss, tzinfo=default_tz).astimezone(UTC), False)
    for fmt in _DATE_FORMATS:
        try:
            return (datetime.strptime(s, fmt).replace(tzinfo=default_tz).astimezone(UTC), False)
        except ValueError:
            continue
    raise ValueError(f"unrecognised date/time '{s}'")


def parse_date(v) -> date | None:
    if is_blank(v):
        return None
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    return date.fromisoformat(str(v).strip()[:10])


def daterange(start: date, end: date):
    d = start
    while d <= end:
        yield d
        d += timedelta(days=1)


# ---------- formatting ----------

def pct(x, digits: int = 1) -> str:
    return "n/a" if x is None else f"{x * 100:.{digits}f}%"


def num(x, digits: int = 0) -> str:
    if x is None:
        return "n/a"
    return f"{x:,.{digits}f}"


def ci_str(ci, digits: int = 1) -> str:
    if not ci or ci[0] is None:
        return "n/a"
    return f"{ci[0] * 100:.{digits}f}–{ci[1] * 100:.{digits}f}%"


def md_table(headers: list[str], rows: list[list]) -> str:
    out = ["| " + " | ".join(headers) + " |", "|" + "|".join(" --- " for _ in headers) + "|"]
    for r in rows:
        out.append("| " + " | ".join("" if c is None else str(c) for c in r) + " |")
    return "\n".join(out)
