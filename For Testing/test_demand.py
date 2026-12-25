# I Created this file to test the demand analysis and alert generation logic in isolation.

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from datetime import date, timedelta
from app.services.demand import analyze_demand_and_stock
from app.services.alerts import format_alerts_whatsapp

# Mock inventory covering all 3 layers + seasonal items
inventory = [
    {"name": "Maggi", "quantity": 10, "lead_time_days": 2, "item_type": "core"},
    {"name": "Fortune Oil", "quantity": 4, "min_stock": 5, "item_type": "core"},  # Priority 1: Manual
    {"name": "New Soap", "quantity": 2, "last_restock_qty": 20, "item_type": "core"},  # Priority 3: Cold start (20% = 4)
    {"name": "Gulal", "quantity": 15, "lead_time_days": 2, "item_type": "seasonal_non_perishable"},
    {"name": "Gujiya Box", "quantity": 8, "expiry": "2027-04-01", "item_type": "seasonal_perishable"},
]

def run_test(title, today, sales):
    print(f"\n{'='*50}\nTEST: {title} (Date: {today})\n{'='*50}")
    report = analyze_demand_and_stock(inventory, sales, today=today)
    print(format_alerts_whatsapp({"demand": report}))

# 1. Normal Day + Sudden Spike on Maggi (3+ separate tx in last 2 days)
normal_day = date(2027, 2, 10)
sales_spike = (
    [{"item": "Maggi", "quantity": 2, "date": str(normal_day - timedelta(days=d))} for d in range(3, 12)]
    + [{"item": "Maggi", "quantity": 5, "date": str(normal_day - timedelta(days=1))}] * 3  # 3 tx = real spike
)
run_test("1. Normal Day + Spike + Manual + Cold Start", normal_day, sales_spike)

# 2. Pre-Festival (3 days before Holi: 2027-03-17)
run_test("2. Pre-Festival Boost (Holi)", date(2027, 3, 17), [])

# 3. Taper Window (Last day of Holi: 2027-03-22 — Gulal/Gujiya delivery arrives too late)
run_test("3. Taper Stop-Order Window (Holi)", date(2027, 3, 22), [])

# 4. Post-Festival Cleanup (Day after Holi: 2027-03-23)
run_test("4. Post-Festival Cleanup (Holi)", date(2027, 3, 23), [])