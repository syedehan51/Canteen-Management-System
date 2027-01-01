import os
from datetime import date, timedelta
import numpy as np
import pandas as pd

rng = np.random.default_rng(42)  # fixed seed: same data every run

SLOTS = [f"{h:02d}:{m:02d}" for h in range(10, 17) for m in (0, 30)]
SLOT_WEIGHTS = np.array([0.04, 0.06, 0.08, 0.10, 0.14, 0.17, 0.15,
                         0.10, 0.06, 0.04, 0.03, 0.02, 0.005, 0.005])
end = date(2026, 12, 21)  # fixed so the numbers never change

# Average units sold per day on a normal weekday
BASE_DEMAND = {
    "Zinger Burger": 25,
    "Chicken Biryani": 30,
    "Samosa": 45,
    "Cold Drink": 40,
    "Tea": 35,
    "Beef Burger": 20,
    "Beef Biryani": 22,
    "Spring Roll": 30,
    "Chana Chaat" : 20,
    
}
# Monday=0 ... Saturday=5. Sunday (6) is closed.
WEEKDAY_FACTOR = {0: 1.15, 1: 1.0, 2: 1.0, 3: 1.05, 4: 0.85, 5: 0.6}

DAYS = 60
end = date.today() - timedelta(days=1)
start = end - timedelta(days=DAYS - 1)
exam_start = start + timedelta(days=40)   # a 12-day exam period
exam_end = exam_start + timedelta(days=11)

rows = []
for i in range(DAYS):
    d = start + timedelta(days=i)
    if d.weekday() == 6:
        continue
    exam = exam_start <= d <= exam_end
    for item, base in BASE_DEMAND.items():
        expected = base * WEEKDAY_FACTOR[d.weekday()] * (0.8 if exam else 1.0)
        total = rng.poisson(expected)
        per_slot = rng.multinomial(total, SLOT_WEIGHTS)
        for slot, qty in zip(SLOTS, per_slot):
            if qty > 0:
                rows.append({
                    "date": d.isoformat(),
                    "weekday": d.weekday(),
                    "slot": slot,
                    "item": item,
                    "quantity": int(qty),
                    "exam_week": int(exam),
                })

df = pd.DataFrame(rows)
os.makedirs("ml/data", exist_ok=True)
df.to_csv("ml/data/synthetic_orders.csv", index=False)

print(f"Rows: {len(df)}")
print(f"Dates: {df['date'].min()} to {df['date'].max()}")
print("Total units per item:")
print(df.groupby("item")["quantity"].sum())