import xgboost as xgb
model = xgb.XGBRegressor(monotone_constraints={"Age": -1, "Mileage": -1})
print("OK")
