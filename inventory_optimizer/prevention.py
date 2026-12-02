"""Deterministic, side-effect-free purchase scenario evaluation."""
from math import isfinite


def evaluate_proposal(item, quantity, arrival_days, freight=0.0):
    values = [quantity, arrival_days, freight]
    if not all(isfinite(float(v)) and float(v) >= 0 for v in values):
        raise ValueError('Proposal inputs must be finite and nonnegative.')
    if quantity <= 0 or int(quantity) != quantity:
        raise ValueError('Quantity must be a positive whole number.')
    demand = float(item['avg_daily_demand'])
    available = float(item['current_stock']) - float(item['committed_stock'])
    # Open orders have no delivery schedule in this schema: do not assume arrival.
    balance = available - demand * arrival_days
    return {
        'quantity': int(quantity), 'arrival_days': float(arrival_days),
        'purchase_cost': round(quantity * float(item['unit_cost']) + freight, 2),
        'unfilled_units_before_arrival': round(max(0.0, -balance), 2),
        'balance_after_arrival': round(balance + quantity, 2),
        'cover_after_arrival': max(0.0, balance + quantity) / demand if demand > 0 else None,
        'prevents_gap': balance >= 0,
    }
