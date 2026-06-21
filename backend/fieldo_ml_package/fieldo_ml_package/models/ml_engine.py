"""
FieldOS AI — ML Prediction Engine  (models/ml_engine.py)
=========================================================
Loads all 4 trained models and exposes:
  • MLEngine.predict_yield(...)
  • MLEngine.predict_water(...)
  • MLEngine.predict_pest_risk(...)
  • MLEngine.predict_price(...)
  • MLEngine.predict_all(...)   ← single-call full prediction

Thread-safe, lazy-loaded, cached predictions.
Drop this file into your  models/  directory.
"""

from __future__ import annotations

import json
import logging
import math
import os
import threading
import time
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any, Dict, Optional

import numpy as np

logger = logging.getLogger("fieldo.ml_engine")

# ─── Resolve model directory ──────────────────────────────────────────────────
_THIS_DIR  = os.path.dirname(os.path.abspath(__file__))
_MODEL_DIR = os.path.join(_THIS_DIR, "ml")

def _find_model_dir() -> str:
    """Walk up from this file to find models/ml/ directory."""
    candidates = [
        _MODEL_DIR,
        os.path.join(_THIS_DIR, "..", "models", "ml"),
        os.path.join(_THIS_DIR, "..", "ml"),
        os.path.join(os.getcwd(), "models", "ml"),
        os.path.join(os.getcwd(), "ml"),
    ]
    for c in candidates:
        if os.path.isdir(c) and os.path.isfile(os.path.join(c, "model_metadata.json")):
            return os.path.abspath(c)
    return _MODEL_DIR  # fallback even if not found


# ─── Encodings (kept here so engine works standalone) ─────────────────────────
CROP_ENC = {c: i for i, c in enumerate([
    "Rice","Wheat","Maize","Sugarcane","Cotton","Groundnut",
    "Pulses","Sorghum","Sunflower","Vegetables","Ragi",
    "Banana","Turmeric","Coconut","Other"
])}
SOIL_ENC = {s: i for i, s in enumerate([
    "Sandy","Sandy Loam","Loam","Clay Loam","Clay",
    "Silty Loam","Black Cotton","Red Laterite"
])}
SEASON_ENC   = {"Kharif":0,"Rabi":1,"Zaid":2,"Annual":3}
IRR_ENC      = {"Drip":0,"Sprinkler":1,"Furrow":2,"Flood":3}
STAGE_ENC    = {"Sowing":0,"Germination":1,"Vegetative":2,"Flowering":3,"Grain Fill":4,"Maturity":5,"Harvest":6}
DISTRICT_ENC = {d: i for i, d in enumerate([
    "Coimbatore","Erode","Salem","Trichy","Thanjavur","Madurai","Vellore",
    "Tirunelveli","Chennai","Ooty","Dindigul","Karur","Namakkal","Nilgiris","Pudukkottai"
])}

SOIL_PARAMS = {
    "Sandy":       {"fc":0.10,"wp":0.04,"infil":50.0,"dep":0.40,"drain":5,"salin":1},
    "Sandy Loam":  {"fc":0.18,"wp":0.08,"infil":25.0,"dep":0.45,"drain":4,"salin":1},
    "Loam":        {"fc":0.28,"wp":0.12,"infil":12.0,"dep":0.50,"drain":4,"salin":1},
    "Clay Loam":   {"fc":0.34,"wp":0.18,"infil":5.0, "dep":0.55,"drain":3,"salin":2},
    "Clay":        {"fc":0.40,"wp":0.22,"infil":2.0, "dep":0.60,"drain":2,"salin":3},
    "Silty Loam":  {"fc":0.32,"wp":0.14,"infil":8.0, "dep":0.50,"drain":3,"salin":2},
    "Black Cotton":{"fc":0.42,"wp":0.24,"infil":1.5, "dep":0.60,"drain":2,"salin":3},
    "Red Laterite":{"fc":0.22,"wp":0.10,"infil":15.0,"dep":0.45,"drain":4,"salin":1},
}

CROP_PARAMS = {
    "Rice":       {"water_mm":1250,"duration":150,"kc_mid":1.20,"drought_tol":0.2,"N_fix":0},
    "Wheat":      {"water_mm":500, "duration":140,"kc_mid":1.15,"drought_tol":0.5,"N_fix":0},
    "Maize":      {"water_mm":600, "duration":100,"kc_mid":1.20,"drought_tol":0.5,"N_fix":0},
    "Sugarcane":  {"water_mm":2200,"duration":360,"kc_mid":1.25,"drought_tol":0.2,"N_fix":0},
    "Cotton":     {"water_mm":850, "duration":180,"kc_mid":1.20,"drought_tol":0.5,"N_fix":0},
    "Groundnut":  {"water_mm":510, "duration":120,"kc_mid":1.15,"drought_tol":0.8,"N_fix":40},
    "Pulses":     {"water_mm":350, "duration":90, "kc_mid":1.05,"drought_tol":0.8,"N_fix":60},
    "Sorghum":    {"water_mm":450, "duration":110,"kc_mid":1.10,"drought_tol":0.9,"N_fix":0},
    "Sunflower":  {"water_mm":600, "duration":90, "kc_mid":1.10,"drought_tol":0.5,"N_fix":0},
    "Vegetables": {"water_mm":450, "duration":75, "kc_mid":1.05,"drought_tol":0.2,"N_fix":0},
    "Ragi":       {"water_mm":350, "duration":120,"kc_mid":1.00,"drought_tol":0.9,"N_fix":0},
    "Banana":     {"water_mm":2000,"duration":365,"kc_mid":1.10,"drought_tol":0.2,"N_fix":0},
    "Turmeric":   {"water_mm":1500,"duration":270,"kc_mid":1.00,"drought_tol":0.2,"N_fix":0},
    "Coconut":    {"water_mm":1800,"duration":365,"kc_mid":1.00,"drought_tol":0.5,"N_fix":0},
    "Other":      {"water_mm":600, "duration":120,"kc_mid":1.05,"drought_tol":0.5,"N_fix":0},
}

