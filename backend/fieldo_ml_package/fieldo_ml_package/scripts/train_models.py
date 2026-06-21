"""
FieldOS AI — ML Model Trainer v2.0
Trains 4 production-grade models on 550k TN agricultural records:
  1. Yield Predictor      — XGBoost Regressor
  2. Water Requirement    — LightGBM Regressor
  3. Pest Risk            — XGBoost Classifier + Regressor
  4. Price Predictor      — LightGBM Regressor

All models saved with scalers and feature lists to models/ml/
"""

import os, time, json, warnings
import numpy as np
import pandas as pd
import joblib

from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler, LabelEncoder
from sklearn.metrics import (
    r2_score, mean_absolute_error, mean_squared_error,
    accuracy_score, roc_auc_score, classification_report
)
from sklearn.pipeline import Pipeline
from sklearn.ensemble import RandomForestRegressor, GradientBoostingClassifier

import xgboost as xgb
import lightgbm as lgb

warnings.filterwarnings("ignore")

BASE   = os.path.dirname(__file__)
DATA   = os.path.join(BASE, "../data/tn_agri_dataset.parquet")
OUT    = os.path.join(BASE, "../models/ml")
os.makedirs(OUT, exist_ok=True)

print("=" * 65)
print("  FieldOS AI — ML Training Pipeline v2.0")
print("=" * 65)

t0 = time.time()

# ─── Load dataset ─────────────────────────────────────────────────────────────
print("\n[1/6] Loading dataset...")
df = pd.read_parquet(DATA)
print(f"  Loaded {len(df):,} rows × {len(df.columns)} cols")

# ─── Fix: normalize yield for multi-unit crops ─────────────────────────────────
# Coconut yield is in nuts/ha (15000), Sugarcane in t/ha (80), etc.
# For ML, we predict t/ha equivalents; coconut is already correct (scaled by HI)
# The issue was biomass calculation; clamp to realistic ranges per crop
YIELD_CAPS = {
    "Rice":10,"Wheat":8,"Maize":12,"Sugarcane":120,"Cotton":6,
    "Groundnut":5,"Pulses":4,"Sorghum":7,"Sunflower":5,"Vegetables":40,
    "Ragi":5,"Banana":80,"Turmeric":50,"Coconut":200,"Other":8
}

def clip_yield(row):
    cap = YIELD_CAPS.get(row["crop"], 10)
    return min(row["yield_t_ha"], cap)

print("  Normalizing yield targets per crop caps...")
df["yield_t_ha"] = df.apply(clip_yield, axis=1)
df["water_need_m3"] = df["water_need_m3"].clip(0, 50000)  # max 50,000 m³

print(f"  Yield: mean={df.yield_t_ha.mean():.2f} t/ha, max={df.yield_t_ha.max():.2f}")
print(f"  Water: mean={df.water_need_m3.mean():.0f} m³, max={df.water_need_m3.max():.0f}")

# ─── Feature sets ─────────────────────────────────────────────────────────────
FEATURES_COMMON = [
    "crop_id","soil_id","season_id","irr_id","stage_id","district_id","year",
    "area_ha","water_mm_base","duration_days","kc_mid","drought_tolerance",
    "soil_fc","soil_wp","soil_infiltration","soil_depletion","soil_drainage_score",
    "soil_salinity_risk","soil_yield_factor","TAW_mm","RAW_mm","root_depth_m",
    "well_level_m","well_diameter_m","well_volume_m3","irr_efficiency",
    "temp_mean","rainfall_mm","humidity_pct","wind_kmh","eto_mm_day",
    "days_elapsed","days_remaining","progress_pct","eta_ratio","soil_moisture_index",
    "N_available_kg_ha","intercrop_flag","organic_input_flag","prev_legume_crop",
    "budget_utilisation",
]

