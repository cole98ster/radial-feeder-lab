import math
import unittest

from feeder import Branch, Feeder


class FeederTests(unittest.TestCase):
    def setUp(self):
        self.feeder = Feeder([
            Branch("source", "A", 1.0, 0.5, 100, 200, 100),
            Branch("A", "B", 2.0, 1.0, 100, 300, 100),
            Branch("A", "C", 1.5, 0.5, 100, 400, 150),
        ], 12.47, 1.0)

    def test_no_load(self):
        result = self.feeder.solve(0)
        self.assertTrue(all(voltage == 1 for voltage in result.voltages.values()))
        self.assertEqual(result.losses_kw, 0)

    def test_power_balance(self):
        result = self.feeder.solve()
        self.assertAlmostEqual(result.source_kva.real, 900 + result.losses_kw, places=5)
        reactive_loss = sum(b.x_ohm / self.feeder.z_base * abs(result.currents[b.bus])**2
                            * 1000 for b in self.feeder.branches)
        self.assertAlmostEqual(result.source_kva.imag, 350 + reactive_loss, places=5)

    def test_branch_current_and_voltage_drop(self):
        result = self.feeder.solve()
        load_current = (complex(200, 100) / 1000 / result.voltages["A"]).conjugate()
        self.assertAlmostEqual(abs(result.currents["A"] - load_current - result.currents["B"]
                                   - result.currents["C"]), 0, places=8)
        self.assertLess(abs(result.voltages["B"]), abs(result.voltages["A"]))

    def test_analytic_two_bus_resistive_case(self):
        feeder = Feeder([Branch("source", "A", 0.1, 0, 1000, 100, 0)], 1, 1)
        # V^2 - V + R*P = 0 for a unity source and purely resistive case.
        expected = (1 + math.sqrt(1 - 4 * 0.1 * 0.1)) / 2
        self.assertAlmostEqual(feeder.solve().voltages["A"].real, expected, places=8)

    def test_pv_reduces_import_and_supports_voltage(self):
        original = self.feeder.solve()
        with_pv = self.feeder.solve(pv_kw={"B": 250})
        self.assertLess(with_pv.source_kva.real, original.source_kva.real)
        self.assertGreater(abs(with_pv.voltages["B"]), abs(original.voltages["B"]))
        exported = self.feeder.solve(0, pv_kw={"B": 250})
        self.assertLess(exported.source_kva.real, 0)

    def test_reject_disconnected_or_duplicate_bus(self):
        with self.assertRaises(ValueError):
            Feeder([Branch("missing", "A", 1, 1, 100, 0, 0)], 12.47, 1)
        with self.assertRaises(ValueError):
            Feeder([self.feeder.branches[0]] * 2, 12.47, 1)

    def test_reject_nonconvergence(self):
        with self.assertRaises(RuntimeError):
            self.feeder.solve(max_iterations=1)


if __name__ == "__main__":
    unittest.main()
