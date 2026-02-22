import joblib
import pandas as pd
import json
import xgboost as xgb

seg = "commuter"
model = joblib.load(f"xgboost_bike_model_{seg}.pkl")
with open(f"expected_columns_{seg}.json") as f:
    cols = json.load(f)

# Create a dummy row for Honda Dio
base_row = {col: 0 for col in cols}
base_row["Age"] = 5
base_row["EngineCC"] = 110
base_row["Condition_Excellent"] = 1
base_row["Brand_Honda"] = 1

print("Mileage | Predicted Price")
print("-" * 25)
for mileage in [0, 10000, 30000, 50000, 80000, 100000, 150000]:
    base_row["Mileage"] = mileage
    df = pd.DataFrame([base_row])
    # xgb expects same column order
    df = df[cols]
    price = model.predict(df)[0]
    print(f"{mileage:<7} | LKR {price:,.2f}")

