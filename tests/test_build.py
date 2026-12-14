import csv
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import build  # noqa: E402


class HeatIndex(unittest.TestCase):
    def test_nws_table_value(self):  # 90 F at 70% humidity is about 106 F
        self.assertAlmostEqual(build.c_to_f(build.heat_index_c(build.f_to_c(90), 70)), 106, delta=1)

    def test_cool_air_is_returned_unchanged(self):
        self.assertEqual(build.heat_index_c(20.0, 90), 20.0)


class Data(unittest.TestCase):
    def test_tables_are_complete_and_plausible(self):
        cities = json.loads((ROOT / "data" / "cities.json").read_text(encoding="utf-8"))
        with open(ROOT / "data" / "hourly.csv", encoding="utf-8") as fh:
            hourly = list(csv.DictReader(fh))
        with open(ROOT / "data" / "monthly.csv", encoding="utf-8") as fh:
            monthly = list(csv.DictReader(fh))
        self.assertEqual(len(hourly), len(cities) * 12 * 24)
        self.assertEqual(len(monthly), len(cities) * 12)
        for r in hourly:
            self.assertGreaterEqual(float(r["feels_p90"]), float(r["feels_p50"]))
            self.assertTrue(-5 < float(r["feels_p50"]) < 70)
            self.assertTrue(0 <= float(r["rh_p50"]) <= 100)


if __name__ == "__main__":
    unittest.main()
