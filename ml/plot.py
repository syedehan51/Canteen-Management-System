import pandas as pd
import matplotlib.pyplot as plt
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestRegressor
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder

df = pd.read_csv("ml/data/synthetic_orders.csv")
daily = df.groupby(["date", "item", "weekday", "exam_week"], as_index=False)["quantity"].sum()

dates = sorted(daily["date"].unique())
cut = dates[int(len(dates) * 0.8)]
train, test = daily[daily["date"] < cut], daily[daily["date"] >= cut]

FEATURES = ["item", "weekday", "exam_week"]
prep = ColumnTransformer([("cat", OneHotEncoder(handle_unknown="ignore"), ["item", "weekday"])],
                         remainder="passthrough")
model = Pipeline([("prep", prep), ("model", RandomForestRegressor(n_estimators=200, random_state=42))])
model.fit(train[FEATURES], train["quantity"])
test = test.assign(predicted=model.predict(test[FEATURES]))

ITEM = "Spring Roll"
one = test[test["item"] == ITEM].sort_values("date")

plt.figure(figsize=(9, 4.5))
plt.plot(one["date"], one["quantity"], marker="o", label="Actual")
plt.plot(one["date"], one["predicted"], marker="s", linestyle="--", label="Predicted")
plt.title(f"{ITEM}: actual vs predicted daily units (unseen test days)")
plt.xlabel("Date"); plt.ylabel("Units sold")
plt.xticks(rotation=45, ha="right"); plt.legend(); plt.tight_layout()
plt.savefig("ml/forecast_chart.png", dpi=150)
print("Saved ml/forecast_chart.png")