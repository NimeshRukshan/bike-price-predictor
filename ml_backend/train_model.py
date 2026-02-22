
"""
train_model.py — XGBoost Regressor for Sri Lanka Used Motorcycle Price Prediction

Data sources: ikman.lk + riyasewana.com (scraped by scraper.py)
Features:     Brand, Year, Mileage, EngineCC, Condition, Location
Target:       Price (LKR)

Trains TWO models:
  - Commuter bikes  (EngineCC <= 150cc)
  - Premium bikes   (EngineCC > 150cc)
"""

import pandas as pd
import numpy as np
from sklearn.model_selection import train_test_split, RandomizedSearchCV
from sklearn.metrics import mean_squared_error, mean_absolute_error, r2_score
import xgboost as xgb
import joblib
import json
import os
import glob

# ==========================================
# 1. Load Dataset
# ==========================================
print("Loading dataset...")
csv_files = glob.glob("bike_data_*.csv")
if not csv_files:
    raise FileNotFoundError("No bike_data_*.csv found. Run scraper.py first.")

latest_csv = max(csv_files, key=os.path.getctime)
print(f"Using: {latest_csv}")

df = pd.read_csv(latest_csv)
print(f"Raw rows: {len(df)}")

# ==========================================
# 2. Clean & Preprocess
# ==========================================

# --- Price ---
df["Price"] = pd.to_numeric(df["Price"], errors="coerce")
df = df[df["Price"].notna() & (df["Price"] > 0)]
df = df[(df["Price"] >= 5_000) & (df["Price"] <= 15_000_000)]

# --- Year ---
df["Year"] = pd.to_numeric(df["Year"], errors="coerce")
current_year = 2026
df = df[df["Year"].notna()]
df = df[(df["Year"] >= 1985) & (df["Year"] <= current_year)]
df["Age"] = current_year - df["Year"]   # derived feature

# --- Mileage ---
df["Mileage"] = pd.to_numeric(df["Mileage"], errors="coerce")
# Impute missing mileage with median per brand
df["Mileage"] = df.groupby("Brand")["Mileage"].transform(
    lambda x: x.fillna(x.median())
)
df["Mileage"] = df["Mileage"].fillna(df["Mileage"].median())
df["Mileage"] = df["Mileage"].clip(0, 500_000)

# --- EngineCC ---
df["EngineCC"] = pd.to_numeric(df["EngineCC"], errors="coerce")
df["EngineCC"] = df["EngineCC"].fillna(125)  # most common in SL
df["EngineCC"] = df["EngineCC"].clip(50, 2000)

# --- Brand normalization ---
BRAND_MAP = {
    "other": "Other",
}
df["Brand"] = df["Brand"].str.strip()
rare_brands = df["Brand"].value_counts()
rare_brands = rare_brands[rare_brands < 15].index
df["Brand"] = df["Brand"].replace(rare_brands, "Other")

# --- Condition normalization ---
df["Condition"] = df["Condition"].astype(str).str.strip().str.title()
rare_cond = df["Condition"].value_counts()
rare_cond = rare_cond[rare_cond < 5].index
df["Condition"] = df["Condition"].replace(rare_cond, "Other")

# --- Location normalization ---
df["Location"] = df["Location"].astype(str).str.strip()
rare_locs = df["Location"].value_counts()
rare_locs = rare_locs[rare_locs < 10].index
df["Location"] = df["Location"].replace(rare_locs, "Other")

print(f"Clean rows after preprocessing: {len(df)}")
print(f"Brands: {sorted(df['Brand'].unique().tolist())}")
print(f"Conditions: {sorted(df['Condition'].unique().tolist())}")

# ==========================================
# 3. Train Function (Commuter / Premium)
# ==========================================

