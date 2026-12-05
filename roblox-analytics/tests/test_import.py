"""Ingestion tests: missing data, duplicates, time zones, reporting windows, schema drift, privacy."""
import sys
import tempfile
import unittest
from datetime import date, datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

import import_analytics  # noqa: E402
from ralib.io import DataError, parse_timestamp, read_table, resolve_tz, to_number, to_rate, write_csv  # noqa: E402


def codes(q):
    return {i["code"] for i in q["issues"]}


class ParsingTests(unittest.TestCase):
    def test_numbers_and_rates(self):
        self.assertEqual(to_number("1,234.5"), 1234.5)
        self.assertEqual(to_number("R$ 400"), 400)
        self.assertIsNone(to_number("n/a"))
        self.assertAlmostEqual(to_number("12%"), 0.12)
        self.assertEqual(to_rate("12.5%"), (0.125, False))
        self.assertEqual(to_rate(0.125), (0.125, False))
        self.assertEqual(to_rate("12.5"), (0.125, True))  # ambiguous: flagged
        with self.assertRaises(ValueError):
            to_number("abc")

    def test_time_zone_conversion(self):
        ts, explicit = parse_timestamp("2026-09-01 20:30:00", resolve_tz("-08:00"))
        self.assertEqual(ts, datetime(2026, 9, 2, 4, 30, tzinfo=timezone.utc))  # evening Pacific = next UTC day
        self.assertFalse(explicit)
        ts, explicit = parse_timestamp("2026-09-01T20:30:00+02:00")
        self.assertEqual(ts.hour, 18)
        self.assertTrue(explicit)
        self.assertEqual(parse_timestamp("2026-09-01T00:00:00Z")[0].date(), date(2026, 9, 1))
        self.assertEqual(parse_timestamp(1788220800)[0].year, 2026)
        self.assertEqual(parse_timestamp("1788220800000")[0].year, 2026)

    def test_ambiguous_slash_dates_are_not_guessed(self):
        with self.assertRaises(ValueError):
            parse_timestamp("03/04/2026")
        self.assertEqual(parse_timestamp("03/04/2026", dayfirst=True)[0].month, 4)
        self.assertEqual(parse_timestamp("03/04/2026", dayfirst=False)[0].month, 3)
        self.assertEqual(parse_timestamp("25/04/2026")[0].day, 25)  # unambiguous

    def test_unknown_zone_is_a_clear_error(self):
        with self.assertRaises(DataError):
            resolve_tz("Mars/Olympus")


