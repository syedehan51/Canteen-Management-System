import joblib
import pandas as pd
from datetime import date, timedelta
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder

SLOTS = [f"{h:02d}:{m:02d}" for h in range(10, 17) for m in (0, 30)]

df = pd.read_csv("ml/data/synthetic_orders.csv")

# 1. Total units per date + slot, with zeros filled in for empty slots
days = df[["date", "weekday", "exam_week"]].drop_duplicates()
grid = days.merge(pd.DataFrame({"slot": SLOTS}), how="cross")
totals = df.groupby(["date", "slot"], as_index=False)["quantity"].sum()
slot_daily = grid.merge(totals, on=["date", "slot"], how="left")
slot_daily["quantity"] = slot_daily["quantity"].fillna(0)

# 2. Time-based split
dates = sorted(slot_daily["date"].unique())
cut = dates[int(len(dates) * 0.8)]
train = slot_daily[slot_daily["date"] < cut]
test = slot_daily[slot_daily["date"] >= cut]

FEATURES = ["slot", "weekday", "exam_week"]
X_train, y_train = train[FEATURES], train["quantity"]
X_test, y_test = test[FEATURES], test["quantity"]

def make_pipeline(model):
    prep = ColumnTransformer(
        [("cat", OneHotEncoder(handle_unknown="ignore"), ["slot", "weekday"])],
        remainder="passthrough",
    )
    return Pipeline([("prep", prep), ("model", model)])

FACTORIES = {
    "Linear regression": lambda: make_pipeline(LinearRegression()),
    "Random forest": lambda: make_pipeline(RandomForestRegressor(n_estimators=200, random_state=42)),
}

# 3. Baseline: average for that slot on that weekday
table = train.groupby(["slot", "weekday"])["quantity"].mean().rename("pred").reset_index()
merged = test.merge(table, on=["slot", "weekday"], how="left")
baseline_pred = merged["pred"].fillna(train["quantity"].mean())
results = {"Baseline (slot+weekday average)": mean_absolute_error(merged["quantity"], baseline_pred)}

for name, make in FACTORIES.items():
    model = make()
    model.fit(X_train, y_train)
    results[name] = mean_absolute_error(y_test, model.predict(X_test))

print(f"Average units per slot in test: {y_test.mean():.1f}\n")
for name, mae in results.items():
    print(f"{name:34s} MAE = {mae:.2f}")

# 4. Keep the better real model, retrain on all data
best = min(FACTORIES, key=lambda n: results[n])
final = FACTORIES[best]()
final.fit(slot_daily[FEATURES], slot_daily["quantity"])

# 5. Busy / Moderate / Quiet cutoffs from the history
low = float(slot_daily["quantity"].quantile(0.33))
high = float(slot_daily["quantity"].quantile(0.67))

joblib.dump({"model": final, "low": low, "high": high, "slots": SLOTS},
            "ml/slot_model.joblib")
print(f"\nSaved: {best} -> ml/slot_model.joblib")
print(f"Cutoffs: Quiet <= {low:.1f} < Moderate <= {high:.1f} < Busy")

# 6. Demo: tomorrow's slots
tomorrow = date.today() + timedelta(days=1)
if tomorrow.weekday() == 6:
    print("Tomorrow is Sunday (closed in our data).")
else:
    demo = pd.DataFrame({"slot": SLOTS, "weekday": tomorrow.weekday(), "exam_week": 0})
    demo["predicted"] = final.predict(demo[FEATURES]).round(1)
    demo["label"] = demo["predicted"].apply(
        lambda p: "Busy" if p > high else ("Moderate" if p > low else "Quiet"))
    print(f"\nSlot forecast for {tomorrow}:")
    print(demo[["slot", "predicted", "label"]].to_string(index=False))