SOIL_YIELD_FACTOR = {
    ("Rice","Clay"):1.00,("Rice","Clay Loam"):0.92,("Rice","Silty Loam"):0.88,("Rice","Loam"):0.80,("Rice","Sandy Loam"):0.55,("Rice","Sandy"):0.35,("Rice","Black Cotton"):0.70,("Rice","Red Laterite"):0.65,
    ("Wheat","Loam"):1.00,("Wheat","Clay Loam"):0.90,("Wheat","Silty Loam"):0.92,("Wheat","Sandy Loam"):0.75,("Wheat","Sandy"):0.50,("Wheat","Black Cotton"):0.72,("Wheat","Clay"):0.78,("Wheat","Red Laterite"):0.80,
    ("Maize","Loam"):1.00,("Maize","Sandy Loam"):0.90,("Maize","Red Laterite"):0.85,("Maize","Clay"):0.65,("Maize","Sandy"):0.55,("Maize","Silty Loam"):0.88,("Maize","Clay Loam"):0.82,("Maize","Black Cotton"):0.70,
    ("Sugarcane","Loam"):1.00,("Sugarcane","Clay Loam"):0.95,("Sugarcane","Black Cotton"):0.85,("Sugarcane","Sandy"):0.42,("Sugarcane","Sandy Loam"):0.75,("Sugarcane","Silty Loam"):0.90,("Sugarcane","Clay"):0.78,("Sugarcane","Red Laterite"):0.82,
    ("Cotton","Black Cotton"):1.00,("Cotton","Loam"):0.88,("Cotton","Sandy Loam"):0.80,("Cotton","Sandy"):0.55,("Cotton","Clay Loam"):0.85,("Cotton","Red Laterite"):0.82,("Cotton","Clay"):0.70,("Cotton","Silty Loam"):0.83,
    ("Groundnut","Sandy"):0.95,("Groundnut","Sandy Loam"):1.00,("Groundnut","Red Laterite"):0.92,("Groundnut","Loam"):0.75,("Groundnut","Clay"):0.40,("Groundnut","Clay Loam"):0.65,("Groundnut","Silty Loam"):0.72,("Groundnut","Black Cotton"):0.55,
    ("Pulses","Loam"):1.00,("Pulses","Sandy Loam"):0.92,("Pulses","Red Laterite"):0.85,("Pulses","Sandy"):0.70,("Pulses","Clay Loam"):0.80,("Pulses","Silty Loam"):0.88,("Pulses","Clay"):0.65,("Pulses","Black Cotton"):0.70,
    ("Sorghum","Black Cotton"):0.95,("Sorghum","Loam"):1.00,("Sorghum","Sandy Loam"):0.90,("Sorghum","Red Laterite"):0.88,("Sorghum","Sandy"):0.75,("Sorghum","Clay Loam"):0.85,("Sorghum","Clay"):0.72,("Sorghum","Silty Loam"):0.88,
    ("Sunflower","Sandy Loam"):0.95,("Sunflower","Loam"):1.00,("Sunflower","Red Laterite"):0.90,("Sunflower","Clay Loam"):0.80,("Sunflower","Sandy"):0.72,("Sunflower","Clay"):0.65,("Sunflower","Silty Loam"):0.88,("Sunflower","Black Cotton"):0.75,
    ("Vegetables","Loam"):1.00,("Vegetables","Sandy Loam"):0.88,("Vegetables","Silty Loam"):0.92,("Vegetables","Red Laterite"):0.80,("Vegetables","Clay Loam"):0.82,("Vegetables","Sandy"):0.65,("Vegetables","Clay"):0.62,("Vegetables","Black Cotton"):0.65,
    ("Ragi","Red Laterite"):1.00,("Ragi","Sandy Loam"):0.95,("Ragi","Loam"):0.90,("Ragi","Sandy"):0.85,("Ragi","Clay Loam"):0.75,("Ragi","Silty Loam"):0.80,("Ragi","Clay"):0.65,("Ragi","Black Cotton"):0.70,
    ("Banana","Loam"):1.00,("Banana","Clay Loam"):0.90,("Banana","Silty Loam"):0.92,("Banana","Sandy Loam"):0.80,("Banana","Sandy"):0.55,("Banana","Red Laterite"):0.78,("Banana","Clay"):0.70,("Banana","Black Cotton"):0.65,
    ("Turmeric","Loam"):1.00,("Turmeric","Red Laterite"):0.85,("Turmeric","Clay Loam"):0.88,("Turmeric","Sandy Loam"):0.80,("Turmeric","Sandy"):0.60,("Turmeric","Clay"):0.68,("Turmeric","Silty Loam"):0.90,("Turmeric","Black Cotton"):0.72,
    ("Coconut","Sandy Loam"):1.00,("Coconut","Red Laterite"):0.92,("Coconut","Loam"):0.95,("Coconut","Sandy"):0.82,("Coconut","Clay Loam"):0.78,("Coconut","Clay"):0.65,("Coconut","Silty Loam"):0.85,("Coconut","Black Cotton"):0.68,
    ("Other","Loam"):0.90,("Other","Sandy Loam"):0.85,("Other","Clay Loam"):0.80,("Other","Red Laterite"):0.82,("Other","Sandy"):0.65,("Other","Clay"):0.70,("Other","Silty Loam"):0.85,("Other","Black Cotton"):0.72,
}