class ImportTests(unittest.TestCase):
    def daily(self, n=20, start=1):
        return [{"Date": f"2026-09-{d:02d}", "Daily Active Users": str(1000 + d), "D1 Retention": "25%", "Revenue (Robux)": "5,000"}
                for d in range(start, start + n)]

    def test_dashboard_style_headers_are_mapped(self):
        rows, q = import_analytics.normalize(self.daily(), "daily")
        self.assertEqual(q["status"], "ok")
        self.assertEqual(rows[0]["dau"], 1001)
        self.assertAlmostEqual(rows[0]["d1_retention"], 0.25)
        self.assertEqual(rows[0]["revenue_robux"], 5000)
        self.assertEqual(q["coverage"]["days_present"], 20)

    def test_missing_values_stay_missing_and_are_reported(self):
        data = self.daily()
        data[3]["Daily Active Users"] = ""
        data[4]["Daily Active Users"] = "N/A"
        rows, q = import_analytics.normalize(data, "daily")
        self.assertIsNone(rows[3]["dau"])  # not zero
        self.assertIn("missing_values", codes(q))
        self.assertEqual(q["status"], "warn")

    def test_date_gap_detected(self):
        data = [r for r in self.daily() if r["Date"] not in ("2026-09-07", "2026-09-08")]
        _, q = import_analytics.normalize(data, "daily")
        self.assertIn("date_gaps", codes(q))
        self.assertEqual(q["coverage"]["missing_dates"], ["2026-09-07", "2026-09-08"])

    def test_duplicates_removed_and_conflicts_flagged(self):
        data = self.daily()
        data.append(dict(data[5]))
        conflict = dict(data[6])
        conflict["Daily Active Users"] = "9999"
        data.append(conflict)
        rows, q = import_analytics.normalize(data, "daily")
        self.assertEqual(len(rows), 20)
        issue = next(i for i in q["issues"] if i["code"] == "duplicate_records")
        self.assertEqual(issue["count"], 2)
        self.assertIn("different values", issue["message"])

    def test_duplicate_events_removed(self):
        ev = [{"timestamp": f"2026-09-01T10:00:{s:02d}Z", "player_id": "p1", "event": "purchase", "robux": "49", "product_id": "x"} for s in range(30)]
        ev += ev[:6]
        rows, q = import_analytics.normalize(ev, "events")
        self.assertEqual(len(rows), 30)
        self.assertIn("duplicate_records", codes(q))
        kept, _ = import_analytics.normalize(ev, "events", keep_duplicates=True)
        self.assertEqual(len(kept), 36)

    def test_event_id_takes_priority_for_dedup(self):
        ev = [{"timestamp": "2026-09-01T10:00:00Z", "player_id": "p1", "event": "purchase", "event_id": "a"},
              {"timestamp": "2026-09-01T10:00:00Z", "player_id": "p1", "event": "purchase", "event_id": "b"}]
        rows, _ = import_analytics.normalize(ev, "events")
        self.assertEqual(len(rows), 2)  # same second, different ids: two real purchases

    def test_partial_last_day_flagged(self):
        data = self.daily()
        data[-1]["Daily Active Users"] = "310"
        _, q = import_analytics.normalize(data, "daily", as_of=date(2026, 9, 20))
        self.assertIn("probable_partial_last_day", codes(q))
        self.assertIn("incomplete_window", codes(q))

    def test_time_zone_shift_and_mixed_zones(self):
        ev = [{"timestamp": "2026-09-01 20:30:00", "player_id": "p1", "event": "session_start"},
              {"timestamp": "2026-09-01T21:00:00Z", "player_id": "p2", "event": "session_start"}]
        rows, q = import_analytics.normalize(ev, "events", tz="-08:00")
        self.assertEqual(rows[0]["timestamp"], "2026-09-02T04:30:00Z")
        self.assertIn("mixed_time_zones", codes(q))

    def test_schema_change_reported_and_required_column_enforced(self):
        data = self.daily()
        for r in data:
            r["Brand New Metric"] = "1"
        _, q = import_analytics.normalize(data, "daily")
        self.assertIn("unmapped_columns", codes(q))
        with self.assertRaises(DataError) as cm:
            import_analytics.normalize([{"Users": "5"}], "daily")
        self.assertIn("--map", str(cm.exception))

    def test_user_mapping_overrides(self):
        rows, _ = import_analytics.normalize([{"When": "2026-09-01", "Peeps": "10"}], "daily", user_map={"When": "date", "Peeps": "dau"})
        self.assertEqual(rows[0]["dau"], 10)

    def test_personal_data_columns_are_dropped(self):
        ev = [{"timestamp": "2026-09-01T10:00:00Z", "player_id": "123", "event": "x", "Username": "bob", "chat_message": "hi"}]
        rows, q = import_analytics.normalize(ev, "events", hash_salt="s")
        self.assertIn("pii_dropped", codes(q))
        self.assertNotIn("bob", str(rows))
        self.assertNotEqual(rows[0]["player_id"], "123")  # pseudonymised
        self.assertEqual(len(rows[0]["player_id"]), 16)

    def test_ambiguous_percentages_and_negatives_flagged(self):
        data = self.daily()
        data[0]["D1 Retention"] = "25"
        data[1]["Revenue (Robux)"] = "-40"
        rows, q = import_analytics.normalize(data, "daily")
        self.assertAlmostEqual(rows[0]["d1_retention"], 0.25)
        self.assertTrue({"ambiguous_percentage", "negative_values"} <= codes(q))

    def test_session_minutes_converted_to_seconds(self):
        rows, _ = import_analytics.normalize([{"Date": "2026-09-01", "Average Session Time": "12.5"}], "daily")
        self.assertEqual(rows[0]["avg_session_seconds"], 750)

    def test_cli_merges_single_metric_exports(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            write_csv(t / "dau.csv", [{"Date": f"2026-09-{d:02d}", "DAU": 100 + d} for d in range(1, 11)])
            write_csv(t / "rev.csv", [{"Date": f"2026-09-{d:02d}", "Revenue": 500} for d in range(1, 11)])
            rc = import_analytics.main(["--table", "daily", "--in", str(t / "dau.csv"), str(t / "rev.csv"), "--out", str(t / "daily.csv")])
            self.assertEqual(rc, 0)
            merged = read_table(t / "daily.csv")
            self.assertEqual(len(merged), 10)
            self.assertEqual(merged[0]["dau"], "101.0")
            self.assertEqual(merged[0]["revenue_robux"], "500.0")
            self.assertTrue((t / "import_quality.json").exists())

    def test_json_and_empty_inputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "d.json"
            p.write_text('{"rows": [{"date": "2026-09-01", "dau": 5}]}', encoding="utf-8")
            self.assertEqual(read_table(p)[0]["dau"], 5)
            with self.assertRaises(DataError):
                read_table(Path(tmp) / "nope.csv")
            with self.assertRaises(DataError):
                import_analytics.normalize([], "daily")


if __name__ == "__main__":
    unittest.main()
