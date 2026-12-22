from datetime import datetime
import unittest

from pvpc.calculator import calculate_energy_cost
from pvpc.esios_client import PricePoint


class CalculatorTests(unittest.TestCase):
    def setUp(self):
        self.prices = [
            PricePoint(datetime.fromisoformat("2026-01-01T00:00:00+01:00"), 100.0),
            PricePoint(datetime.fromisoformat("2026-01-01T01:00:00+01:00"), 200.0),
        ]

    def test_cost_uses_hourly_price_and_converts_mwh_to_kwh(self):
        self.assertAlmostEqual(calculate_energy_cost(self.prices, [1.0, 0.5]), 0.2)

    def test_requires_one_consumption_value_per_price(self):
        with self.assertRaises(ValueError):
            calculate_energy_cost(self.prices, [1.0])

    def test_rejects_negative_consumption(self):
        with self.assertRaises(ValueError):
            calculate_energy_cost(self.prices, [1.0, -0.5])

    def test_rejects_non_finite_consumption(self):
        with self.assertRaises(ValueError):
            calculate_energy_cost(self.prices, [1.0, float("nan")])


if __name__ == "__main__":
    unittest.main()