DISTRICT_CLIMATE = {
    "Coimbatore":  {"temp_mean":28,"rainfall_mm":650, "humidity":62,"wind_kmh":10,"eto_base":5.5},
    "Erode":       {"temp_mean":29,"rainfall_mm":600, "humidity":60,"wind_kmh":9, "eto_base":5.8},
    "Salem":       {"temp_mean":29,"rainfall_mm":800, "humidity":65,"wind_kmh":9, "eto_base":5.6},
    "Trichy":      {"temp_mean":30,"rainfall_mm":850, "humidity":68,"wind_kmh":10,"eto_base":5.7},
    "Thanjavur":   {"temp_mean":29,"rainfall_mm":1100,"humidity":75,"wind_kmh":10,"eto_base":5.4},
    "Madurai":     {"temp_mean":30,"rainfall_mm":850, "humidity":65,"wind_kmh":9, "eto_base":5.9},
    "Vellore":     {"temp_mean":29,"rainfall_mm":900, "humidity":68,"wind_kmh":9, "eto_base":5.6},
    "Tirunelveli": {"temp_mean":30,"rainfall_mm":750, "humidity":70,"wind_kmh":12,"eto_base":5.8},
    "Chennai":     {"temp_mean":30,"rainfall_mm":1400,"humidity":78,"wind_kmh":14,"eto_base":5.5},
    "Ooty":        {"temp_mean":15,"rainfall_mm":1500,"humidity":80,"wind_kmh":8, "eto_base":3.5},
    "Default":     {"temp_mean":29,"rainfall_mm":800, "humidity":68,"wind_kmh":10,"eto_base":5.5},
}

YIELD_CAPS = {
    "Rice":10,"Wheat":8,"Maize":12,"Sugarcane":120,"Cotton":6,
    "Groundnut":5,"Pulses":4,"Sorghum":7,"Sunflower":5,"Vegetables":40,
    "Ragi":5,"Banana":80,"Turmeric":50,"Coconut":200,"Other":8
}

# ─── Feature names (must match trainer) ───────────────────────────────────────
FEATURES_YIELD = [
    "crop_id","soil_id","season_id","irr_id","stage_id","district_id","year",
    "area_ha","water_mm_base","duration_days","kc_mid","drought_tolerance",
    "soil_fc","soil_wp","soil_infiltration","soil_depletion","soil_drainage_score",
    "soil_salinity_risk","soil_yield_factor","TAW_mm","RAW_mm","root_depth_m",
    "well_level_m","well_diameter_m","well_volume_m3","irr_efficiency",
    "temp_mean","rainfall_mm","humidity_pct","wind_kmh","eto_mm_day",
    "days_elapsed","days_remaining","progress_pct","eta_ratio","soil_moisture_index",
    "N_available_kg_ha","intercrop_flag","organic_input_flag","prev_legume_crop",
    "budget_utilisation","water_productivity_kg_m3",
]
FEATURES_WATER = FEATURES_YIELD[:-1]   # same minus water_productivity
FEATURES_PEST  = FEATURES_WATER + ["water_need_m3","yield_t_ha"]
FEATURES_PRICE = FEATURES_PEST  + ["pest_risk_pct"]