FEATURES_YIELD = FEATURES_COMMON + ["water_productivity_kg_m3"]
FEATURES_WATER = FEATURES_COMMON
FEATURES_PEST  = FEATURES_COMMON + ["water_need_m3","yield_t_ha"]
FEATURES_PRICE = FEATURES_COMMON + ["yield_t_ha","water_need_m3","pest_risk_pct"]

# ─── Helper: evaluate regression ──────────────────────────────────────────────
def eval_reg(model, X_test, y_test, name):
    y_pred = model.predict(X_test)
    r2     = r2_score(y_test, y_pred)
    mae    = mean_absolute_error(y_test, y_pred)
    rmse   = np.sqrt(mean_squared_error(y_test, y_pred))
    print(f"  [{name}] R²={r2:.4f}  MAE={mae:.4f}  RMSE={rmse:.4f}")
    return {"r2": round(r2,4), "mae": round(float(mae),4), "rmse": round(float(rmse),4)}

def eval_clf(model, X_test, y_test, name):
    y_pred = model.predict(X_test)
    y_prob = model.predict_proba(X_test)[:,1] if hasattr(model,"predict_proba") else y_pred
    acc    = accuracy_score(y_test, y_pred)
    auc    = roc_auc_score(y_test, y_prob)
    print(f"  [{name}] Acc={acc:.4f}  AUC={auc:.4f}")
    return {"accuracy": round(acc,4), "auc": round(auc,4)}

# ─── Save helper ──────────────────────────────────────────────────────────────
def save_artifact(obj, filename):
    path = os.path.join(OUT, filename)
    joblib.dump(obj, path, compress=3)
    size = os.path.getsize(path) / 1e6
    print(f"  Saved → {filename} ({size:.1f} MB)")

# ─── MODEL 1: YIELD PREDICTOR ────────────────────────────────────────────────
print("\n[2/6] Training YIELD PREDICTOR (XGBoost)...")

feat = [f for f in FEATURES_YIELD if f in df.columns]
X = df[feat].values
y = df["yield_t_ha"].values

X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.10, random_state=42)
scaler_yield = StandardScaler()
X_train_s = scaler_yield.fit_transform(X_train)
X_test_s  = scaler_yield.transform(X_test)

model_yield = xgb.XGBRegressor(
    n_estimators=600,
    max_depth=8,
    learning_rate=0.05,
    subsample=0.80,
    colsample_bytree=0.80,
    min_child_weight=5,
    reg_alpha=0.1,
    reg_lambda=1.0,
    n_jobs=-1,
    tree_method="hist",
    random_state=42,
    verbosity=0,
)
model_yield.fit(
    X_train_s, y_train,
    eval_set=[(X_test_s, y_test)],
    verbose=False,
)
metrics_yield = eval_reg(model_yield, X_test_s, y_test, "Yield XGBoost")

# Feature importance
fi_yield = dict(sorted(zip(feat, model_yield.feature_importances_), key=lambda x: -x[1])[:15])
print(f"  Top features: {list(fi_yield.keys())[:5]}")

save_artifact(model_yield, "yield_model.pkl")
save_artifact(scaler_yield, "yield_scaler.pkl")

# ─── MODEL 2: WATER REQUIREMENT ──────────────────────────────────────────────
print("\n[3/6] Training WATER REQUIREMENT MODEL (LightGBM)...")

feat = [f for f in FEATURES_WATER if f in df.columns]
X = df[feat].values
y = df["water_need_m3"].values

X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.10, random_state=42)
scaler_water = StandardScaler()
X_train_s = scaler_water.fit_transform(X_train)
X_test_s  = scaler_water.transform(X_test)

model_water = lgb.LGBMRegressor(
    n_estimators=600,
    max_depth=8,
    learning_rate=0.05,
    subsample=0.80,
    colsample_bytree=0.80,
    min_child_samples=20,
    reg_alpha=0.1,
    reg_lambda=1.0,
    n_jobs=-1,
    random_state=42,
    verbose=-1,
)
model_water.fit(
    X_train_s, y_train,
    eval_set=[(X_test_s, y_test)],
    callbacks=[lgb.early_stopping(50, verbose=False), lgb.log_evaluation(False)],
)
metrics_water = eval_reg(model_water, X_test_s, y_test, "Water LightGBM")

