from datetime import date, timedelta
import joblib
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder

df = pd.read_csv("ml/data/synthetic_orders.csv")

# 1. Add up the slots -> one row per date + item
daily = (df.groupby(["date", "item", "weekday", "exam_week"], as_index=False)["quantity"].sum())

# 2. Time-based split: first 80% of dates train, last 20% test
dates = sorted(daily["date"].unique())
cut = dates[int(len(dates) * 0.8)]
train = daily[daily["date"] < cut]
test = daily[daily["date"] >= cut]

FEATURES = ["item", "weekday", "exam_week"]
X_train, y_train = train[FEATURES], train["quantity"]
X_test, y_test = test[FEATURES], test["quantity"]

def make_pipeline(model):
    prep = ColumnTransformer(
        [("cat", OneHotEncoder(handle_unknown="ignore"), ["item", "weekday"])],
        remainder="passthrough",  # exam_week goes through unchanged
    )
    return Pipeline([("prep", prep), ("model", model)])

FACTORIES = {
    "Linear regression": lambda: make_pipeline(LinearRegression()),
    "Random forest": lambda: make_pipeline(RandomForestRegressor(n_estimators=200, random_state=42)),
}

# 3. Baseline: average for that item on that weekday (from training data only)
table = train.groupby(["item", "weekday"])["quantity"].mean().rename("pred").reset_index()
merged = test.merge(table, on=["item", "weekday"], how="left")
baseline_pred = merged["pred"].fillna(train["quantity"].mean())

results = {"Baseline (weekday average)": mean_absolute_error(merged["quantity"], baseline_pred)}

# 4. Train and score each model on the unseen test dates
for name, make in FACTORIES.items():
    model = make()
    model.fit(X_train, y_train)
    results[name] = mean_absolute_error(y_test, model.predict(X_test))

print(f"Train: {train['date'].min()} to {train['date'].max()} ({len(train)} rows)")
print(f"Test:  {test['date'].min()} to {test['date'].max()} ({len(test)} rows)")
print(f"Average units per item per day in test: {y_test.mean():.1f}\n")
for name, mae in results.items():
    print(f"{name:28s} MAE = {mae:.2f}")

# 5. Keep the better of the two real models, retrain it on ALL data, save it
best = min(FACTORIES, key=lambda n: results[n])
final = FACTORIES[best]()
final.fit(daily[FEATURES], daily["quantity"])
joblib.dump(final, "ml/demand_model.joblib")
print(f"\nSaved: {best} -> ml/demand_model.joblib")

# 6. Quick demo: forecast for tomorrow
tomorrow = date.today() + timedelta(days=1)
if tomorrow.weekday() == 6:
    print("Tomorrow is Sunday (closed in our data).")
else:
    demo = pd.DataFrame({"item": sorted(daily["item"].unique()),
                         "weekday": tomorrow.weekday(), "exam_week": 0})
    demo["predicted"] = final.predict(demo[FEATURES]).round().astype(int)
    print(f"\nForecast for {tomorrow}:")
    print(demo[["item", "predicted"]].to_string(index=False))