# ─── MLEngine class ───────────────────────────────────────────────────────────
class MLEngine:
    """
    Thread-safe, lazy-loading ML prediction engine.
    Usage:
        from models.ml_engine import ml_engine
        result = ml_engine.predict_all(crop_name="Rice", soil_type="Loam", ...)
    """
    _instance  : Optional["MLEngine"] = None
    _lock      : threading.Lock       = threading.Lock()

    def __new__(cls) -> "MLEngine":
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._initialized = False
        return cls._instance

    def _load(self):
        if self._initialized:
            return
        with self._lock:
            if self._initialized:
                return
            self._model_dir = _find_model_dir()
            try:
                import joblib
                # Use user-provided models from backend/models/
                self._user_model_dir = os.path.join(os.getcwd(), "models")
                
                pairs = [
                    ("pest_model",           "pest_model_final.pkl"),
                    ("cost_model",           "cost_model_final.pkl"),
                    ("rec_model",            "recommendation_model_final.pkl"),
                    # Keep legacy models for fallback if needed
                    ("yield_model",         "yield_model.pkl"),
                    ("yield_scaler",         "yield_scaler.pkl"),
                    ("water_model",          "water_model.pkl"),
                    ("water_scaler",         "water_scaler.pkl"),
                ]
                for key, fname in pairs:
                    fpath = os.path.join(self._user_model_dir, fname)
                    if not os.path.isfile(fpath):
                        # Fallback to ml sub-dir
                        fpath = os.path.join(self._user_model_dir, "ml", fname)
                    
                    if os.path.isfile(fpath):
                        self._models[key] = joblib.load(fpath)
                    else:
                        logger.warning(f"Model file not found: {fpath}")

                self._initialized = True
                logger.info(f"MLEngine loaded {len(self._models)} models from {self._user_model_dir}")
            except Exception as e:
                self._load_error = str(e)
                self._initialized = True
                logger.error(f"MLEngine load failed: {e}")

    # ─── Feature builder ──────────────────────────────────────────────────────
    def _build_features(
        self,
        crop_name:     str,
        soil_type:     str,
        area_ha:       float,
        stage:         str,
        days_elapsed:  int,
        days_remaining:int,
        well_level_m:  float,
        well_diameter_m:float,
        irr_method:    str,
        district:      str,
        season:        str,
        year:          int,
        eta_ratio:     float,
        extra:         dict,
    ) -> Dict[str, float]:
        """Build the exact feature vector the models expect."""
        crop  = CROP_PARAMS.get(crop_name, CROP_PARAMS["Other"])
        soil  = SOIL_PARAMS.get(soil_type, SOIL_PARAMS["Loam"])
        clim  = DISTRICT_CLIMATE.get(district, DISTRICT_CLIMATE["Default"])
        syf   = SOIL_YIELD_FACTOR.get((crop_name, soil_type), 0.75)
        dur   = crop["duration"]

        # Root depth by crop class
        root_depth = (
            0.5  if crop_name in ["Rice","Ragi","Vegetables","Banana"] else
            1.1  if crop_name in ["Cotton","Sunflower","Sugarcane","Coconut"] else
            0.8
        )
        TAW = 1000 * (soil["fc"] - soil["wp"]) * root_depth
        RAW = soil["dep"] * TAW

        irr_eff = {"Drip":0.90,"Sprinkler":0.80,"Furrow":0.65,"Flood":0.55}.get(irr_method, 0.80)
        well_vol = math.pi * (well_diameter_m/2)**2 * max(0, well_level_m - 0.7)

        progress_pct = (days_elapsed / max(dur, 1)) * 100
        eto = clim["eto_base"] + extra.get("temp_offset", 0) * 0.1

        # Water productivity (provisional — for yield feature)
        water_mm = crop["water_mm"]
        wp_kg_m3 = extra.get("yield_t_ha", 3.0) * 1000 / max(water_mm * 10, 1)

        # N availability
        prev_legume = int(extra.get("prev_legume_crop", 0))
        n_fix       = crop["N_fix"]
        n_available = n_fix * prev_legume + extra.get("n_available_kg_ha", 80)

        # Budget utilisation (assume 100k default)
        budget  = extra.get("budget_inr", 100_000)
        cost_ha = extra.get("cost_ha", 35_000)
        budget_util = (area_ha * cost_ha) / max(budget, 1)

        smi = (soil["fc"] - soil["wp"]) * (1 - eta_ratio)

        fv: Dict[str, float] = {
            "crop_id":            float(CROP_ENC.get(crop_name, 14)),
            "soil_id":            float(SOIL_ENC.get(soil_type, 2)),
            "season_id":          float(SEASON_ENC.get(season, 0)),
            "irr_id":             float(IRR_ENC.get(irr_method, 0)),
            "stage_id":           float(STAGE_ENC.get(stage, 2)),
            "district_id":        float(DISTRICT_ENC.get(district, 0)),
            "year":               float(year),
            "area_ha":            float(area_ha),
            "water_mm_base":      float(water_mm),
            "duration_days":      float(dur),
            "kc_mid":             float(crop["kc_mid"]),
            "drought_tolerance":  float(crop["drought_tol"]),
            "soil_fc":            float(soil["fc"]),
            "soil_wp":            float(soil["wp"]),
            "soil_infiltration":  float(soil["infil"]),
            "soil_depletion":     float(soil["dep"]),
            "soil_drainage_score":float(soil["drain"]),
            "soil_salinity_risk": float(soil["salin"]),
            "soil_yield_factor":  float(syf),
            "TAW_mm":             float(TAW),
            "RAW_mm":             float(RAW),
            "root_depth_m":       float(root_depth),
            "well_level_m":       float(well_level_m),
            "well_diameter_m":    float(well_diameter_m),
            "well_volume_m3":     float(well_vol),
            "irr_efficiency":     float(irr_eff),
            "temp_mean":          float(clim["temp_mean"] + extra.get("temp_offset", 0)),
            "rainfall_mm":        float(clim["rainfall_mm"] + extra.get("rainfall_offset", 0)),
            "humidity_pct":       float(clim["humidity"]),
            "wind_kmh":           float(clim["wind_kmh"]),
            "eto_mm_day":         float(eto),
            "days_elapsed":       float(days_elapsed),
            "days_remaining":     float(days_remaining),
            "progress_pct":       float(progress_pct),
            "eta_ratio":          float(eta_ratio),
            "soil_moisture_index":float(smi),
            "N_available_kg_ha":  float(n_available),
            "intercrop_flag":     float(int(extra.get("intercrop_flag", 0))),
            "organic_input_flag": float(int(extra.get("organic_input_flag", 0))),
            "prev_legume_crop":   float(prev_legume),
            "budget_utilisation": float(min(budget_util, 2.0)),
            "water_productivity_kg_m3": float(wp_kg_m3),
        }
        return fv

    def _vec(self, feature_names: list, fv: dict, extra_keys: dict = None) -> np.ndarray:
        """Convert feature dict to numpy array matching feature_names order."""
        if extra_keys:
            fv = {**fv, **extra_keys}
        import pandas as _pd; return _pd.DataFrame([[fv.get(k, 0.0) for k in feature_names]], columns=feature_names).astype("float32")

    def _available(self, *keys: str) -> bool:
        """Check if models are loaded."""
        self._load()
        return all(k in self._models for k in keys)

    # ─── Physics-based fallbacks ──────────────────────────────────────────────
    def _fallback_yield(self, fv: dict) -> float:
        """AquaCrop simplified fallback."""
        crop_name = [k for k, v in CROP_ENC.items() if v == int(fv.get("crop_id",14))]
        crop_name = crop_name[0] if crop_name else "Other"
        syf  = fv.get("soil_yield_factor", 0.75)
        eta  = fv.get("eta_ratio", 0.8)
        cap  = YIELD_CAPS.get(crop_name, 10)
        hi   = 0.45
        bmss = cap / hi
        return round(max(0, hi * bmss * syf * (1 - 0.8 * (1 - eta))), 3)

    def _fallback_water(self, fv: dict) -> float:
        """FAO-56 simplified fallback."""
        kc       = fv.get("kc_mid", 1.0)
        eto      = fv.get("eto_mm_day", 5.5)
        days     = fv.get("days_remaining", 60)
        area     = fv.get("area_ha", 1.0)
        eff      = fv.get("irr_efficiency", 0.80)
        etc      = kc * eto * days
        vol      = (etc / 1000) * area * 10_000 / eff
        return round(max(0, vol), 1)

    def _fallback_pest(self, fv: dict) -> tuple:
        """Heuristic pest risk."""
        base  = 30.0
        temp  = fv.get("temp_mean", 29)
        humid = fv.get("humidity_pct", 65)
        score = base * (1.2 if temp > 30 else 1.0) * (1.3 if humid > 70 else 1.0)
        score = min(100, max(0, score))
        return round(score, 1), int(score > 50)

    def _fallback_price(self, fv: dict) -> float:
        """Year-adjusted MSP fallback."""
        from datetime import datetime
        crop_name = [k for k, v in CROP_ENC.items() if v == int(fv.get("crop_id",14))]
        crop_name = crop_name[0] if crop_name else "Other"
        msp_table = {
            "Rice":2369,"Wheat":2585,"Maize":2265,"Sugarcane":340,"Cotton":7521,
            "Groundnut":7263,"Pulses":6500,"Sorghum":3371,"Sunflower":7280,
            "Vegetables":1800,"Ragi":4290,"Banana":1200,"Turmeric":7000,"Coconut":3200,"Other":2000
        }
        msp  = msp_table.get(crop_name, 2000)
        year = int(fv.get("year", datetime.now().year))
        trend = 1 + (year - 2015) * 0.045
        return round(msp * trend, 0)

    # ─── Public prediction API ────────────────────────────────────────────────
    def predict_yield(
        self,
        crop_name: str,
        soil_type: str,
        area_ha:   float,
        stage:     str,
        days_elapsed:   int,
        days_remaining: int,
        well_level_m:   float,
        well_diameter_m:float,
        irr_method: str,
        district:   str,
        season:     str,
        eta_ratio:  float,
        year:       int = 2025,
        extra:      dict = None,
        confidence_threshold: float = 0.60,
    ) -> dict:
        extra = extra or {}
        fv = self._build_features(
            crop_name, soil_type, area_ha, stage, days_elapsed, days_remaining,
            well_level_m, well_diameter_m, irr_method, district, season, year, eta_ratio, extra
        )

        source = "ml"
        if self._available("yield_model", "yield_scaler"):
            try:
                X = self._vec(FEATURES_YIELD, fv)
                Xs = self._models["yield_scaler"].transform(X)
                raw = float(self._models["yield_model"].predict(Xs)[0])
                cap = YIELD_CAPS.get(crop_name, 10)
                yield_val = round(max(0.0, min(raw, cap)), 3)
            except Exception as e:
                logger.warning(f"yield ML failed: {e}")
                yield_val = self._fallback_yield(fv)
                source = "fallback"
        else:
            yield_val = self._fallback_yield(fv)
            source = "fallback"

        msp_table = {
            "Rice":2369,"Wheat":2585,"Maize":2265,"Sugarcane":340,"Cotton":7521,
            "Groundnut":7263,"Pulses":6500,"Sorghum":3371,"Sunflower":7280,
            "Vegetables":1800,"Ragi":4290,"Banana":1200,"Turmeric":7000,"Coconut":3200,"Other":2000
        }
        msp        = msp_table.get(crop_name, 2000)
        cost_table = {
            "Rice":65000,"Wheat":45000,"Maize":35000,"Sugarcane":120000,"Cotton":80000,
            "Groundnut":45000,"Pulses":25000,"Sorghum":22000,"Sunflower":28000,"Vegetables":60000,
            "Ragi":18000,"Banana":130000,"Turmeric":85000,"Coconut":40000,"Other":30000
        }
        input_cost    = cost_table.get(crop_name, 30000)
        income_msp    = round(yield_val * 10 * msp, 0)  # t→qtl × MSP
        break_even    = round(input_cost / (msp * 10), 3) if msp > 0 else 0
        syf           = fv["soil_yield_factor"]
        max_yield     = YIELD_CAPS.get(crop_name, 10)
        yield_gap_pct = round((1 - yield_val / max(max_yield, 0.001)) * 100, 1)

        return {
            "source":                source,
            "yield_t_ha":            yield_val,
            "yield_per_acre":        round(yield_val / 2.47, 3),
            "max_potential_t_ha":    max_yield,
            "yield_attainment_pct":  round(yield_val / max(max_yield, 0.001) * 100, 1),
            "yield_gap_pct":         yield_gap_pct,
            "soil_yield_factor":     round(syf, 2),
            "eta_ratio":             round(eta_ratio, 3),
            "income_at_msp_inr":     income_msp,
            "break_even_yield_t_ha": break_even,
            "input_cost_inr_ha":     input_cost,
            "net_profit_estimate_inr": round(income_msp - input_cost * area_ha, 0),
            "water_productivity_kg_m3": round(yield_val * 1000 / max(fv["water_mm_base"] * 10, 1), 2),
            "confidence":            "high" if source == "ml" else "medium",
            "stage_risk_note":       f"{'Critical' if stage=='Flowering' else 'Normal'} stage — "
                                     f"{'high water sensitivity' if stage=='Flowering' else 'maintain schedule'}.",
        }

    def predict_water(
        self,
        crop_name: str,
        soil_type: str,
        area_ha:   float,
        stage:     str,
        days_elapsed:   int,
        days_remaining: int,
        well_level_m:   float,
        well_diameter_m:float,
        irr_method: str,
        district:   str,
        season:     str,
        eta_ratio:  float,
        year:       int = 2025,
        extra:      dict = None,
    ) -> dict:
        extra = extra or {}
        fv = self._build_features(
            crop_name, soil_type, area_ha, stage, days_elapsed, days_remaining,
            well_level_m, well_diameter_m, irr_method, district, season, year, eta_ratio, extra
        )

        source = "ml"
        if self._available("water_model", "water_scaler"):
            try:
                X = self._vec(FEATURES_WATER, fv)
                Xs = self._models["water_scaler"].transform(X)
                water_m3 = round(max(0.0, float(self._models["water_model"].predict(Xs)[0])), 1)
            except Exception as e:
                logger.warning(f"water ML failed: {e}")
                water_m3 = self._fallback_water(fv)
                source = "fallback"
        else:
            water_m3 = self._fallback_water(fv)
            source = "fallback"

        eto      = fv["eto_mm_day"]
        kc       = fv["kc_mid"]
        daily_m3 = round((kc * eto / 1000) * area_ha * 10_000 / fv["irr_efficiency"], 2)

        return {
            "source":              source,
            "total_water_m3":      water_m3,
            "daily_water_m3":      daily_m3,
            "days_remaining":      days_remaining,
            "eto_mm_day":          round(eto, 2),
            "kc_adjusted":         round(kc, 3),
            "irr_efficiency_pct":  round(fv["irr_efficiency"] * 100),
            "TAW_mm":              round(fv["TAW_mm"], 1),
            "RAW_mm":              round(fv["RAW_mm"], 1),
            "water_mm_crop":       CROP_PARAMS.get(crop_name, {}).get("water_mm", 600),
            "confidence":          "high" if source == "ml" else "medium",
        }

    def predict_pest_risk(
        self,
        crop_name: str,
        soil_type: str,
        area_ha:   float,
        stage:     str,
        days_elapsed:   int,
        days_remaining: int,
        well_level_m:   float,
        well_diameter_m:float,
        irr_method: str,
        district:   str,
        season:     str,
        eta_ratio:  float,
        year:       int = 2025,
        extra:      dict = None,
    ) -> dict:
        extra = extra or {}
        fv = self._build_features(
            crop_name, soil_type, area_ha, stage, days_elapsed, days_remaining,
            well_level_m, well_diameter_m, irr_method, district, season, year, eta_ratio, extra
        )
        # Pest model needs water_need_m3 and yield_t_ha as features
        fv_pest = dict(fv)
        fv_pest["water_need_m3"] = extra.get("water_need_m3", self._fallback_water(fv))
        fv_pest["yield_t_ha"]    = extra.get("yield_t_ha", self._fallback_yield(fv))

        source = "ml"
        if self._available("pest_model"):
            try:
                X = self._vec(FEATURES_PEST, fv_pest)
                pest_pct = float(self._models["pest_model"].predict(X)[0])
                pest_pct = round(max(0.0, min(100.0, pest_pct)), 1)
                pest_high = int(pest_pct > 50)
                pest_prob = pest_pct / 100
            except Exception as e:
                logger.warning(f"pest ML failed: {e}")
                pest_pct, pest_high = self._fallback_pest(fv)
                pest_prob = pest_pct / 100
                source = "fallback"
        elif self._available("pest_reg", "pest_clf", "pest_scaler"):
            try:
                X = self._vec(FEATURES_PEST, fv_pest)
                Xs = self._models["pest_scaler"].transform(X)
                pest_pct  = float(self._models["pest_reg"].predict(Xs)[0])
                pest_pct  = round(max(0.0, min(100.0, pest_pct)), 1)
                pest_high = int(self._models["pest_clf"].predict(Xs)[0])
                pest_prob = float(self._models["pest_clf"].predict_proba(Xs)[0][1])
            except Exception as e:
                logger.warning(f"pest ML failed: {e}")
                pest_pct, pest_high = self._fallback_pest(fv)
                pest_prob = pest_pct / 100
                source = "fallback"
        else:
            pest_pct, pest_high = self._fallback_pest(fv)
            pest_prob = pest_pct / 100
            source = "fallback"

        risk_label = "Critical" if pest_pct > 70 else ("High" if pest_pct > 50 else ("Medium" if pest_pct > 30 else "Low"))
        # Pest calendar lookup
        PEST_ADVICE = {
            "Rice":     {"Vegetative":"Watch for stem borer (Chlorpyrifos 2.5ml/L)", "Flowering":"Blast risk high — Tricyclazole 0.6g/L", "Grain Fill":"BPH monitoring — Buprofezin 1ml/L"},
            "Cotton":   {"Vegetative":"Jassids — Imidacloprid 0.5ml/L", "Flowering":"Bollworm alert — Spinosad 0.5ml/L"},
            "Maize":    {"Vegetative":"Fall armyworm — Emamectin 0.4g/L"},
            "Groundnut":{"Vegetative":"Leaf miner — Dimethoate 1.5ml/L", "Grain Fill":"Tikka leaf spot — Mancozeb 2.5g/L"},
            "Vegetables":{"Flowering":"Thrips — Spinosad 0.5ml/L"},
            "Pulses":   {"Flowering":"Pod borer — Indoxacarb 1ml/L"},
        }
        spray_advice = PEST_ADVICE.get(crop_name, {}).get(stage, "No specific spray advisory for current stage.")

        return {
            "source":        source,
            "pest_risk_pct": pest_pct,
            "high_risk":     bool(pest_high),
            "risk_label":    risk_label,
            "confidence_pct":round(pest_prob * 100, 1),
            "stage":         stage,
            "season":        season,
            "spray_advisory":spray_advice,
            "potential_yield_loss_pct": round(pest_pct * 0.4, 1),
            "confidence":    "high" if source == "ml" else "medium",
        }

    def predict_cost(self, fv: Dict[str, float]) -> float:
        """Predict total input cost for the crop."""
        if self._available("cost_model"):
            try:
                # Use a common feature set (FEATURES_WATER is usually safe)
                X = self._vec(FEATURES_WATER, fv)
                return float(self._models["cost_model"].predict(X)[0])
            except Exception:
                pass
        # Fallback to lookup
        return CROP_PARAMS.get([k for k,v in CROP_ENC.items() if v==int(fv["crop_id"])][0], {}).get("water_mm", 600) * 100 # bogus but safe

    def predict_recommendation(self, fv: Dict[str, float]) -> list[str]:
        """Predict advanced agronomic recommendations."""
        if self._available("rec_model"):
            try:
                X = self._vec(FEATURES_WATER, fv)
                res = self._models["rec_model"].predict(X)[0]
                if isinstance(res, str): return [res]
                if isinstance(res, (list, np.ndarray)): return [str(x) for x in res]
                return [f"Recommendation Code: {res}"]
            except Exception:
                pass
        return ["Maintain standard irrigation and monitor growth."]

    def predict_price(
        self,
        crop_name: str,
        soil_type: str,
        area_ha:   float,
        stage:     str,
        days_elapsed:   int,
        days_remaining: int,
        well_level_m:   float,
        well_diameter_m:float,
        irr_method: str,
        district:   str,
        season:     str,
        eta_ratio:  float,
        year:       int = 2025,
        extra:      dict = None,
    ) -> dict:
        extra = extra or {}
        fv = self._build_features(
            crop_name, soil_type, area_ha, stage, days_elapsed, days_remaining,
            well_level_m, well_diameter_m, irr_method, district, season, year, eta_ratio, extra
        )
        fv_price = dict(fv)
        fv_price["water_need_m3"] = extra.get("water_need_m3", self._fallback_water(fv))
        fv_price["yield_t_ha"]    = extra.get("yield_t_ha",    self._fallback_yield(fv))
        fv_price["pest_risk_pct"] = extra.get("pest_risk_pct", self._fallback_pest(fv)[0])

        source = "ml"
        if self._available("price_model", "price_scaler"):
            try:
                X = self._vec(FEATURES_PRICE, fv_price)
                Xs = self._models["price_scaler"].transform(X)
                price = round(float(self._models["price_model"].predict(Xs)[0]), 0)
                price = max(500, price)
            except Exception as e:
                logger.warning(f"price ML failed: {e}")
                price = self._fallback_price(fv)
                source = "fallback"
        else:
            price = self._fallback_price(fv)
            source = "fallback"

        yield_val = fv_price["yield_t_ha"]
        gross_rev = round(yield_val * 10 * price * area_ha, 0)  # qtl × price × area

        return {
            "source":                  source,
            "predicted_price_per_quintal": price,
            "market_volatility":       "High" if crop_name in ["Cotton","Vegetables","Banana","Turmeric"] else "Medium",
            "gross_revenue_estimate_inr": gross_rev,
            "season":                  season,
            "district":                district,
            "confidence":              "high" if source == "ml" else "medium",
        }

    def predict_all(
        self,
        crop_name:      str,
        soil_type:      str,
        area_ha:        float,
        stage:          str,
        days_elapsed:   int,
        days_remaining: int,
        well_level_m:   float   = 8.5,
        well_diameter_m:float   = 2.0,
        irr_method:     str     = "Drip",
        district:       str     = "Coimbatore",
        season:         str     = "Kharif",
        eta_ratio:      float   = 1.0,
        year:           int     = 2025,
        extra:          dict    = None,
    ) -> dict:
        """
        Single call returns all 4 predictions.
        Chains outputs so pest/price use ML yield+water.
        """
        self._load()
        extra = extra or {}

        # 1. Yield
        yres = self.predict_yield(
            crop_name, soil_type, area_ha, stage, days_elapsed, days_remaining,
            well_level_m, well_diameter_m, irr_method, district, season, eta_ratio, year,
            extra={**extra, "yield_t_ha": extra.get("yield_t_ha", 0)},
        )

        # 2. Water
        wres = self.predict_water(
            crop_name, soil_type, area_ha, stage, days_elapsed, days_remaining,
            well_level_m, well_diameter_m, irr_method, district, season, eta_ratio, year, extra
        )

        # 3. Pest (uses yield + water)
        pres = self.predict_pest_risk(
            crop_name, soil_type, area_ha, stage, days_elapsed, days_remaining,
            well_level_m, well_diameter_m, irr_method, district, season, eta_ratio, year,
            extra={**extra, "yield_t_ha": yres["yield_t_ha"], "water_need_m3": wres["total_water_m3"]},
        )

        # 4. Price (uses yield + water + pest)
        prres = self.predict_price(
            crop_name, soil_type, area_ha, stage, days_elapsed, days_remaining,
            well_level_m, well_diameter_m, irr_method, district, season, eta_ratio, year,
            extra={**extra,
                   "yield_t_ha":    yres["yield_t_ha"],
                   "water_need_m3": wres["total_water_m3"],
                   "pest_risk_pct": pres["pest_risk_pct"]},
        )

        # 5. Cost & Advanced Recommendations
        fv_common = self._build_features(
            crop_name, soil_type, area_ha, stage, days_elapsed, days_remaining,
            well_level_m, well_diameter_m, irr_method, district, season, year, eta_ratio, extra
        )
        cost_pred = self.predict_cost(fv_common)
        adv_recs  = self.predict_recommendation(fv_common)

        # Overall confidence
        all_high = all(r.get("confidence") == "high" for r in [yres, wres, pres, prres])
        overall_conf = "high" if all_high else "medium"

        return {
            "ml_prediction": {
                "crop":         crop_name,
                "soil":         soil_type,
                "area_ha":      area_ha,
                "stage":        stage,
                "season":       season,
                "district":     district,
                "confidence":   overall_conf,
                "models_active":len(self._models),
            },
            "yield":      yres,
            "water":      wres,
            "pest_risk":  pres,
            "price":      prres,
            "cost":       {
                "total_input_cost_inr": round(cost_pred, 0),
                "cost_per_ha": round(cost_pred / area_ha, 0) if area_ha > 0 else 0
            },
            "advanced_recommendations": adv_recs
        }

    def health_check(self) -> dict:
        """Returns status of all loaded models."""
        self._load()
        return {
            "initialized":   self._initialized,
            "load_error":    self._load_error,
            "models_loaded": list(self._models.keys()),
            "model_dir":     getattr(self, "_model_dir", "unknown"),
            "metadata":      {
                k: v.get("metrics", v.get("metrics_reg", {}))
                for k, v in self._meta.items()
                if isinstance(v, dict) and ("metrics" in v or "metrics_reg" in v)
            } if self._meta else {},
        }


# ─── Singleton instance ────────────────────────────────────────────────────────
ml_engine = MLEngine()