save_artifact(model_water, "water_model.pkl")
save_artifact(scaler_water, "water_scaler.pkl")

# ─── MODEL 3a: PEST RISK REGRESSOR (% score) ─────────────────────────────────
print("\n[4a/6] Training PEST RISK REGRESSOR (XGBoost)...")

feat = [f for f in FEATURES_PEST if f in df.columns]
X = df[feat].values
y_reg = df["pest_risk_pct"].values
y_clf = df["pest_high_risk"].values

X_train, X_test, y_reg_train, y_reg_test, y_clf_train, y_clf_test = train_test_split(
    X, y_reg, y_clf, test_size=0.10, random_state=42
)
scaler_pest = StandardScaler()
X_train_s = scaler_pest.fit_transform(X_train)
X_test_s  = scaler_pest.transform(X_test)

model_pest_reg = xgb.XGBRegressor(
    n_estimators=500,
    max_depth=7,
    learning_rate=0.06,
    subsample=0.80,
    colsample_bytree=0.75,
    n_jobs=-1,
    tree_method="hist",
    random_state=42,
    verbosity=0,
)
model_pest_reg.fit(X_train_s, y_reg_train, eval_set=[(X_test_s, y_reg_test)], verbose=False)
metrics_pest_reg = eval_reg(model_pest_reg, X_test_s, y_reg_test, "Pest% XGBoost")

# ─── MODEL 3b: PEST HIGH-RISK CLASSIFIER ────────────────────────────────────
print("\n[4b/6] Training PEST HIGH-RISK CLASSIFIER (XGBoost)...")

model_pest_clf = xgb.XGBClassifier(
    n_estimators=500,
    max_depth=7,
    learning_rate=0.06,
    subsample=0.80,
    colsample_bytree=0.75,
    scale_pos_weight=1.2,
    n_jobs=-1,
    tree_method="hist",
    random_state=42,
    verbosity=0,
    eval_metric="auc",
)
model_pest_clf.fit(X_train_s, y_clf_train, eval_set=[(X_test_s, y_clf_test)], verbose=False)
metrics_pest_clf = eval_clf(model_pest_clf, X_test_s, y_clf_test, "PestHighRisk XGBoost")

save_artifact(model_pest_reg, "pest_risk_regressor.pkl")
save_artifact(model_pest_clf, "pest_risk_classifier.pkl")
save_artifact(scaler_pest,    "pest_scaler.pkl")

# ─── MODEL 4: PRICE PREDICTOR ────────────────────────────────────────────────
print("\n[5/6] Training PRICE PREDICTOR (LightGBM)...")

feat = [f for f in FEATURES_PRICE if f in df.columns]
X = df[feat].values
y = df["price_inr_quintal"].values

X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.10, random_state=42)
scaler_price = StandardScaler()
X_train_s = scaler_price.fit_transform(X_train)
X_test_s  = scaler_price.transform(X_test)

model_price = lgb.LGBMRegressor(
    n_estimators=600,
    max_depth=8,
    learning_rate=0.05,
    subsample=0.80,
    colsample_bytree=0.80,
    min_child_samples=20,
    n_jobs=-1,
    random_state=42,
    verbose=-1,
)
model_price.fit(
    X_train_s, y_train,
    eval_set=[(X_test_s, y_test)],
    callbacks=[lgb.early_stopping(50, verbose=False), lgb.log_evaluation(False)],
)
metrics_price = eval_reg(model_price, X_test_s, y_test, "Price LightGBM")

save_artifact(model_price,  "price_model.pkl")
save_artifact(scaler_price, "price_scaler.pkl")

# ─── Save feature lists & metadata ───────────────────────────────────────────
print("\n[6/6] Saving metadata & feature lists...")