def train_bike_model(df_subset: pd.DataFrame, segment_label: str):
    print(f"\n{'='*50}")
    print(f"Training model for: {segment_label}")
    print(f"{'='*50}")

    if len(df_subset) < 30:
        print(f"Not enough data ({len(df_subset)} rows). Skipping.")
        return

    # Per-brand outlier removal (5th–95th percentile)
    cleaned_groups = []
    for brand, grp in df_subset.groupby("Brand"):
        q_lo = grp["Price"].quantile(0.05)
        q_hi = grp["Price"].quantile(0.95)
        cleaned_groups.append(grp[(grp["Price"] >= q_lo) & (grp["Price"] <= q_hi)])
    df_clean = pd.concat(cleaned_groups).copy()
    print(f"Rows after per-brand outlier removal: {len(df_clean)} (was {len(df_subset)})")

    # Feature set
    features = ["Brand", "Age", "Mileage", "EngineCC", "Condition"]
    X = df_clean[features].copy()
    y = df_clean["Price"].copy()

    # One-hot encode categoricals
    X_encoded = pd.get_dummies(
        X,
        columns=["Brand", "Condition"],
        drop_first=False
    )
    expected_columns = list(X_encoded.columns)

    with open(f"expected_columns_{segment_label.lower()}.json", "w") as f:
        json.dump(expected_columns, f)
    print(f"Saved {len(expected_columns)} expected columns.")

    # Train / Validation / Test split  (70 / 15 / 15)
    X_temp, X_test, y_temp, y_test = train_test_split(
        X_encoded, y, test_size=0.15, random_state=42
    )
    X_train, X_val, y_train, y_val = train_test_split(
        X_temp, y_temp, test_size=0.1765, random_state=42  # ~15% of total
    )
    print(f"Train: {len(X_train)} | Val: {len(X_val)} | Test: {len(X_test)}")

    # ---- XGBoost Regressor with Hyperparameter Tuning ----
    base_model = xgb.XGBRegressor(
        objective="reg:quantileerror",
        quantile_alpha=0.5,
        random_state=42,
        monotone_constraints={"Age": -1, "Mileage": -1}
    )

    param_distributions = {
        "n_estimators": [300, 500, 700],
        "learning_rate": [0.01, 0.03, 0.05, 0.1],
        "max_depth": [4, 6, 8],
        "subsample": [0.7, 0.8, 0.9],
        "colsample_bytree": [0.7, 0.8, 0.9],
        "min_child_weight": [3, 5, 7],
    }

    # Randomized search with 3-fold cross-validation
    search = RandomizedSearchCV(
        base_model,
        param_distributions=param_distributions,
        n_iter=10,  # Limits search space for faster processing, increase for better marks
        scoring="neg_root_mean_squared_error",
        cv=3,
        verbose=1,
        random_state=42,
        n_jobs=-1,
    )

    print("Running RandomizedSearchCV for Hyperparameter tuning...")
    search.fit(X_train, y_train)
    
    model = search.best_estimator_
    print(f"Best hyperparameters found: {search.best_params_}")

    # ---- Evaluation ----
    y_pred = model.predict(X_test)
    rmse  = float(np.sqrt(mean_squared_error(y_test, y_pred)))
    mae   = float(mean_absolute_error(y_test, y_pred))
    r2    = float(r2_score(y_test, y_pred))
    mape  = float(np.mean(np.abs((y_test - y_pred) / (y_test + 1e-9))) * 100)
    pinball = float(np.mean(np.maximum(0.5 * (y_test - y_pred), (0.5 - 1) * (y_test - y_pred))))

    print(f"\n--- {segment_label} Model Evaluation ---")
    print(f"Pinball Loss: LKR {pinball:>15,.2f}")
    print(f"RMSE:  LKR {rmse:>15,.2f}")
    print(f"MAE:   LKR {mae:>15,.2f}")
    print(f"R²:    {r2:.4f}")
    print(f"MAPE:  {mape:.2f}%")

    eval_metrics = {
        "pinball_loss": pinball,
        "rmse": rmse,
        "mae": mae,
        "r2": r2,
        "mape": mape,
        "n_train": int(len(X_train)),
        "n_test": int(len(X_test)),
        "objective": "quantile_median",
    }
    with open(f"eval_metrics_{segment_label.lower()}.json", "w") as f:
        json.dump(eval_metrics, f)

    model_file = f"xgboost_bike_model_{segment_label.lower()}.pkl"
    joblib.dump(model, model_file)
    print(f"Model saved → {model_file}")


# ==========================================
# 4. Run Training for Both Segments
# ==========================================
df_commuter = df[df["EngineCC"] <= 150].copy()
df_premium  = df[df["EngineCC"] > 150].copy()

train_bike_model(df_commuter, "Commuter")
train_bike_model(df_premium,  "Premium")

print("\nAll models trained successfully.")
