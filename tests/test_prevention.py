import unittest
from inventory_optimizer.prevention import evaluate_proposal

class PreventionTests(unittest.TestCase):
    def setUp(self):
        self.item = dict(current_stock=38, committed_stock=8, avg_daily_demand=10, unit_cost=5, units_on_order=1000)

    def test_late_receipt_does_not_hide_shortage(self):
        p = evaluate_proposal(self.item, 80, 5, 20)
        self.assertFalse(p['prevents_gap'])
        self.assertEqual(p['unfilled_units_before_arrival'], 20)
        self.assertEqual(p['cover_after_arrival'], 6)
        self.assertEqual(p['purchase_cost'], 420)

    def test_early_receipt_and_zero_demand(self):
        self.assertTrue(evaluate_proposal(self.item, 80, 2)['prevents_gap'])
        self.item['avg_daily_demand'] = 0
        self.assertIsNone(evaluate_proposal(self.item, 80, 2)['cover_after_arrival'])

    def test_invalid_inputs(self):
        for args in [(0, 1), (1.5, 1), (10, -1), (10, float('nan'))]:
            with self.assertRaises(ValueError):
                evaluate_proposal(self.item, *args)
