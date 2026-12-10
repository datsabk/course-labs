"""Unit tests for app/budget.py. Run them from the lab folder: make test (the CI workflow runs the same command)."""
import unittest

from app.budget import allowed_downtime_minutes, budget_left_percent


class AllowedDowntimeTest(unittest.TestCase):
    def test_three_nines_over_30_days(self):
        # 30 days x 1440 minutes x 0.1 % = 43.2 minutes
        self.assertAlmostEqual(allowed_downtime_minutes(99.9), 43.2)

    def test_two_nines_over_7_days(self):
        # 7 days x 1440 minutes x 1 % = 100.8 minutes
        self.assertAlmostEqual(allowed_downtime_minutes(99, days=7), 100.8)

    def test_rejects_an_slo_of_100(self):
        # 100 % allows no downtime at all, so it has no error budget to work with
        with self.assertRaises(ValueError):
            allowed_downtime_minutes(100)


class BudgetLeftTest(unittest.TestCase):
    def test_nothing_spent(self):
        self.assertEqual(budget_left_percent(99.9, 0), 100.0)

    def test_half_spent(self):
        # 21.6 of the 43.2 allowed minutes are gone
        self.assertEqual(budget_left_percent(99.9, 21.6), 50.0)

    def test_overspent_is_zero_not_negative(self):
        self.assertEqual(budget_left_percent(99.9, 60), 0.0)


if __name__ == "__main__":
    unittest.main()