FEATURES_PEST_FINAL  = [f for f in FEATURES_PEST  if f in df.columns]
FEATURES_PRICE_FINAL = [f for f in FEATURES_PRICE if f in df.columns]
FEATURES_YIELD_FINAL = [f for f in FEATURES_YIELD if f in df.columns]
FEATURES_WATER_FINAL = [f for f in FEATURES_WATER if f in df.columns]

metadata = {
    "training_rows": int(len(df)),
    "training_date": time.strftime("%Y-%m-%d %H:%M:%S"),
    "trained_on":    "TN Agricultural Dataset v2.0 — 550k synthetic records",

    "yield_model": {
        "type": "XGBoostRegressor",
        "features": FEATURES_YIELD_FINAL,
        "n_features": len(FEATURES_YIELD_FINAL),
        "metrics": metrics_yield,
        "target": "yield_t_ha",
        "scaler": "yield_scaler.pkl",
    },
    "water_model": {
        "type": "LightGBMRegressor",
        "features": FEATURES_WATER_FINAL,
        "n_features": len(FEATURES_WATER_FINAL),
        "metrics": metrics_water,
        "target": "water_need_m3",
        "scaler": "water_scaler.pkl",
    },
    "pest_risk_model": {
        "type": "XGBoost Regressor + Classifier",
        "features": FEATURES_PEST_FINAL,
        "n_features": len(FEATURES_PEST_FINAL),
        "metrics_reg": metrics_pest_reg,
        "metrics_clf": metrics_pest_clf,
        "target_reg": "pest_risk_pct",
        "target_clf": "pest_high_risk",
        "scaler": "pest_scaler.pkl",
    },
    "price_model": {
        "type": "LightGBMRegressor",
        "features": FEATURES_PRICE_FINAL,
        "n_features": len(FEATURES_PRICE_FINAL),
        "metrics": metrics_price,
        "target": "price_inr_quintal",
        "scaler": "price_scaler.pkl",
    },

    "encodings": {
        "crops":    ["Rice","Wheat","Maize","Sugarcane","Cotton","Groundnut","Pulses","Sorghum","Sunflower","Vegetables","Ragi","Banana","Turmeric","Coconut","Other"],
        "soils":    ["Sandy","Sandy Loam","Loam","Clay Loam","Clay","Silty Loam","Black Cotton","Red Laterite"],
        "seasons":  ["Kharif","Rabi","Zaid","Annual"],
        "irr":      ["Drip","Sprinkler","Furrow","Flood"],
        "stages":   ["Sowing","Germination","Vegetative","Flowering","Grain Fill","Maturity","Harvest"],
        "districts":["Coimbatore","Erode","Salem","Trichy","Thanjavur","Madurai","Vellore","Tirunelveli","Chennai","Ooty","Dindigul","Karur","Namakkal","Nilgiris","Pudukkottai"],
    },
    "yield_caps": {
        "Rice":10,"Wheat":8,"Maize":12,"Sugarcane":120,"Cotton":6,
        "Groundnut":5,"Pulses":4,"Sorghum":7,"Sunflower":5,"Vegetables":40,
        "Ragi":5,"Banana":80,"Turmeric":50,"Coconut":200,"Other":8
    }
}

meta_path = os.path.join(OUT, "model_metadata.json")
with open(meta_path, "w") as f:
    json.dump(metadata, f, indent=2)
print(f"  Metadata → {meta_path}")

# ─── Summary ──────────────────────────────────────────────────────────────────
total = time.time() - t0
print(f"\n{'='*65}")
print(f"  ✅ All 4 models trained in {total:.1f}s")
print(f"  📁 Output: {OUT}")
print(f"  Yield    R²: {metrics_yield['r2']}")
print(f"  Water    R²: {metrics_water['r2']}")
print(f"  Pest%    R²: {metrics_pest_reg['r2']}")
print(f"  PestClf AUC: {metrics_pest_clf['auc']}")
print(f"  Price    R²: {metrics_price['r2']}")
print(f"{'='*65}")
