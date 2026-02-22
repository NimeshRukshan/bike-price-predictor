"""
app.py — FastAPI backend for the Sri Lanka Used Bike Price Predictor

Endpoints:
  POST /predict          → XGBoost prediction + SHAP waterfall
  GET  /metrics          → Model evaluation metrics
  GET  /form-options     → Dropdown values derived from trained model columns
  GET  /market-insights  → Median price per location from the scraped CSV
"""

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from fastapi.middleware.cors import CORSMiddleware
import joblib
import json
import pandas as pd
import numpy as np
import shap
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import io, base64, os, glob

app = FastAPI(title="Bike Price Predictor API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

CURRENT_YEAR = 2026
SEGMENTS = ["commuter", "premium"]   # EngineCC ≤ 150  |  > 150

models    : dict = {}
explainers: dict = {}
columns   : dict = {}

# ── Load models on startup ──────────────────────────────────────────────────
print("Loading models...")
try:
    for seg in SEGMENTS:
        model_path = f"xgboost_bike_model_{seg}.pkl"
        cols_path  = f"expected_columns_{seg}.json"
        if os.path.exists(model_path) and os.path.exists(cols_path):
            models[seg]     = joblib.load(model_path)
            with open(cols_path) as f:
                columns[seg] = json.load(f)
            explainers[seg] = shap.Explainer(models[seg])
            print(f"  Loaded {seg} model ✓")
        else:
            print(f"  Warning: missing files for '{seg}' model — train first.")
except Exception as e:
    print(f"Error loading models: {e}")


# ── Pydantic request schema ─────────────────────────────────────────────────
class BikeRequest(BaseModel):
    Brand    : str
    Model    : str = ""
    Year     : int
    Mileage  : float
    EngineCC : float
    Condition: str


# ── SHAP plot helper ────────────────────────────────────────────────────────
def generate_shap_plot(shap_values) -> str:
    shap.plots.waterfall(shap_values, show=False)
    fig = plt.gcf()
    fig.set_size_inches(12, 8)
    buf = io.BytesIO()
    plt.savefig(buf, format="png", bbox_inches="tight", pad_inches=0.5, dpi=120)
    plt.close()
    buf.seek(0)
    return base64.b64encode(buf.read()).decode("utf-8")


# ── /predict ────────────────────────────────────────────────────────────────
@app.post("/predict")
async def predict_price(req: BikeRequest):
    try:
        # Decide segment from EngineCC
        seg = "commuter" if req.EngineCC <= 150 else "premium"
        if seg not in models:
            raise HTTPException(400, f"No trained model for segment '{seg}'. Train first.")

        model      = models[seg]
        explainer  = explainers[seg]
        exp_cols   = columns[seg]

        age = CURRENT_YEAR - req.Year

        data = {
            "Age"     : [age],
            "Mileage" : [req.Mileage],
            "EngineCC": [req.EngineCC],
            "Brand"   : [req.Brand],
            "Condition": [req.Condition],
        }
        df_input = pd.DataFrame(data)
        X_encoded = pd.get_dummies(df_input, columns=["Brand", "Condition"], drop_first=False)

        # Align columns to what the model expects
        for col in exp_cols:
            if col not in X_encoded.columns:
                X_encoded[col] = 0
        X_encoded = X_encoded[exp_cols]

        # Prediction
        predicted_price = float(max(0, model.predict(X_encoded)[0]))

        # SHAP
        shap_values = explainer(X_encoded)
        sv_instance = shap_values[0]
        shap_img_b64 = generate_shap_plot(sv_instance)

        # Top feature impacts (active features only, exclude 0 impact)
        encoded_vals = X_encoded.iloc[0].to_dict()
        feature_impacts = {}
        for col, shap_val in zip(exp_cols, sv_instance.values):
            # If it's a one-hot column, only show it if the user actually selected it
            is_onehot = any(col.startswith(p) for p in ["Brand_", "Condition_", "Location_"])
            if is_onehot and encoded_vals.get(col, 0) <= 0:
                continue
            
            # Skip if the SHAP impact is exactly 0.0 (no effect)
            if abs(shap_val) < 0.1:
                continue
                
            feature_impacts[col] = float(shap_val)

        sorted_impacts = sorted(feature_impacts.items(), key=lambda x: abs(x[1]), reverse=True)
        top_features = [{"feature": k, "impact": v} for k, v in sorted_impacts[:5]]

        location_known = True

        return {
            "predicted_price"  : predicted_price,
            "segment"          : seg,
            "shap_image_base64": shap_img_b64,
            "top_features"     : top_features,
            "base_value"       : float(sv_instance.base_values),
            "location_known"   : location_known,
        }

    except Exception as e:
        import traceback; traceback.print_exc()
        raise HTTPException(500, str(e))


# ── /metrics ────────────────────────────────────────────────────────────────
@app.get("/metrics")
async def get_metrics():
    metrics = {}
    for seg in SEGMENTS:
        path = f"eval_metrics_{seg}.json"
        if os.path.exists(path):
            with open(path) as f:
                metrics[seg] = json.load(f)
    if not metrics:
        return {"error": "No metrics found. Train models first."}
    return metrics


# ── /form-options ────────────────────────────────────────────────────────────
@app.get("/form-options")
async def get_form_options():
    """Derive dropdown choices from the trained model's expected columns."""
    try:
        brands_set     : set = set()
        conditions_set : set = set()
        locations_set  : set = set()
        models_dict    : dict = {}

        for seg in SEGMENTS:
            path = f"expected_columns_{seg}.json"
            if not os.path.exists(path):
                continue
            with open(path) as f:
                cols = json.load(f)
            for col in cols:
                if col.startswith("Brand_"):
                    val = col[len("Brand_"):]
                    if val.lower() != "other":
                        brands_set.add(val)
                elif col.startswith("Condition_"):
                    val = col[len("Condition_"):]
                    conditions_set.add(val)
                elif col.startswith("Location_"):
                    val = col[len("Location_"):]
                    if val.lower() != "other":
                        locations_set.add(val)

        # Get models from latest CSV
        csv_files = sorted(
            [f for f in os.listdir(".") if f.startswith("bike_data_") and f.endswith(".csv")],
            reverse=True,
        )
        if csv_files:
            try:
                import re
                import collections
                df = pd.read_csv(csv_files[0])
                if "Model" in df.columns and "Brand" in df.columns:
                    for brand, grp in df.groupby("Brand"):
                        brand_str = str(brand).strip()
                        if brand_str.lower() == "other": continue
                        
                        models_for_brand = []
                        for raw_model in grp["Model"].dropna():
                            m = str(raw_model).strip()
                            # Remove brand name
                            m = re.sub(f"(?i)^{re.escape(brand_str)}\\s+", "", m)
                            # Remove trailing Motorbike
                            m = re.sub(r"(?i)\s+Motorbike$", "", m)
                            # Remove trailing year
                            m = re.sub(r"\s+\d{4}$", "", m)
                            
                            # Clean up noisy words
                            m = re.sub(r"(?i)\b(brand new|brand|new|used|unregistered|mint|condition|good|excellent|es)\b", "", m)
                            
                            # Remove hyphens
                            m = m.replace("-", " ")
                            
                            # Add space between letters and numbers (CT100 -> CT 100)
                            m = re.sub(r"([a-zA-Z])(\d+)", r"\1 \2", m)
                            m = re.sub(r"(\d+)([a-zA-Z])", r"\1 \2", m)
                            
                            m = " ".join(m.split())
                            if m:
                                models_for_brand.append(m)
                        
                        # Group by lowercase to find the best capitalization
                        model_variants = collections.defaultdict(list)
                        for m in models_for_brand:
                            model_variants[m.lower()].append(m)
                        
                        clean_models = []
                        for m_lower, variants in model_variants.items():
                            if len(variants) >= 3:
                                best_case = collections.Counter(variants).most_common(1)[0][0]
                                clean_models.append(best_case)
                        
                        if clean_models:
                            models_dict[brand_str] = sorted(clean_models)
            except Exception as e:
                print(f"Error extracting models: {e}")

        return {
            "brands"    : sorted(brands_set),
            "conditions": sorted(conditions_set),
            "locations" : sorted(locations_set),
            "models"    : models_dict,
        }

    except Exception as e:
        import traceback; traceback.print_exc()
        raise HTTPException(500, str(e))


# ── /market-insights ────────────────────────────────────────────────────────
@app.get("/market-insights")
async def get_market_insights(
    location : str   = "",
    brand    : str   = "",
    model    : str   = "",
    year     : int   = 0,
    engine_cc: float = 0,
    mileage  : float = 0,
):
    """Returns median price per city, filtered by brand, model, year, mileage, and engine segment."""
    try:
        csv_files = sorted(
            [f for f in os.listdir(".") if f.startswith("bike_data_") and f.endswith(".csv")],
            reverse=True,
        )
        if not csv_files:
            raise HTTPException(404, "No bike dataset CSV found.")

        df = pd.read_csv(csv_files[0])
        df["Price"]    = pd.to_numeric(df["Price"],    errors="coerce")
        df["EngineCC"] = pd.to_numeric(df["EngineCC"], errors="coerce")
        df = df.dropna(subset=["Price"])
        df = df[df["Price"] > 0]

        df_f = df.copy()

        # Filter by brand
        if brand.strip():
            mask = df_f["Brand"].str.lower() == brand.strip().lower()
            if mask.sum() >= 5:
                df_f = df_f[mask]

        # Filter by model
        if model.strip():
            mask = df_f["Model"].str.contains(model.strip(), case=False, na=False)
            if mask.sum() >= 3:
                df_f = df_f[mask]

        # Filter by year (+/- 2 years for decent sample size)
        if year and year > 0:
            mask = (df_f["Year"] >= year - 2) & (df_f["Year"] <= year + 2)
            if mask.sum() >= 3:
                df_f = df_f[mask]

        # Filter by mileage (+/- 20%)
        if mileage and mileage > 0:
            margin = mileage * 0.20
            mask = (df_f["Mileage"] >= mileage - margin) & (df_f["Mileage"] <= mileage + margin)
            if mask.sum() >= 3:
                df_f = df_f[mask]

        # Filter by engine segment
        if engine_cc and engine_cc > 0:
            if engine_cc <= 150:
                mask = df_f["EngineCC"] <= 150
            else:
                mask = df_f["EngineCC"] > 150
            
            if mask.sum() >= 3:
                df_f = df_f[mask]

        # Remove price outliers (10th–90th pct) only if sample is large enough
        if len(df_f) > 10:
            q1 = df_f["Price"].quantile(0.10)
            q3 = df_f["Price"].quantile(0.90)
            df_f = df_f[(df_f["Price"] >= q1) & (df_f["Price"] <= q3)]

        df_f["Location"] = df_f["Location"].astype(str).str.strip()

        stats = (
            df_f.groupby("Location")["Price"]
            .agg(["median", "count"])
            .reset_index()
        )
        stats.columns = ["location", "median_price", "count"]
        # If we have very few data points, allow even 1 count per city
        if stats["count"].sum() < 30:
            stats = stats[stats["count"] >= 1]
        else:
            stats = stats[stats["count"] >= 2]
        stats = stats.sort_values("median_price", ascending=False)

        selected_city = location.strip()
        selected_row = None
        if selected_city:
            sel = stats[stats["location"].str.lower() == selected_city.lower()]
            if not sel.empty:
                selected_row = sel.iloc[[0]]

        top15 = stats.head(15)
        if selected_row is not None:
            already = top15["location"].str.lower().eq(selected_city.lower()).any()
            if not already:
                top15 = pd.concat([top15, selected_row], ignore_index=True)

        return {
            "selected_city" : selected_city,
            "locations"     : top15["location"].tolist(),
            "median_prices" : [round(float(p), 2) for p in top15["median_price"].tolist()],
            "counts"        : top15["count"].tolist(),
        }

    except Exception as e:
        import traceback; traceback.print_exc()
        raise HTTPException(500, str(e))


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
