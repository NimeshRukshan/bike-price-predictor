# 🏍️ BikeAI — Sri Lanka Used Motorcycle Price Predictor

> **MSc in AI — Machine Learning Assignment**
> XGBoost-powered price prediction with SHAP explainability

---

## Project Structure

```
bike-price-dashboard/
├── ml_backend/
│   ├── scraper.py          # Scrapes ikman.lk + riyasewana.com
│   ├── train_model.py      # XGBoost training (Commuter & Premium segments)
│   ├── app.py              # FastAPI backend
│   └── requirements.txt
├── src/
│   ├── components/Navbar.tsx
│   └── pages/PricePredictorPage.tsx   # Main single-page UI
├── public/index.html
└── package.json
```

---

## ⚙️ Setup & Run

### Step 1 — Backend (Python)

```bash
cd ml_backend
python3 -m venv venv
source venv/bin/activate       # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

### Step 2 — Scrape Data

```bash
python scraper.py
# Creates: bike_data_YYYY-MM-DD.csv
```

### Step 3 — Train the Model

```bash
python train_model.py
# Creates: xgboost_bike_model_commuter.pkl
#          xgboost_bike_model_premium.pkl
#          expected_columns_commuter.json
#          expected_columns_premium.json
#          eval_metrics_commuter.json
#          eval_metrics_premium.json
```

### Step 4 — Start the API

```bash
uvicorn app:app --reload --port 8000
```

### Step 5 — Frontend (React)

```bash
# In the project root
npm install
npm start
# Opens at http://localhost:3000
```

---

## ML Details

| Item | Description |
|---|---|
| **Algorithm** | XGBoost Regressor (`reg:squarederror`) |
| **Features** | Brand, Age (from Year), Mileage, EngineCC, Condition, Location |
| **Segments** | Commuter (≤150cc) & Premium (>150cc) |
| **XAI** | SHAP Waterfall Plot |
| **Data Sources** | ikman.lk + riyasewana.com |

---

## API Endpoints

| Endpoint | Method | Description |
|---|---|---|
| `/predict` | POST | Price prediction + SHAP |
| `/metrics` | GET | Model evaluation metrics |
| `/form-options` | GET | Dropdown values |
| `/market-insights` | GET | Median prices by city |
