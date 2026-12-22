import math
import unittest

from feeder import Branch, Feeder
from hosting import daily_study, hosting_capacity, pv_limit, summarize


class HostingTests(unittest.TestCase):
    def test_matches_analytic_overvoltage_limit(self):
        # Resistive line, no load, 1 kV and 1 MVA so Z is already per-unit.
        # At V = 1.05 the injected power is V * (V - 1) / R = 0.525 p.u.
        feeder = Feeder([Branch("source", "A", 0.1, 0, 1e6, 0, 0)], 1, 1)
        kw, limit = hosting_capacity(feeder, "A", tolerance_kw=0.01)
        self.assertEqual(limit, "overvoltage")
        self.assertAlmostEqual(kw, 525, delta=0.05)

    def test_matches_analytic_thermal_limit(self):
        # P = sqrt(3) * V * I, with voltage rise made negligible.
        feeder = Feeder([Branch("source", "A", 1e-6, 0, 100, 0, 0)], 12.47, 1)
        kw, limit = hosting_capacity(feeder, "A", tolerance_kw=0.01)
        self.assertEqual(limit, "thermal")
        self.assertAlmostEqual(kw, math.sqrt(3) * 12.47 * 100, delta=0.05)

    def test_result_sits_at_the_limit(self):
        feeder = Feeder([Branch("source", "A", 1, 0.5, 150, 200, 80),
                         Branch("A", "B", 2, 1, 150, 300, 100)], 12.47, 1)
        kw, limit = hosting_capacity(feeder, "B", tolerance_kw=0.5)
        self.assertIsNone(pv_limit(feeder, "B", kw, 0.4))
        self.assertEqual(pv_limit(feeder, "B", kw + 0.5, 0.4), limit)

    def test_rejects_feeder_that_starts_overloaded(self):
        feeder = Feeder([Branch("source", "A", 0.1, 0, 1, 500, 0)], 12.47, 1)
        with self.assertRaises(ValueError):
            hosting_capacity(feeder, "A", 1.0)

    def test_daily_energy_balance(self):
        feeder = Feeder([Branch("source", "A", 1, 0.5, 150, 200, 80)], 12.47, 1)
        profile = [(0, 1.0, 0.0), (1, 0.5, 1.0)]
        totals = summarize(daily_study(feeder, profile, {"A": 400}))
        # Load 300 kWh plus losses, supplied by the source and 400 kWh of PV.
        self.assertAlmostEqual(totals["import_kwh"] - totals["export_kwh"] + 400,
                               300 + totals["loss_kwh"], delta=0.2)
        self.assertGreater(totals["export_kwh"], 0)


if __name__ == "__main__":
    unittest.main()
