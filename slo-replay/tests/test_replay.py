import csv
import io
import unittest
from contextlib import redirect_stdout
from fractions import Fraction
from pathlib import Path
from unittest.mock import patch

from replay import Sample, demo, read_csv, replay, report


def samples(start, stop, requests=1000, errors=1):
    return [Sample(i, requests, errors) for i in range(start, stop + 1)]


def parse(text):
    with patch.object(Path, "open", return_value=io.StringIO(text)):
        return list(replay(read_csv(Path("input.csv"))))


class ReplayTests(unittest.TestCase):
    def test_demo_requires_both_windows_then_recovers(self):
        readings = {r.sample.minute: r for r in replay(demo())}
        self.assertEqual(len(readings), 150)
        self.assertEqual(readings[59].state, "UNKNOWN")
        self.assertEqual(readings[60].state, "OK")
        self.assertEqual(readings[68].long, Fraction("14.2"))
        self.assertEqual(readings[69].long, Fraction("15.85"))
        self.assertEqual([i for i, r in readings.items() if r.state == "FIRING"],
                         list(range(69, 80)))
        self.assertEqual(readings[80].short, 1)
        self.assertEqual(readings[80].long, Fraction("25.75"))
        self.assertEqual(readings[80].state, "OK")

    def test_threshold_is_inclusive(self):
        self.assertEqual(list(replay(samples(1, 60, 10000, 144)))[-1].state, "FIRING")

    def test_rounding_does_not_trigger_an_alert(self):
        self.assertEqual(list(replay(samples(1, 60, 1000000, 14399)))[-1].state, "OK")

    def test_rates_are_weighted_by_requests(self):
        rows = samples(1, 59, 1000, 0) + [Sample(60, 1, 1)]
        last = list(replay(rows))[-1]
        self.assertEqual(last.short, Fraction(1000, 4001))
        self.assertEqual(last.long, Fraction(1000, 59001))

    def test_gap_resets_both_windows_without_reporting_recovery(self):
        rows = samples(1, 60, 1000, 100) + samples(62, 121)
        readings = list(replay(rows))
        self.assertIsNone(readings[60].short)
        self.assertEqual(readings[-2].state, "UNKNOWN")
        self.assertEqual(readings[-1].state, "OK")
        with redirect_stdout(io.StringIO()) as output:
            report(readings, False)
        self.assertNotIn("RESOLVED", output.getvalue())

    def test_idle_minutes_differ_from_gaps(self):
        readings = list(replay(samples(1, 59) + samples(60, 64, 0, 0)))
        self.assertEqual(readings[59].state, "OK")
        self.assertIsNone(readings[-1].short)
        self.assertEqual(readings[-1].long, 1)
        self.assertEqual(readings[-1].state, "UNKNOWN")

    def test_all_idle_is_unknown(self):
        last = list(replay(samples(1, 60, 0, 0)))[-1]
        self.assertIsNone(last.long)
        self.assertEqual(last.state, "UNKNOWN")

    def test_duplicate_or_decreasing_minutes_are_invalid(self):
        for i in (2, 1):
            with self.subTest(i=i), self.assertRaises(ValueError):
                list(replay([Sample(2, 100, 1), Sample(i, 100, 1)]))

    def test_csv_accepts_minute_deltas(self):
        self.assertEqual(parse("minute,requests,errors\n8,80,2\n")[0].sample, Sample(8, 80, 2))

    def test_csv_rejects_empty_or_invalid_values(self):
        header = "minute,requests,errors\n"
        for row in ("", "0,10,1", "1,3,4", "1,-1,0", "1,10,", "1,1.5,0", "1,3,1,1"):
            with self.subTest(row=row), self.assertRaises(ValueError):
                parse(header + row)
        with self.assertRaises(ValueError):
            parse("errors,requests,minute\n1,10,1")

    def test_series_export(self):
        with redirect_stdout(io.StringIO()) as output:
            report(replay(demo()), True)
        rows = list(csv.DictReader(io.StringIO(output.getvalue())))
        self.assertEqual(len(rows), 150)
        self.assertEqual(rows[0]["burn_60m"], "")
        self.assertEqual(rows[68]["state"], "FIRING")
        self.assertEqual(rows[68]["burn_60m"], "15.85")
