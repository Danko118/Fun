import unittest
from unittest.mock import patch

from app.limits import BURST, PER_SECOND, MessageBudget


class BudgetTests(unittest.TestCase):
    def test_burst_and_refill(self):
        budget = MessageBudget(last=0)
        other = MessageBudget(last=0)
        with patch("app.limits.time.monotonic", return_value=0) as now:
            for _ in range(BURST):
                self.assertTrue(budget.take())
            self.assertFalse(budget.take())
            self.assertTrue(other.take())
            now.return_value = 1 / PER_SECOND
            self.assertTrue(budget.take())
            self.assertFalse(budget.take())
            now.return_value = 9999
            self.assertTrue(budget.take())
            self.assertEqual(budget.remaining, BURST - 1)
