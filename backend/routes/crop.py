"""
routes/crop.py — Production-Grade Crop Management System (CMS) v7.0
====================================================================
Upgraded: WeatherEngine, LifecycleEngine, EnsembleRecommendationEngine,
WaterIntelligenceEngine, RiskEngine, PredictionEngine, SelfCorrectionEngine
+ 3 ML Models: pest_model, recommendation_model, cost_model (LightGBM)
+ 6 API routes: /live-analysis, /registered-crops, /crop-details GET/POST,
                /knn-match, /<cid>/pest-event
"""

import logging
import math
import time
import json
import hashlib
import urllib.request
import urllib.parse
import os
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple, Union
from dataclasses import dataclass, field, asdict

from flask import Blueprint, current_app, jsonify, request, session
import numpy as np

import models.store as store
from models.store import FARM_STATE, save_farm_state, CROP_DB as STORE_CROP_DB
from models.algorithms import (
    adjust_kc_fao56,
    determine_growth_stage,
)

# ─── LOGGING ────────────────────────────────────────────────────────────────
logger = logging.getLogger("cms.engine")
logger.setLevel(logging.INFO)

# ─── ML MODEL LOADING ───────────────────────────────────────────────────────
_ML_MODELS = {}

def _load_ml_models():
    """Load LightGBM models once at startup. Gracefully degrade if missing."""
    global _ML_MODELS
    if _ML_MODELS:
        return _ML_MODELS
    try:
        import joblib
        base = os.path.join(os.path.dirname(__file__), '..', 'models', 'ml')
        paths = {
            'pest':           os.path.join(base, 'pest_model_final.pkl'),
            'recommendation': os.path.join(base, 'recommendation_model_final.pkl'),
            'cost':           os.path.join(base, 'cost_model_final.pkl'),
        }
        for name, path in paths.items():
            if os.path.exists(path):
                _ML_MODELS[name] = joblib.load(path)
                logger.info(f"ML model loaded: {name}")
            else:
                logger.warning(f"ML model not found: {path}")
    except Exception as e:
        logger.warning(f"ML model loading failed: {e}")
    return _ML_MODELS

# ─── CONSTANTS ──────────────────────────────────────────────────────────────

CROP_DB = {
    "Rice":       {"water_req_mm": 1250, "duration_days": 150, "kc_ini": 1.05, "kc_mid": 1.20, "kc_end": 0.75, "max_yield_t_ha": 6.5},
    "Wheat":      {"water_req_mm": 500,  "duration_days": 140, "kc_ini": 0.30, "kc_mid": 1.15, "kc_end": 0.30, "max_yield_t_ha": 5.0},
    "Maize":      {"water_req_mm": 600,  "duration_days": 100, "kc_ini": 0.30, "kc_mid": 1.20, "kc_end": 0.35, "max_yield_t_ha": 8.0},
    "Sugarcane":  {"water_req_mm": 2200, "duration_days": 360, "kc_ini": 0.40, "kc_mid": 1.25, "kc_end": 0.75, "max_yield_t_ha": 80.0},
    "Cotton":     {"water_req_mm": 850,  "duration_days": 180, "kc_ini": 0.35, "kc_mid": 1.20, "kc_end": 0.50, "max_yield_t_ha": 3.5},
    "Groundnut":  {"water_req_mm": 510,  "duration_days": 120, "kc_ini": 0.40, "kc_mid": 1.15, "kc_end": 0.60, "max_yield_t_ha": 4.0},
    "Pulses":     {"water_req_mm": 350,  "duration_days": 90,  "kc_ini": 0.40, "kc_mid": 1.05, "kc_end": 0.35, "max_yield_t_ha": 2.5},
    "Sorghum":    {"water_req_mm": 450,  "duration_days": 110, "kc_ini": 0.30, "kc_mid": 1.10, "kc_end": 0.55, "max_yield_t_ha": 4.5},
    "Sunflower":  {"water_req_mm": 600,  "duration_days": 90,  "kc_ini": 0.35, "kc_mid": 1.10, "kc_end": 0.35, "max_yield_t_ha": 2.8},
    "Vegetables": {"water_req_mm": 450,  "duration_days": 75,  "kc_ini": 0.60, "kc_mid": 1.05, "kc_end": 0.90, "max_yield_t_ha": 25.0},
    "Ragi":       {"water_req_mm": 350,  "duration_days": 120, "kc_ini": 0.30, "kc_mid": 1.00, "kc_end": 0.40, "max_yield_t_ha": 3.5},
    "Banana":     {"water_req_mm": 2000, "duration_days": 365, "kc_ini": 0.50, "kc_mid": 1.10, "kc_end": 1.00, "max_yield_t_ha": 45.0},
    "Turmeric":   {"water_req_mm": 1500, "duration_days": 270, "kc_ini": 0.40, "kc_mid": 1.00, "kc_end": 0.75, "max_yield_t_ha": 30.0},
    "Coconut":    {"water_req_mm": 1800, "duration_days": 365, "kc_ini": 1.00, "kc_mid": 1.00, "kc_end": 1.00, "max_yield_t_ha": 15.0},
    "Tomato":     {"water_req_mm": 600,  "duration_days": 135, "kc_ini": 0.60, "kc_mid": 1.15, "kc_end": 0.80, "max_yield_t_ha": 35.0},
}

STAGE_BANDS = {
    "Rice":       [{"name":"Sowing","kc":1.05,"s":0,"e":7},{"name":"Germination","kc":1.05,"s":7,"e":15},
                   {"name":"Vegetative","kc":1.10,"s":15,"e":45},{"name":"Flowering","kc":1.20,"s":45,"e":70},
                   {"name":"Grain Fill","kc":1.10,"s":70,"e":88},{"name":"Maturity","kc":0.95,"s":88,"e":100}],
    "Wheat":      [{"name":"Sowing","kc":0.30,"s":0,"e":8},{"name":"Germination","kc":0.30,"s":8,"e":18},
                   {"name":"Vegetative","kc":0.85,"s":18,"e":45},{"name":"Flowering","kc":1.15,"s":45,"e":68},
                   {"name":"Grain Fill","kc":1.10,"s":68,"e":88},{"name":"Maturity","kc":0.30,"s":88,"e":100}],
    "Maize":      [{"name":"Sowing","kc":0.30,"s":0,"e":10},{"name":"Germination","kc":0.35,"s":10,"e":20},
                   {"name":"Vegetative","kc":0.85,"s":20,"e":50},{"name":"Flowering","kc":1.20,"s":50,"e":75},
                   {"name":"Grain Fill","kc":1.05,"s":75,"e":90},{"name":"Maturity","kc":0.60,"s":90,"e":100}],
    "Sugarcane":  [{"name":"Planting","kc":0.40,"s":0,"e":15},{"name":"Tillering","kc":0.85,"s":15,"e":40},
                   {"name":"Grand Growth","kc":1.25,"s":40,"e":85},{"name":"Flowering","kc":1.00,"s":85,"e":92},
                   {"name":"Grain Fill","kc":0.85,"s":92,"e":98},{"name":"Maturity","kc":0.75,"s":98,"e":100}],
    "Cotton":     [{"name":"Sowing","kc":0.35,"s":0,"e":15},{"name":"Establishment","kc":0.40,"s":15,"e":30},
                   {"name":"Vegetative","kc":0.75,"s":30,"e":50},{"name":"Flowering","kc":1.20,"s":50,"e":80},
                   {"name":"Boll Opening","kc":1.10,"s":80,"e":92},{"name":"Maturity","kc":0.60,"s":92,"e":100}],
    "Groundnut":  [{"name":"Sowing","kc":0.40,"s":0,"e":15},{"name":"Vegetative","kc":0.60,"s":15,"e":35},
                   {"name":"Flowering","kc":0.90,"s":35,"e":55},{"name":"Pegging","kc":1.15,"s":55,"e":80},
                   {"name":"Pod Fill","kc":1.10,"s":80,"e":92},{"name":"Maturity","kc":0.60,"s":92,"e":100}],
    "Pulses":     [{"name":"Sowing","kc":0.40,"s":0,"e":15},{"name":"Vegetative","kc":0.70,"s":15,"e":40},
                   {"name":"Flowering","kc":1.05,"s":40,"e":65},{"name":"Pod Fill","kc":1.00,"s":65,"e":85},
                   {"name":"Grain Fill","kc":0.85,"s":85,"e":95},{"name":"Maturity","kc":0.50,"s":95,"e":100}],
    "Sorghum":    [{"name":"Sowing","kc":0.30,"s":0,"e":15},{"name":"Vegetative","kc":0.60,"s":15,"e":40},
                   {"name":"Flowering","kc":1.10,"s":40,"e":70},{"name":"Grain Fill","kc":1.05,"s":70,"e":85},
                   {"name":"Ripening","kc":0.85,"s":85,"e":95},{"name":"Maturity","kc":0.55,"s":95,"e":100}],
    "Sunflower":  [{"name":"Sowing","kc":0.35,"s":0,"e":15},{"name":"Vegetative","kc":0.60,"s":15,"e":40},
                   {"name":"Flowering","kc":1.10,"s":40,"e":65},{"name":"Seed Fill","kc":1.05,"s":65,"e":85},
                   {"name":"Ripening","kc":0.85,"s":85,"e":95},{"name":"Maturity","kc":0.40,"s":95,"e":100}],
    "Vegetables": [{"name":"Sowing","kc":0.60,"s":0,"e":15},{"name":"Establishment","kc":0.70,"s":15,"e":30},
                   {"name":"Vegetative","kc":0.90,"s":30,"e":50},{"name":"Flowering","kc":1.05,"s":50,"e":75},
                   {"name":"Fruit Set","kc":1.00,"s":75,"e":90},{"name":"Maturity","kc":0.90,"s":90,"e":100}],
    "Ragi":       [{"name":"Sowing","kc":0.30,"s":0,"e":15},{"name":"Tillering","kc":0.50,"s":15,"e":40},
                   {"name":"Vegetative","kc":0.85,"s":40,"e":65},{"name":"Flowering","kc":1.00,"s":65,"e":80},
                   {"name":"Grain Fill","kc":0.90,"s":80,"e":92},{"name":"Maturity","kc":0.50,"s":92,"e":100}],
    "Banana":     [{"name":"Establishment","kc":0.50,"s":0,"e":20},{"name":"Vegetative","kc":0.85,"s":20,"e":50},
                   {"name":"Flowering","kc":1.10,"s":50,"e":75},{"name":"Fruit Growth","kc":1.15,"s":75,"e":90},
                   {"name":"Ripening","kc":1.05,"s":90,"e":98},{"name":"Harvesting","kc":1.00,"s":98,"e":100}],
    "Turmeric":   [{"name":"Sprouting","kc":0.40,"s":0,"e":15},{"name":"Establishment","kc":0.50,"s":15,"e":35},
                   {"name":"Vegetative","kc":0.80,"s":35,"e":60},{"name":"Rhizome Dev","kc":1.00,"s":60,"e":85},
                   {"name":"Maturity","kc":0.85,"s":85,"e":95},{"name":"Harvest","kc":0.75,"s":95,"e":100}],
    "Coconut":    [{"name":"Sowing","kc":1.00,"s":0,"e":10},{"name":"Vegetative","kc":1.00,"s":10,"e":30},
                   {"name":"Flowering","kc":1.00,"s":30,"e":50},{"name":"Fruit Set","kc":1.00,"s":50,"e":70},
                   {"name":"Maturity","kc":1.00,"s":70,"e":90},{"name":"Yearly","kc":1.00,"s":90,"e":100}],
    "Tomato":     [{"name":"Seedling","kc":0.60,"s":0,"e":20},{"name":"Vegetative","kc":0.75,"s":20,"e":40},
                   {"name":"Flowering","kc":1.15,"s":40,"e":65},{"name":"Fruiting","kc":1.10,"s":65,"e":85},
                   {"name":"Ripening","kc":0.90,"s":85,"e":95},{"name":"Maturity","kc":0.80,"s":95,"e":100}],
    "_default":   [{"name":"Sowing","kc":0.40,"s":0,"e":10},{"name":"Germination","kc":0.40,"s":10,"e":20},
                   {"name":"Vegetative","kc":1.00,"s":20,"e":50},{"name":"Flowering","kc":1.15,"s":50,"e":70},
                   {"name":"Grain Fill","kc":1.05,"s":70,"e":88},{"name":"Maturity","kc":0.80,"s":88,"e":100}],
}

NUTRIENT_DB = {
    "Rice":       {"Sowing":{"N":20,"P":40,"K":20},"Germination":{"N":30,"P":35,"K":20},"Vegetative":{"N":80,"P":40,"K":40},"Flowering":{"N":40,"P":20,"K":60},"Grain Fill":{"N":20,"P":10,"K":60},"Maturity":{"N":0,"P":0,"K":20}},
    "Wheat":      {"Sowing":{"N":25,"P":50,"K":25},"Germination":{"N":30,"P":40,"K":20},"Vegetative":{"N":80,"P":35,"K":35},"Flowering":{"N":50,"P":20,"K":50},"Grain Fill":{"N":30,"P":15,"K":55},"Maturity":{"N":0,"P":0,"K":15}},
    "Maize":      {"Sowing":{"N":40,"P":60,"K":40},"Germination":{"N":40,"P":50,"K":30},"Vegetative":{"N":120,"P":60,"K":60},"Flowering":{"N":60,"P":30,"K":80},"Grain Fill":{"N":40,"P":20,"K":60},"Maturity":{"N":0,"P":0,"K":30}},
    "Sugarcane":  {"Planting":{"N":60,"P":100,"K":80},"Tillering":{"N":100,"P":60,"K":60},"Grand Growth":{"N":150,"P":40,"K":100},"Flowering":{"N":80,"P":30,"K":60},"Grain Fill":{"N":40,"P":20,"K":40},"Maturity":{"N":0,"P":0,"K":80}},
    "Cotton":     {"Sowing":{"N":30,"P":60,"K":40},"Establishment":{"N":40,"P":40,"K":30},"Vegetative":{"N":80,"P":30,"K":30},"Flowering":{"N":60,"P":20,"K":60},"Boll Opening":{"N":30,"P":10,"K":40},"Maturity":{"N":0,"P":0,"K":20}},
    "Groundnut":  {"Sowing":{"N":20,"P":50,"K":40},"Vegetative":{"N":30,"P":30,"K":20},"Flowering":{"N":40,"P":20,"K":30},"Pegging":{"N":40,"P":10,"K":40},"Pod Fill":{"N":20,"P":0,"K":40},"Maturity":{"N":0,"P":0,"K":20}},
    "Pulses":     {"Sowing":{"N":20,"P":50,"K":30},"Vegetative":{"N":30,"P":20,"K":20},"Flowering":{"N":20,"P":10,"K":30},"Pod Fill":{"N":10,"P":0,"K":20},"Grain Fill":{"N":0,"P":0,"K":10},"Maturity":{"N":0,"P":0,"K":0}},
    "Sorghum":    {"Sowing":{"N":30,"P":40,"K":30},"Vegetative":{"N":80,"P":30,"K":30},"Flowering":{"N":50,"P":20,"K":40},"Grain Fill":{"N":30,"P":10,"K":30},"Ripening":{"N":0,"P":0,"K":20},"Maturity":{"N":0,"P":0,"K":10}},
    "Sunflower":  {"Sowing":{"N":30,"P":60,"K":40},"Vegetative":{"N":80,"P":30,"K":30},"Flowering":{"N":60,"P":20,"K":50},"Seed Fill":{"N":40,"P":10,"K":40},"Ripening":{"N":10,"P":0,"K":20},"Maturity":{"N":0,"P":0,"K":10}},
    "Vegetables": {"Sowing":{"N":40,"P":80,"K":60},"Establishment":{"N":50,"P":60,"K":50},"Vegetative":{"N":100,"P":50,"K":50},"Flowering":{"N":60,"P":30,"K":80},"Fruit Set":{"N":40,"P":20,"K":100},"Maturity":{"N":0,"P":0,"K":40}},
    "Ragi":       {"Sowing":{"N":20,"P":40,"K":30},"Tillering":{"N":40,"P":30,"K":20},"Vegetative":{"N":60,"P":20,"K":20},"Flowering":{"N":40,"P":10,"K":40},"Grain Fill":{"N":20,"P":0,"K":30},"Maturity":{"N":0,"P":0,"K":10}},
    "Banana":     {"Establishment":{"N":50,"P":50,"K":100},"Vegetative":{"N":150,"P":60,"K":250},"Flowering":{"N":100,"P":40,"K":300},"Fruit Growth":{"N":80,"P":20,"K":350},"Ripening":{"N":0,"P":0,"K":200},"Harvesting":{"N":0,"P":0,"K":100}},
    "Turmeric":   {"Sprouting":{"N":30,"P":60,"K":60},"Establishment":{"N":40,"P":50,"K":50},"Vegetative":{"N":80,"P":40,"K":80},"Rhizome Dev":{"N":60,"P":60,"K":120},"Maturity":{"N":20,"P":20,"K":80},"Harvest":{"N":0,"P":0,"K":40}},
    "Coconut":    {"Sowing":{"N":100,"P":100,"K":200},"Vegetative":{"N":200,"P":150,"K":400},"Flowering":{"N":400,"P":200,"K":800},"Fruit Set":{"N":500,"P":300,"K":1000},"Maturity":{"N":500,"P":320,"K":1200},"Yearly":{"N":500,"P":320,"K":1200}},
    "Tomato":     {"Seedling":{"N":40,"P":60,"K":40},"Vegetative":{"N":80,"P":40,"K":50},"Flowering":{"N":60,"P":30,"K":80},"Fruiting":{"N":50,"P":20,"K":100},"Ripening":{"N":20,"P":10,"K":60},"Maturity":{"N":0,"P":0,"K":30}},
    "_default":   {"Sowing":{"N":20,"P":40,"K":20},"Germination":{"N":30,"P":35,"K":20},"Vegetative":{"N":60,"P":30,"K":30},"Flowering":{"N":40,"P":20,"K":50},"Grain Fill":{"N":20,"P":10,"K":50},"Maturity":{"N":0,"P":0,"K":20}},
}

SOIL_NPK_ADJUSTMENTS = {
    "Sandy":      {"N":+0.20,"P":-0.10,"K":+0.10},
    "Sandy Loam": {"N":+0.10,"P":-0.05,"K":+0.05},
    "Loam":       {"N": 0.00,"P": 0.00,"K": 0.00},
    "Clay Loam":  {"N":-0.05,"P":+0.05,"K":+0.10},
    "Clay":       {"N":-0.10,"P":+0.10,"K":+0.15},
    "Silt Loam":  {"N":+0.05,"P":+0.05,"K": 0.00},
    "Black":      {"N":-0.10,"P":+0.15,"K":+0.20},
    "Red":        {"N":+0.15,"P":-0.10,"K":-0.05},
    "Laterite":   {"N":+0.20,"P":-0.15,"K":-0.10},
    "_default":   {"N": 0.00,"P": 0.00,"K": 0.00},
}

DISEASE_RISK_DB = {
    "Rice":       {"Vegetative":[{"name":"Bacterial Leaf Blight","humidity_min":85,"temp_min":25,"temp_max":35}],"Flowering":[{"name":"Rice Blast","humidity_min":80,"temp_min":24,"temp_max":32},{"name":"Sheath Blight","humidity_min":85,"temp_min":28,"temp_max":35}],"Grain Fill":[{"name":"Brown Spot","humidity_min":75,"temp_min":20,"temp_max":30}]},
    "Wheat":      {"Vegetative":[{"name":"Powdery Mildew","humidity_min":70,"temp_min":15,"temp_max":22}],"Flowering":[{"name":"Yellow Rust","humidity_min":80,"temp_min":10,"temp_max":20},{"name":"Stem Rust","humidity_min":85,"temp_min":20,"temp_max":30}]},
    "Maize":      {"Vegetative":[{"name":"Downy Mildew","humidity_min":80,"temp_min":20,"temp_max":30}],"Flowering":[{"name":"Leaf Blight","humidity_min":85,"temp_min":25,"temp_max":35}]},
    "Sugarcane":  {"Tillering":[{"name":"Red Rot","humidity_min":90,"temp_min":25,"temp_max":35}],"Maturity":[{"name":"Smut","humidity_min":70,"temp_min":20,"temp_max":30}]},
    "Cotton":     {"Flowering":[{"name":"Grey Mildew","humidity_min":80,"temp_min":20,"temp_max":30}],"Boll Opening":[{"name":"Boll Rot","humidity_min":90,"temp_min":25,"temp_max":35}]},
    "Groundnut":  {"Pegging":[{"name":"Tikka Disease","humidity_min":80,"temp_min":20,"temp_max":30}]},
    "Pulses":     {"Flowering":[{"name":"Powdery Mildew","humidity_min":70,"temp_min":15,"temp_max":25}]},
    "Sorghum":    {"Flowering":[{"name":"Grain Mold","humidity_min":90,"temp_min":25,"temp_max":35}]},
    "Sunflower":  {"Flowering":[{"name":"Alternaria Blight","humidity_min":80,"temp_min":20,"temp_max":30}]},
    "Vegetables": {"Vegetative":[{"name":"Damping Off","humidity_min":90,"temp_min":20,"temp_max":25}],"Fruit Set":[{"name":"Early Blight","humidity_min":85,"temp_min":25,"temp_max":30}]},
    "Ragi":       {"Tillering":[{"name":"Blast","humidity_min":80,"temp_min":20,"temp_max":30}]},
    "Banana":     {"Vegetative":[{"name":"Sigatoka","humidity_min":90,"temp_min":25,"temp_max":35}]},
    "Turmeric":   {"Rhizome Dev":[{"name":"Leaf Spot","humidity_min":80,"temp_min":20,"temp_max":30}]},
    "Coconut":    {"Yearly":[{"name":"Bud Rot","humidity_min":90,"temp_min":25,"temp_max":35}]},
    "Tomato":     {"Vegetative":[{"name":"Damping Off","humidity_min":85,"temp_min":20,"temp_max":28}],"Flowering":[{"name":"Early Blight","humidity_min":85,"temp_min":24,"temp_max":32}],"Fruiting":[{"name":"Late Blight","humidity_min":90,"temp_min":15,"temp_max":25}]},
}

IRRIGATION_EFFICIENCY = {"Drip":0.90,"Sprinkler":0.80,"Furrow":0.65,"Flood":0.55,"_default":0.70}

SOIL_WHC = {
    "Sandy":80,"Sandy Loam":120,"Loam":160,"Clay Loam":190,"Clay":200,
    "Silt Loam":170,"Black":180,"Red":110,"Laterite":95,"_default":150
}

CROP_PROFIT_DB = {
    "Rice":45000,"Wheat":38000,"Maize":42000,"Sugarcane":120000,"Cotton":65000,
    "Groundnut":55000,"Pulses":32000,"Sorghum":28000,"Sunflower":35000,
    "Vegetables":90000,"Ragi":25000,"Banana":150000,"Turmeric":110000,"Coconut":85000,
    "Tomato":85000,"_default":40000
}

PHYSICAL_CONSTRAINTS = {
    "water.daily_schedule[*].gross_irrig_mm": (0, 60),
    "water.daily_schedule[*].volume_m3": (0, 10000),
    "water.seasonal_volume_m3": (0, 5000000),
    "lifecycle.kc": (0.1, 1.5),
    "nutrients.N_kg_ha": (0, 300),
    "nutrients.P_kg_ha": (0, 200),
    "nutrients.K_kg_ha": (0, 250),
    "nutrients.confidence": (0.0, 1.0),
    "risks.disease_risk.score": (0, 100),
    "risks.drought_risk.score": (0, 100),
    "risks.irrigation_failure_risk.score": (0, 100),
}

# ML crop name normalisation (model was trained on lowercase 5-crop subset)
_ML_CROP_MAP = {
    "rice":"rice","wheat":"rice","maize":"maize","sugarcane":"sugarcane",
    "cotton":"cotton","tomato":"tomato","vegetables":"tomato","groundnut":"maize",
    "pulses":"maize","sorghum":"maize","sunflower":"maize","ragi":"rice",
    "banana":"sugarcane","turmeric":"sugarcane","coconut":"sugarcane",
}
_ML_STAGE_MAP = {
    "sowing":"seedling","germination":"seedling","establishment":"seedling",
    "sprouting":"seedling","planting":"seedling","tillering":"vegetative",
    "vegetative":"vegetative","grand growth":"vegetative","boll opening":"fruiting",
    "pod fill":"fruiting","fruit growth":"fruiting","fruit set":"fruiting",
    "grain fill":"fruiting","seed fill":"fruiting","ripening":"fruiting",
    "rhizome dev":"vegetative","pegging":"vegetative","flowering":"flowering",
    "maturity":"fruiting","harvest":"fruiting","harvesting":"fruiting","yearly":"fruiting",
}
_ML_SOIL_MAP = {
    "sandy":"sandy","sandy loam":"sandy","loam":"loamy","clay loam":"clay",
    "clay":"clay","silt loam":"loamy","black":"clay","red":"sandy",
    "laterite":"sandy","_default":"loamy",
}


# ─── DATA MODELS ─────────────────────────────────────────────────────────────
@dataclass(frozen=True)
class CropState:
    crop_id: int
    name: str
    lifecycle: Dict[str, Any]
    environment: Dict[str, Any]
    water: Dict[str, Any]
    nutrients: Dict[str, Any]
    protection: Dict[str, Any]
    risks: Dict[str, Any]
    forecast: Dict[str, Any]
    ml_pest_prediction: Dict[str, Any] = field(default_factory=dict)
    ml_recommendation: Dict[str, Any] = field(default_factory=dict)
    ml_cost_analysis: Dict[str, Any] = field(default_factory=dict)
    trace: List[str] = field(default_factory=list)
    version: float = field(default_factory=time.time)
    self_corrected: bool = False
    weather_status: str = "ok"


# ─── CACHE ───────────────────────────────────────────────────────────────────
class CacheManager:
    _CACHE = {}
    _GEO_CACHE = {}
    _WEATHER_CACHE = {}

    @staticmethod
    def get_key(inputs, prefix="state"):
        s = json.dumps(inputs, sort_keys=True, default=str)
        return hashlib.sha256(f"{prefix}:{s}".encode()).hexdigest()

    @staticmethod
    def get(key, ttl=900):
        if key in CacheManager._CACHE:
            entry = CacheManager._CACHE[key]
            if time.time() - entry["ts"] < ttl:
                return entry["data"]
        return None

    @staticmethod
    def set(key, data):
        CacheManager._CACHE[key] = {"data": data, "ts": time.time()}

    @staticmethod
    def invalidate(crop_id):
        keys_to_del = [k for k in CacheManager._CACHE if str(crop_id) in k]
        for k in keys_to_del:
            del CacheManager._CACHE[k]


# ─── WEATHER ENGINE ───────────────────────────────────────────────────────────
class WeatherEngine:
    @staticmethod
    def geocode(location_str: str) -> Tuple[float, float]:
        if location_str in CacheManager._GEO_CACHE:
            return CacheManager._GEO_CACHE[location_str]
        try:
            q = urllib.parse.quote(location_str)
            url = f"https://nominatim.openstreetmap.org/search?q={q}&format=json&limit=1"
            req = urllib.request.Request(url, headers={"User-Agent": "CropOS/1.0"})
            with urllib.request.urlopen(req, timeout=5) as resp:
                data = json.loads(resp.read().decode())
                if data:
                    res = (float(data[0]["lat"]), float(data[0]["lon"]))
                    CacheManager._GEO_CACHE[location_str] = res
                    return res
        except Exception as e:
            logger.error(f"Geocoding error: {e}")
        raise ValueError(f"Cannot geocode: {location_str}")

    @staticmethod
    def fetch_forecast(lat: float, lon: float) -> Dict:
        today_date = datetime.utcnow().strftime("%Y-%m-%d")
        cache_key = f"{lat:.3f},{lon:.3f}:{today_date}"
        if cache_key in CacheManager._WEATHER_CACHE:
            entry = CacheManager._WEATHER_CACHE[cache_key]
            if time.time() - entry["ts"] < 900:
                return entry["data"]
        try:
            url = (
                f"https://api.open-meteo.com/v1/forecast"
                f"?latitude={lat}&longitude={lon}"
                f"&daily=et0_fao_evapotranspiration,precipitation_sum,"
                f"temperature_2m_max,temperature_2m_min,"
                f"relative_humidity_2m_max,wind_speed_10m_max"
                f"&forecast_days=7&timezone=auto"
            )
            with urllib.request.urlopen(url, timeout=8) as resp:
                data = json.loads(resp.read().decode())
                daily = data.get("daily", {})
                forecast = []
                for i in range(7):
                    rain = daily["precipitation_sum"][i]
                    condition = "Rainy" if rain > 3 else "Cloudy" if rain > 0.5 else "Sunny"
                    forecast.append({
                        "date": daily["time"][i],
                        "eto_mm": daily["et0_fao_evapotranspiration"][i],
                        "rainfall_mm": rain,
                        "temp_max": daily["temperature_2m_max"][i],
                        "temp_min": daily["temperature_2m_min"][i],
                        "humidity_max": daily["relative_humidity_2m_max"][i],
                        "wind_speed": daily["wind_speed_10m_max"][i],
                        "condition": condition,
                    })
                res = {"status": "ok", "forecast": forecast}
                CacheManager._WEATHER_CACHE[cache_key] = {"data": res, "ts": time.time()}
                return res
        except Exception as e:
            return {"status": "degraded", "reason": str(e), "forecast": []}

    @staticmethod
    def get_today_summary(forecast):
        if not forecast:
            return {"status": "degraded"}
        d = forecast[0]
        return {k: d[k] for k in ("eto_mm","rainfall_mm","temp_max","temp_min","humidity_max","wind_speed")}


# ─── VALIDATION ENGINE ────────────────────────────────────────────────────────
class ValidationEngine:
    @staticmethod
    def validate(data):
        errors = []
        for f in ["crop_name", "planting_date", "area_ha", "soil_type"]:
            if f not in data or not data[f]:
                errors.append(f"Missing: {f}")
        if "area_ha" in data:
            try:
                if float(data["area_ha"]) <= 0:
                    errors.append("Area must be positive")
            except:
                errors.append("Area must be a number")
        if "planting_date" in data:
            try:
                datetime.strptime(data["planting_date"], "%Y-%m-%d")
            except:
                errors.append("Invalid date format (YYYY-MM-DD)")
        return len(errors) == 0, errors


# ─── LIFECYCLE ENGINE ─────────────────────────────────────────────────────────
class LifecycleEngine:
    @staticmethod
    def compute(planting_date_str: str, crop_name: str) -> Dict[str, Any]:
        try:
            planting_date = datetime.strptime(planting_date_str, "%Y-%m-%d").date()
        except:
            raise ValueError(f"Invalid planting date: {planting_date_str}")
        age_days = (datetime.utcnow().date() - planting_date).days
        if age_days < 0:
            raise ValueError("Planting date is in the future")
        crop_data = CROP_DB.get(crop_name, CROP_DB["Rice"])
        duration = crop_data["duration_days"]
        progress_pct = min(100, max(0, (age_days / duration) * 100))
        bands = STAGE_BANDS.get(crop_name, STAGE_BANDS["_default"])
        active_band = next((b for b in bands if progress_pct >= b["s"] and progress_pct < b["e"]), bands[-1])
        stage_idx = next((i for i, b in enumerate(bands) if b == active_band), len(bands) - 1)
        next_band = bands[stage_idx + 1] if stage_idx + 1 < len(bands) else None
        return {
            "stage": active_band["name"],
            "kc": active_band["kc"],
            "age_days": age_days,
            "days_remaining": max(0, duration - age_days),
            "progress_pct": round(progress_pct, 1),
            "harvest_date": (planting_date + timedelta(days=duration)).strftime("%Y-%m-%d"),
            "stage_index": stage_idx,
            "next_stage": next_band["name"] if next_band else "Harvest",
            "next_stage_in_days": round((next_band["s"] - progress_pct) / 100 * duration) if next_band else 0,
            "total_stages": len(bands),
            "all_stages": [b["name"] for b in bands],
        }


# ─── WATER INTELLIGENCE ENGINE ────────────────────────────────────────────────
class WaterIntelligenceEngine:
    @staticmethod
    def compute(lifecycle, weather_forecast, soil_type, area_ha, irrigation_method, crop_name):
        if not weather_forecast:
            return {"status": "degraded", "reason": "Weather unavailable"}
        kc = lifecycle["kc"]
        eff = IRRIGATION_EFFICIENCY.get(irrigation_method, 0.70)
        whc = SOIL_WHC.get(soil_type, 150)
        stage = lifecycle["stage"]
        root_depth = {"Sowing":0.3,"Germination":0.4,"Vegetative":0.6,"Flowering":1.0,"Grain Fill":1.1,"Maturity":1.2}.get(stage, 0.6)
        taw = whc * root_depth
        raw = 0.5 * taw
        schedule, anomalies = [], []
        for day in weather_forecast:
            etc_mm = kc * day["eto_mm"]
            eff_rain = min(day["rainfall_mm"], etc_mm)
            gross_mm = max(0, (etc_mm - eff_rain) / eff)
            vol_m3 = (gross_mm / 1000) * (area_ha * 10000)
            anomaly = None
            if gross_mm > 1.5 * etc_mm:
                anomaly = "Over-irrigation risk"
            elif stage in ["Flowering","Grain Fill"] and gross_mm < 0.5 * etc_mm and etc_mm > 1:
                anomaly = "Critical under-irrigation"
            elif day["rainfall_mm"] > etc_mm * 1.2:
                anomaly = "Excess rainfall — skip irrigation"
            if anomaly:
                anomalies.append(f"{day['date']}: {anomaly}")
            schedule.append({
                "date": day["date"], "etc_mm": round(etc_mm,3), "eto_mm": day["eto_mm"],
                "rain_mm": day["rainfall_mm"], "gross_irrig_mm": round(gross_mm,3),
                "volume_m3": round(vol_m3,2), "irrigate": gross_mm > 0 and anomaly != "Excess rainfall — skip irrigation",
                "anomaly": anomaly, "priority": "High" if anomaly else "Normal",
            })
        crop_static = CROP_DB.get(crop_name, CROP_DB["Rice"])
        seasonal_etc = crop_static["water_req_mm"] * (kc / 1.0)
        seasonal_vol = (seasonal_etc / 1000) * area_ha * 10000
        return {
            "daily_schedule": schedule, "seasonal_volume_m3": round(seasonal_vol, 1),
            "taw_mm": round(taw, 2), "raw_mm": round(raw, 2),
            "weekly_total_m3": round(sum(d["volume_m3"] for d in schedule), 2),
            "anomalies": anomalies, "irrigation_efficiency": eff,
            "root_depth_m": root_depth,
            "explanation": f"FAO-56 ETc=Kc×ETo, {irrigation_method} eff={eff}, WHC={whc}mm/m",
        }


# ─── ENSEMBLE RECOMMENDATION ENGINE ──────────────────────────────────────────
class EnsembleRecommendationEngine:
    @staticmethod
    def fertilizer_ensemble(lifecycle, soil_type, risks):
        stage = lifecycle["stage"]
        crop_name = lifecycle.get("crop_name", "Rice")
        base = NUTRIENT_DB.get(crop_name, NUTRIENT_DB["_default"]).get(stage, NUTRIENT_DB["_default"]["Vegetative"])
        adj = SOIL_NPK_ADJUSTMENTS.get(soil_type, SOIL_NPK_ADJUSTMENTS["_default"])
        m1 = {"N": base["N"], "P": base["P"], "K": base["K"], "conf": 0.80}
        m2 = {"N": base["N"]*(1+adj["N"]), "P": base["P"]*(1+adj["P"]), "K": base["K"]*(1+adj["K"]), "conf": 0.88}
        disease_score = risks.get("disease_risk", {}).get("score", 0)
        drought_score = risks.get("drought_risk", {}).get("score", 0)
        stress_n = base["N"] * (0.85 if disease_score > 60 else 1.0) * (0.90 if drought_score > 60 else 1.0)
        stress_k = base["K"] * (1.20 if disease_score > 60 else 1.0)
        m3 = {"N": stress_n, "P": base["P"], "K": stress_k, "conf": 0.75}
        final, trace = {}, []
        for n in ["N","P","K"]:
            if max(m1[n], 1) > 0 and abs(m1[n] - m2[n]) / max(m1[n], 1) > 0.30:
                trace.append(f"[WARN] High conflict in {n} — using conservative min")
                m1[n] = m2[n] = min(m1[n], m2[n])
            total_w = m1["conf"] + m2["conf"] + m3["conf"]
            final[n] = round((m1[n]*m1["conf"] + m2[n]*m2["conf"] + m3[n]*m3["conf"]) / total_w, 1)
        timing = "Split: 50% at planting, 25% tillering, 25% flowering" if final["N"] > 50 else "Single basal dose"
        if stage == "Maturity":
            timing = "Final ripening application only"
        return {
            "recommendation_text": f"Apply NPK {final['N']}:{final['P']}:{final['K']} kg/ha",
            "N_kg_ha": final["N"], "P_kg_ha": final["P"], "K_kg_ha": final["K"],
            "confidence": round((m1["conf"]+m2["conf"]+m3["conf"])/3, 3),
            "model_outputs": [m1, m2, m3],
            "reasoning_trace": trace or ["Ensemble optimal balance derived"],
            "timing_advice": timing, "apply_now": final["N"] > 10,
        }

    @staticmethod
    def pesticide_ensemble(lifecycle, risks, observed_pests):
        score = risks.get("disease_risk", {}).get("score", 0)
        if score > 80:
            prod, act, dose, phi = "Systemic Fungicide", "Tebuconazole", 500, 21
        elif score > 50:
            prod, act, dose, phi = "Contact Fungicide", "Mancozeb", 1000, 14
        else:
            prod, act, dose, phi = "Bio-pesticide", "Neem Oil", 2500, 3
        return {
            "product_class": prod, "active_ingredient": act, "dose_ml_per_ha": dose,
            "phi_days": phi, "confidence": 0.82, "apply_now": score > 60,
            "safety_notes": "Wear PPE. Do not spray within 2h of rain.",
            "reasoning_trace": [f"Disease risk score: {score}/100"],
        }


# ─── ML PREDICTION ENGINE ─────────────────────────────────────────────────────
class MLPredictionEngine:
    """Integrates the 3 LightGBM models: pest classifier, recommendation, cost."""

    @staticmethod
    def _norm_crop(crop_name: str) -> str:
        return _ML_CROP_MAP.get(crop_name.lower(), "rice")

    @staticmethod
    def _norm_stage(stage: str) -> str:
        return _ML_STAGE_MAP.get(stage.lower(), "vegetative")

    @staticmethod
    def _norm_soil(soil: str) -> str:
        return _ML_SOIL_MAP.get(soil.lower(), "loamy")

    @staticmethod
    def _norm_weather(condition: str) -> str:
        c = condition.lower()
        if "rain" in c: return "rainy"
        if "cloud" in c: return "cloudy"
        return "sunny"

    @staticmethod
    def predict_pest(lifecycle, weather_today, soil_type, district="madurai", season="kharif") -> Dict:
        models = _load_ml_models()
        m = models.get("pest")
        if not m:
            return {"status": "unavailable", "reason": "Model not loaded"}
        try:
            le = m["label_encoders"]
            crop_ml = MLPredictionEngine._norm_crop(lifecycle.get("crop_name","Rice"))
            stage_ml = MLPredictionEngine._norm_stage(lifecycle["stage"])
            soil_ml  = MLPredictionEngine._norm_soil(soil_type)
            temp     = weather_today.get("temp_max", 30)
            humidity = weather_today.get("humidity_max", 60)
            rain     = weather_today.get("rainfall_mm", 5)
            wind     = weather_today.get("wind_speed", 3)

            # encode cats safely
            def safe_enc(encoder, val, default=0):
                classes = list(encoder.classes_)
                if val in classes:
                    return int(encoder.transform([val])[0])
                return default

            disease_names = list(le["disease_name"].classes_)
            disease_enc   = safe_enc(le["disease_name"], disease_names[0])
            sev_enc       = safe_enc(le["disease_severity"], "low")
            dist_enc      = safe_enc(le["district"], district.lower(), 0)
            season_enc    = safe_enc(le["season"], season.lower(), 0)
            crop_enc      = safe_enc(le["crop_name"], crop_ml)
            stage_enc     = safe_enc(le["crop_stage"], stage_ml)
            soil_enc      = safe_enc(le["soil_type"], soil_ml)

            temp_hum = temp * humidity
            rain_wind = rain * wind
            heat = max(0, temp - 30)
            sev_n = 1.0
            risk = humidity * 0.4 + temp * 0.3 + rain * 0.3

            row = np.array([[crop_enc, stage_enc, disease_enc, sev_enc, soil_enc,
                              dist_enc, season_enc, temp, humidity, rain, wind,
                              0, 0, temp_hum, rain_wind, heat, sev_n, risk]])

            probs = m["model"].predict_proba(row)[0]
            pred_idx = int(np.argmax(probs))
            pred_pest = m["class_names"][pred_idx]
            confidence = round(float(probs[pred_idx]) * 100, 1)
            all_probs = {m["class_names"][i]: round(float(p)*100,1) for i,p in enumerate(probs)}

            return {
                "status": "ok",
                "predicted_pest": pred_pest,
                "confidence_pct": confidence,
                "all_probabilities": all_probs,
                "pest_display": pred_pest.replace("_"," ").title(),
            }
        except Exception as e:
            logger.warning(f"Pest ML prediction failed: {e}")
            return {"status": "error", "reason": str(e)}

    @staticmethod
    def recommend_pesticide(lifecycle, soil_type, weather_today, predicted_pest, area_ha, budget=5000) -> Dict:
        models = _load_ml_models()
        m = models.get("recommendation")
        if not m:
            return {"status": "unavailable", "reason": "Model not loaded"}
        try:
            le = m["label_encoders"]
            crop_ml = MLPredictionEngine._norm_crop(lifecycle.get("crop_name","Rice"))
            stage_ml = MLPredictionEngine._norm_stage(lifecycle["stage"])
            soil_ml  = MLPredictionEngine._norm_soil(soil_type)
            cond_ml  = MLPredictionEngine._norm_weather(weather_today.get("condition","Sunny"))

            def safe_enc(encoder, val, default=0):
                classes = list(encoder.classes_)
                if val in classes:
                    return int(encoder.transform([val])[0])
                return default

            pest_enc  = safe_enc(le["predicted_pest"], predicted_pest.lower(), 0)
            crop_enc  = safe_enc(le["crop_name"], crop_ml)
            stage_enc = safe_enc(le["crop_stage"], stage_ml)
            soil_enc  = safe_enc(le["soil_type"], soil_ml)
            cond_enc  = safe_enc(le["weather_condition"], cond_ml)

            budget_cat = "tight" if budget < 3000 else "large" if budget > 8000 else "bpa"
            row = np.array([[pest_enc, crop_enc, stage_enc, soil_enc, cond_enc,
                              float(area_ha), float(budget),
                              1 if budget_cat=="bpa" else 0,
                              1 if budget_cat=="large" else 0,
                              1 if budget_cat=="tight" else 0,
                              1 if cond_ml=="rainy" else 0]])

            eff_scores = m["eff_model"].predict(row)[0]
            pest_prefs = m["pest_pref"].get(predicted_pest.lower(), [0,1,2,3,4])
            # Sort by effectiveness × preference
            ranked = sorted(range(len(m["pesticide_names"])),
                           key=lambda i: (eff_scores if np.isscalar(eff_scores) else 0) - (pest_prefs[i] * 0.1),
                           reverse=True)
            top_idx = ranked[0] if ranked else 0
            rec_pest = m["pesticide_names"][top_idx]
            lookup = m["pest_crop_lookup"].get((rec_pest, crop_ml), {})
            tn_banned = m.get("tn_banned", [])
            tn_restricted = m.get("tn_restricted", [])
            organic_safe = m.get("organic_safe", [])

            warnings = []
            if rec_pest in tn_banned:
                warnings.append("⛔ BANNED in Tamil Nadu")
            if rec_pest in tn_restricted:
                warnings.append("⚠️ RESTRICTED use in Tamil Nadu — get license")

            return {
                "status": "ok",
                "recommended_pesticide": rec_pest,
                "display_name": rec_pest.replace("_"," ").title(),
                "mix_ratio": lookup.get("mix_ratio", m["mix_ratios"].get(rec_pest,"—")),
                "application_method": lookup.get("application_method", m["app_methods"].get(rec_pest,"spray")),
                "waiting_period_days": lookup.get("waiting_period_days", 14),
                "is_organic": rec_pest in organic_safe,
                "tn_regulatory_warnings": warnings,
                "all_options": [
                    {"pesticide": m["pesticide_names"][i], "display": m["pesticide_names"][i].replace("_"," ").title(),
                     "preference_rank": pest_prefs[i], "organic": m["pesticide_names"][i] in organic_safe}
                    for i in pest_prefs
                ],
            }
        except Exception as e:
            logger.warning(f"Recommendation ML failed: {e}")
            return {"status": "error", "reason": str(e)}

    @staticmethod
    def analyze_cost(pesticide_name, area_ha, budget, yield_before=3.0) -> Dict:
        models = _load_ml_models()
        m = models.get("cost")
        if not m:
            return {"status": "unavailable", "reason": "Model not loaded"}
        try:
            cost_stats = {s["pesticide"]: s for s in m["cost_stats"]}
            stats = cost_stats.get(pesticide_name, list(cost_stats.values())[0])
            price_per_unit = stats["avg_price"]
            effectiveness = stats["avg_eff"]
            qty_needed = area_ha * 1.0
            total_cost = price_per_unit * qty_needed
            yield_after = yield_before + stats["avg_yield_gain"] / 1000

            # Engineered features
            cost_per_acre = total_cost / max(area_ha, 0.1)
            yield_gain = yield_after - yield_before
            yield_gain_pct = (yield_gain / max(yield_before, 0.1)) * 100
            budget_util = min(1.0, total_cost / max(budget, 1))
            affordable = 1.0 if total_cost <= budget else 0.0
            price_per_eff = price_per_unit / max(effectiveness, 0.01)
            value_score = (effectiveness * yield_gain_pct) / max(price_per_unit / 100, 0.01)
            budget_surplus = budget - total_cost
            roi_adj = stats["avg_roi"] * (1 - max(0, (total_cost - budget) / max(budget, 1)) * 0.2)
            cost_eff = yield_gain / max(total_cost / 1000, 0.01)

            pest_enc = 0
            if pesticide_name in list(m["pest_le"].classes_):
                pest_enc = int(m["pest_le"].transform([pesticide_name])[0])

            row = np.array([[pest_enc, price_per_unit, area_ha, qty_needed, total_cost,
                              float(budget), effectiveness, yield_before, yield_after,
                              cost_per_acre, yield_gain, yield_gain_pct, budget_util, affordable,
                              price_per_eff, value_score, budget_surplus, roi_adj, cost_eff]])

            roi_pred = float(m["roi_model"].predict(row)[0])
            profitable_prob = float(m["best_model"].predict_proba(row)[0][1])

            return {
                "status": "ok",
                "pesticide": pesticide_name,
                "display_name": pesticide_name.replace("_"," ").title(),
                "total_cost_inr": round(total_cost, 2),
                "cost_per_acre": round(cost_per_acre, 2),
                "predicted_roi": round(roi_pred, 3),
                "profitable_probability_pct": round(profitable_prob * 100, 1),
                "yield_gain_est_t_ha": round(yield_gain, 3),
                "budget_utilization_pct": round(budget_util * 100, 1),
                "within_budget": affordable == 1.0,
                "effectiveness_score": round(effectiveness, 3),
                "value_score": round(value_score, 2),
            }
        except Exception as e:
            logger.warning(f"Cost ML failed: {e}")
            return {"status": "error", "reason": str(e)}


# ─── RISK ENGINE ─────────────────────────────────────────────────────────────
class RiskEngine:
    @staticmethod
    def compute(lifecycle, weather_today, weather_forecast, observed_pests):
        crop_name = lifecycle.get("crop_name", "Rice")
        stage = lifecycle["stage"]
        humidity = weather_today.get("humidity_max", 60)
        temp = (weather_today.get("temp_max", 30) + weather_today.get("temp_min", 20)) / 2
        dry_days_ahead = sum(1 for d in weather_forecast if d.get("rainfall_mm", 0) < 1)

        base_disease = 15
        triggers = []
        diseases = DISEASE_RISK_DB.get(crop_name, {}).get(stage, [])
        for d in diseases:
            if humidity >= d.get("humidity_min", 85) and d.get("temp_min", 20) <= temp <= d.get("temp_max", 35):
                base_disease += 25
                triggers.append(f"{d['name']} conditions met (H:{humidity}%, T:{temp:.1f}°C)")
        for pe in (observed_pests or [])[-3:]:
            if pe.get("severity_class") in ["High","Critical"]:
                base_disease += 20
                triggers.append(f"Observed {pe.get('pest_type')} ({pe.get('severity_class')})")
        disease_score = min(100, base_disease)

        base_drought = dry_days_ahead * 8
        eto_mean = sum(d.get("eto_mm", 5) for d in weather_forecast) / 7 if weather_forecast else 5
        if eto_mean > 7: base_drought += 15
        if weather_today.get("temp_max", 30) > 38: base_drought += 20
        drought_score = min(100, base_drought)
        irr_fail_score = 10

        def level(s): return "Critical" if s>=80 else "High" if s>=60 else "Medium" if s>=35 else "Low"

        return {
            "disease_risk": {"score": disease_score, "level": level(disease_score), "triggers": triggers,
                             "mitigation_actions": ["Apply targeted fungicide","Increase field scouting","Improve drainage"]},
            "drought_risk":  {"score": drought_score, "level": level(drought_score), "triggers": [f"{dry_days_ahead} dry days ahead"],
                              "mitigation_actions": ["Prioritize irrigation","Mulch to reduce evaporation"]},
            "irrigation_failure_risk": {"score": irr_fail_score, "level": level(irr_fail_score), "triggers": [],
                                        "mitigation_actions": ["Check pump pressure","Inspect pipes"]},
            "overall_alert_level": level(max(disease_score, drought_score, irr_fail_score)),
        }


# ─── PREDICTION ENGINE ────────────────────────────────────────────────────────
class PredictionEngine:
    @staticmethod
    def compute_7d(lifecycle, water_schedule, weather_forecast, ensemble, risks):
        plan = []
        crop_name = lifecycle.get("crop_name", "Rice")

        def level(s): return "Critical" if s>=80 else "High" if s>=60 else "Medium" if s>=35 else "Low"

        for i, (dw, dweather) in enumerate(zip(water_schedule, weather_forecast)):
            fert_action = None
            if ensemble.get("apply_now") and i == 0:
                fert_action = {"apply": True, "nutrient": "NPK", "dose": ensemble["N_kg_ha"],
                               "reason": (ensemble.get("reasoning_trace") or ["Optimal"])[0]}
            pest_action = None
            if risks["disease_risk"]["score"] > 60 and i <= 2:
                pest_action = {"apply": True, "product_class": "Fungicide",
                               "reason": f"Disease risk {risks['disease_risk']['score']}/100"}
            day_disease = min(100, risks["disease_risk"]["score"] - (i * 3))
            plan.append({
                "date": dw["date"], "day_number": i+1,
                "water": {"irrigate": dw["irrigate"], "amount_mm": dw["gross_irrig_mm"],
                          "volume_m3": dw["volume_m3"], "reason": dw["anomaly"] or "ETc balance"},
                "fertilizer": fert_action, "pesticide": pest_action,
                "risk_alerts": [{"type":"Disease","level":level(day_disease),"score":day_disease}],
                "yield_note": f"⚠️ {dw['anomaly']}" if dw["anomaly"] else "✅ Optimal conditions",
            })

        water_adequacy = sum(1 for d in water_schedule if d["irrigate"]) / max(len(water_schedule), 1)
        nutrient_conf = ensemble.get("confidence", 0.8)
        risk_penalty = 1 - (risks["disease_risk"]["score"]/100*0.3) - (risks["drought_risk"]["score"]/100*0.2)
        potential = CROP_DB.get(crop_name, {}).get("max_yield_t_ha", 5.0)
        predicted = round(potential * water_adequacy * nutrient_conf * risk_penalty, 2)

        return {
            "daily_plan": plan,
            "yield_estimate": f"{max(0, predicted-0.4):.1f} – {predicted+0.3:.1f} t/ha",
            "yield_t_ha": predicted,
            "water_adequacy_factor": round(water_adequacy, 3),
            "nutrient_adequacy_factor": round(nutrient_conf, 3),
            "risk_penalty_factor": round(risk_penalty, 3),
        }


# ─── SELF CORRECTION ENGINE ───────────────────────────────────────────────────
class SelfCorrectionEngine:
    @staticmethod
    def validate_and_correct(state_dict, trace):
        made_correction = False

        def resolve_and_clamp(d, path, lo, hi):
            nonlocal made_correction
            parts = path.split(".")
            curr = d
            for i, p in enumerate(parts[:-1]):
                if "[*]" in p:
                    key = p.replace("[*]","")
                    if key in curr and isinstance(curr[key], list):
                        for item in curr[key]:
                            resolve_and_clamp(item, ".".join(parts[i+1:]), lo, hi)
                    return
                if p in curr: curr = curr[p]
                else: return
            fk = parts[-1]
            if fk in curr:
                val = curr[fk]
                if not isinstance(val, (int, float)): return
                if math.isnan(val) or math.isinf(val):
                    curr[fk] = 0
                    trace.append(f"[SELF-CORRECT] NaN/Inf at {path}")
                    made_correction = True
                elif val < lo or val > hi:
                    curr[fk] = max(lo, min(hi, val))
                    trace.append(f"[SELF-CORRECT] {path}: {val:.2f} → {curr[fk]:.2f}")
                    made_correction = True

        for path, (lo, hi) in PHYSICAL_CONSTRAINTS.items():
            resolve_and_clamp(state_dict, path, lo, hi)
        state_dict["self_corrected"] = made_correction
        return state_dict


# ─── GEO ENGINE ──────────────────────────────────────────────────────────────
class GeocoderEngine:
    @staticmethod
    def resolve(location_str):
        if not location_str: return None
        if location_str in CacheManager._GEO_CACHE:
            return CacheManager._GEO_CACHE[location_str]
        try:
            q = urllib.parse.quote(location_str)
            url = f"https://nominatim.openstreetmap.org/search?q={q}&format=json&limit=1"
            req = urllib.request.Request(url, headers={"User-Agent": "CropOS/1.0"})
            with urllib.request.urlopen(req, timeout=5) as resp:
                data = json.loads(resp.read().decode())
                if data:
                    res = (float(data[0]["lat"]), float(data[0]["lon"]))
                    CacheManager._GEO_CACHE[location_str] = res
                    return res
        except Exception as e:
            logger.error(f"Geocoding error: {e}")
        return None


# ─── CMS CONTROLLER ───────────────────────────────────────────────────────────
class CMSController:
    def __init__(self):
        self.trace = []

    def log(self, msg):
        self.trace.append(f"[{datetime.utcnow().strftime('%H:%M:%S')}] {msg}")

    def compute_state(self, input_data, weather_result=None):
        self.trace = []
        self.log("Pipeline START")

        valid, errors = ValidationEngine.validate(input_data)
        if not valid:
            self.log(f"Validation failed: {errors}")
            raise ValueError(str(errors))

        lifecycle = LifecycleEngine.compute(input_data["planting_date"], input_data["crop_name"])
        lifecycle["crop_name"] = input_data["crop_name"]
        self.log(f"Lifecycle: {lifecycle['stage']} ({lifecycle['progress_pct']}%)")

        if weather_result and weather_result.get("status") == "ok":
            forecast = weather_result["forecast"]
            today = forecast[0]
            today["condition"] = today.get("condition","Sunny")
            env = {
                "crop_name": input_data["crop_name"],
                "eto": today["eto_mm"], "rainfall_mm": today["rainfall_mm"],
                "temp": (today["temp_max"]+today["temp_min"])/2,
                "humidity": today["humidity_max"], "wind": today["wind_speed"],
                "condition": today["condition"],
            }
            weather_available = True
            self.log(f"Weather OK: ETo={today['eto_mm']}mm, Rain={today['rainfall_mm']}mm")
        else:
            forecast, env = [], {"crop_name": input_data["crop_name"]}
            weather_available = False
            self.log("[DEGRADED] Weather unavailable")

        risks = RiskEngine.compute(lifecycle, env if weather_available else {}, forecast, input_data.get("pest_events",[]))
        self.log(f"Risks: Disease={risks['disease_risk']['score']}, Drought={risks['drought_risk']['score']}")

        if weather_available:
            water = WaterIntelligenceEngine.compute(
                lifecycle, forecast, input_data["soil_type"],
                float(input_data["area_ha"]), input_data.get("irrigation_method","Drip"),
                input_data["crop_name"]
            )
        else:
            water = {"status":"degraded","reason":"Weather required"}

        nutrients = EnsembleRecommendationEngine.fertilizer_ensemble(lifecycle, input_data["soil_type"], risks)
        pesticide = EnsembleRecommendationEngine.pesticide_ensemble(lifecycle, risks, input_data.get("pest_events",[]))
        self.log(f"Nutrients: N={nutrients['N_kg_ha']} P={nutrients['P_kg_ha']} K={nutrients['K_kg_ha']}")

        if weather_available and water.get("status") != "degraded":
            forecast_plan = PredictionEngine.compute_7d(lifecycle, water["daily_schedule"], forecast, nutrients, risks)
        else:
            forecast_plan = {"status":"degraded"}

        # ML models
        ml_pest = MLPredictionEngine.predict_pest(lifecycle, env if weather_available else {}, input_data["soil_type"])
        ml_rec, ml_cost = {}, {}
        if ml_pest.get("status") == "ok":
            ml_rec = MLPredictionEngine.recommend_pesticide(
                lifecycle, input_data["soil_type"], env if weather_available else {},
                ml_pest["predicted_pest"], float(input_data["area_ha"]),
                input_data.get("farmer_budget", 5000)
            )
            if ml_rec.get("status") == "ok":
                ml_cost = MLPredictionEngine.analyze_cost(
                    ml_rec["recommended_pesticide"], float(input_data["area_ha"]),
                    input_data.get("farmer_budget", 5000)
                )
        if ml_pest.get("status") == "ok":
            self.log(f"ML Pest: {ml_pest['predicted_pest']} ({ml_pest['confidence_pct']}%)")

        state_dict = {
            "crop_id": input_data.get("id", 0), "name": input_data["crop_name"],
            "lifecycle": lifecycle, "environment": env, "water": water,
            "nutrients": nutrients, "pesticide": pesticide, "risks": risks,
            "forecast": forecast_plan, "trace": self.trace,
            "ml_pest_prediction": ml_pest, "ml_recommendation": ml_rec, "ml_cost_analysis": ml_cost,
        }
        state_dict = SelfCorrectionEngine.validate_and_correct(state_dict, self.trace)
        self.log("Pipeline COMPLETE")

        return CropState(
            crop_id=state_dict["crop_id"], name=state_dict["name"],
            lifecycle=state_dict["lifecycle"], environment=state_dict["environment"],
            water=state_dict["water"], nutrients=state_dict["nutrients"],
            protection=state_dict["pesticide"], risks=state_dict["risks"],
            forecast=state_dict["forecast"],
            ml_pest_prediction=state_dict["ml_pest_prediction"],
            ml_recommendation=state_dict["ml_recommendation"],
            ml_cost_analysis=state_dict["ml_cost_analysis"],
            trace=state_dict["trace"],
            self_corrected=state_dict.get("self_corrected", False),
            weather_status="ok" if weather_available else "degraded",
        )


# ─── BLUEPRINT ────────────────────────────────────────────────────────────────
crop_bp = Blueprint("crop", __name__)
cms = CMSController()


# ── Existing routes (unchanged) ───────────────────────────────────────────────
@crop_bp.route("/compute", methods=["POST"])
def compute():
    try:
        data = request.get_json() or {}
        state = cms.compute_state(data)
        return jsonify({"success": True, "state": asdict(state)})
    except Exception as e:
        logger.error(f"CMS failure: {e}")
        return jsonify({"success": False, "error": str(e)}), 400


@crop_bp.route("/active", methods=["GET"])
def get_active():
    return jsonify({"crops": FARM_STATE.get("crops", [])})


@crop_bp.route("/database", methods=["GET"])
def get_db():
    return jsonify({"crops": list(CROP_DB.keys())})


@crop_bp.route("/add", methods=["POST"])
def add_crop():
    data = request.get_json() or {}
    crops = FARM_STATE.get("crops", [])
    new_id = max([c.get("id", 0) for c in crops] + [0]) + 1
    data["id"] = new_id
    if "pest_events" not in data:
        data["pest_events"] = []
    crops.append(data)
    FARM_STATE["crops"] = crops
    save_farm_state()
    return jsonify({"success": True, "id": new_id})


@crop_bp.route("/delete/<int:cid>", methods=["DELETE"])
def delete_crop(cid):
    crops = FARM_STATE.get("crops", [])
    FARM_STATE["crops"] = [c for c in crops if c.get("id") != cid]
    save_farm_state()
    return jsonify({"success": True})


# ── New routes ────────────────────────────────────────────────────────────────
@crop_bp.route("/api/crop/live-analysis", methods=["GET"])
def live_analysis():
    force = request.args.get("force") == "true"
    crops = FARM_STATE.get("crops", [])
    well_level_m = FARM_STATE.get("well_level")
    well_volume_m3 = FARM_STATE.get("well_usable_volume_m3")
    farm_location = FARM_STATE.get("farm_location")
    missing_farm_data = []
    if well_level_m is None: missing_farm_data.append("well_level")
    if farm_location is None: missing_farm_data.append("farm_location")

    results, total_seasonal_need = [], 0
    today_eto, weather_status = 5.0, "ok"
    weather_forecast_7d = []

    for crop in crops:
        crop_id = crop.get("id", 0)
        cache_key = hashlib.sha256(
            f"{json.dumps(crop, sort_keys=True, default=str)}:{datetime.utcnow().date()}".encode()
        ).hexdigest()
        cached = CacheManager.get(cache_key) if not force else None

        if cached:
            state = cached
        else:
            loc = crop.get("location") or farm_location or "Tamil Nadu, India"
            try:
                lat, lon = WeatherEngine.geocode(loc)
            except:
                lat = FARM_STATE.get("lat") or 11.0
                lon = FARM_STATE.get("lon") or 78.0
            weather = WeatherEngine.fetch_forecast(lat, lon)
            state = cms.compute_state(crop, weather)
            CacheManager.set(cache_key, state)

        s = asdict(state)
        if s.get("weather_status") == "ok" and s["environment"].get("eto"):
            today_eto = s["environment"]["eto"]
            weather_status = "ok"
        elif weather_status != "degraded":
            weather_status = s.get("weather_status", "ok")

        # Build 7d forecast list for frontend (from water schedule dates + weather)
        if s["water"].get("daily_schedule") and not weather_forecast_7d:
            sched = s["water"]["daily_schedule"]
            weather_forecast_7d = [
                {"date": d["date"], "eto_mm": d["eto_mm"], "rainfall_mm": d["rain_mm"],
                 "temp_max": 35, "temp_min": 25, "condition": "Sunny"}
                for d in sched
            ]

        ws = s["water"]
        season_need = ws.get("seasonal_volume_m3", 0) if isinstance(ws, dict) else 0
        avail = well_volume_m3 or 0
        cov = min(100, (avail / max(1, season_need)) * 100) if season_need > 0 else 100

        crop_out = {
            "crop_id": crop_id,
            "crop_name": crop.get("crop_name", "Unknown"),
            "area_ha": crop.get("area_ha", 1),
            "season": crop.get("season", "Kharif"),
            "soil_type": crop.get("soil_type", "Loam"),
            "irrigation_method": crop.get("irrigation_method", "Drip"),
            "planting_date": crop.get("planting_date", ""),
            "location": crop.get("location", farm_location or ""),
            # Lifecycle
            "stage": s["lifecycle"]["stage"],
            "stage_progress_pct": s["lifecycle"]["progress_pct"],
            "age_days": s["lifecycle"]["age_days"],
            "days_remaining": s["lifecycle"]["days_remaining"],
            "harvest_date": s["lifecycle"]["harvest_date"],
            "next_stage": s["lifecycle"]["next_stage"],
            "next_stage_in_days": s["lifecycle"]["next_stage_in_days"],
            "kc_adjusted": s["lifecycle"]["kc"],
            "all_stages": s["lifecycle"].get("all_stages", []),
            "stage_index": s["lifecycle"].get("stage_index", 0),
            # Water
            "eto_today_mm": today_eto,
            "etc_today_mm": round(today_eto * s["lifecycle"]["kc"], 3),
            "daily_water_need_m3": (ws.get("daily_schedule") or [{}])[0].get("volume_m3", 0) if isinstance(ws, dict) else 0,
            "water_sufficiency": {
                "coverage_pct": round(cov, 1),
                "sufficient": cov >= 85,
                "irrigation_needed_m3": season_need,
                "available_volume_m3": avail,
                "deficit_m3": max(0, season_need - avail),
                "surplus_m3": max(0, avail - season_need),
                "taw_mm": ws.get("taw_mm") if isinstance(ws, dict) else None,
                "raw_mm": ws.get("raw_mm") if isinstance(ws, dict) else None,
                "weekly_total_m3": ws.get("weekly_total_m3", 0) if isinstance(ws, dict) else 0,
                "status": "Sufficient" if cov >= 85 else "At Risk" if cov >= 60 else "Critical",
                "daily_schedule": ws.get("daily_schedule", []) if isinstance(ws, dict) else [],
                "anomalies": ws.get("anomalies", []) if isinstance(ws, dict) else [],
                "irrigation_efficiency": ws.get("irrigation_efficiency", 0.7) if isinstance(ws, dict) else 0.7,
                "explanation": ws.get("explanation", "") if isinstance(ws, dict) else "",
            },
            # Yield
            "yield_prediction": {
                "predicted_yield_t_ha": s["forecast"].get("yield_t_ha", 0) if isinstance(s["forecast"], dict) else 0,
                "yield_range": s["forecast"].get("yield_estimate","—") if isinstance(s["forecast"], dict) else "—",
                "max_potential_t_ha": CROP_DB.get(crop.get("crop_name","Rice"),{}).get("max_yield_t_ha", 5.0),
                "water_adequacy": s["forecast"].get("water_adequacy_factor",0) if isinstance(s["forecast"], dict) else 0,
                "nutrient_adequacy": s["forecast"].get("nutrient_adequacy_factor",0) if isinstance(s["forecast"], dict) else 0,
                "risk_penalty": s["forecast"].get("risk_penalty_factor",1) if isinstance(s["forecast"], dict) else 1,
            },
            # Intelligence
            "ensemble_fertilizer": s["nutrients"],
            "ensemble_pesticide": s["protection"],
            "risks": s["risks"],
            # ML results
            "ml_pest_prediction": s.get("ml_pest_prediction", {}),
            "ml_recommendation": s.get("ml_recommendation", {}),
            "ml_cost_analysis": s.get("ml_cost_analysis", {}),
            # 7-day plan
            "forecast_7d": s["forecast"].get("daily_plan", []) if isinstance(s["forecast"], dict) else [],
            # Misc
            "pest_events": crop.get("pest_events", []),
            "self_corrected": s.get("self_corrected", False),
            "trace": s["trace"],
            "weather_status": s.get("weather_status", "ok"),
        }
        results.append(crop_out)
        total_seasonal_need += season_need

    overall_cov = min(100, ((well_volume_m3 or 0) / max(1, total_seasonal_need)) * 100) if total_seasonal_need > 0 else 100

    return jsonify({
        "success": True,
        "crops": results,
        "well_level_m": well_level_m,
        "well_usable_volume_m3": well_volume_m3,
        "total_irrigation_needed_m3": round(total_seasonal_need, 1),
        "overall_coverage_pct": round(overall_cov, 1),
        "overall_sufficient": overall_cov >= 85,
        "eto_today_mm": today_eto,
        "weather_forecast_7d": weather_forecast_7d,
        "computed_at": datetime.utcnow().isoformat(),
        "next_refresh_sec": 3600,
        "weather_status": weather_status,
        "missing_farm_data": missing_farm_data,
    })


@crop_bp.route("/api/crop/registered-crops", methods=["GET"])
def registered_crops():
    return jsonify({"crops": FARM_STATE.get("crops", [])})


@crop_bp.route("/api/crop/crop-details", methods=["GET"])
def get_crop_details():
    return jsonify({
        "soil_types": [k for k in SOIL_WHC if k != "_default"],
        "irrigation_methods": ["Drip","Sprinkler","Furrow","Flood"],
        "crop_list": list(CROP_DB.keys()),
    })


@crop_bp.route("/api/crop/crop-details", methods=["POST"])
def post_crop_details():
    data = request.get_json() or {}
    cid = data.get("crop_id")
    crops = FARM_STATE.get("crops", [])
    errors = []
    if data.get("soil_type") not in SOIL_WHC: errors.append("Invalid soil type")
    try:
        if float(data.get("area_ha", 0)) <= 0: errors.append("Area must be positive")
    except: errors.append("Area must be a number")
    if data.get("irrigation_method") not in ["Drip","Sprinkler","Furrow","Flood"]: errors.append("Invalid irrigation method")
    try: datetime.strptime(data.get("planting_date",""), "%Y-%m-%d")
    except: errors.append("Invalid date format (YYYY-MM-DD)")
    if errors: return jsonify({"success": False, "errors": errors}), 400

    updated = False
    for c in crops:
        if c.get("id") == cid:
            c.update({
                "crop_name": data.get("name", c.get("crop_name")),
                "soil_type": data.get("soil_type"),
                "planting_date": data.get("planting_date"),
                "area_ha": float(data.get("area_ha")),
                "irrigation_method": data.get("irrigation_method"),
            })
            updated = True
            break
    if updated:
        FARM_STATE["crops"] = crops
        save_farm_state()
        CacheManager.invalidate(cid)
        return jsonify({"success": True, "crop_id": cid})
    return jsonify({"success": False, "error": "Crop not found"}), 404


@crop_bp.route("/api/crop/knn-match", methods=["POST"])
def knn_match():
    data = request.get_json() or {}
    try:
        wq  = float(data.get("water_req_mm", 500))
        kcq = float(data.get("kc_mid", 1.0))
        dq  = float(data.get("total_days", 120))
    except:
        return jsonify({"success": False, "error": "Invalid numeric inputs"}), 400

    max_w  = max(c["water_req_mm"] for c in CROP_DB.values())
    max_kc = max(c["kc_mid"] for c in CROP_DB.values())
    max_d  = max(c["duration_days"] for c in CROP_DB.values())
    fq = np.array([wq/max_w, kcq/max_kc, dq/max_d])
    norm_q = np.linalg.norm(fq)

    matches = []
    for name, c in CROP_DB.items():
        fc = np.array([c["water_req_mm"]/max_w, c["kc_mid"]/max_kc, c["duration_days"]/max_d])
        norm_c = np.linalg.norm(fc)
        sim = float(np.dot(fq, fc) / (norm_q * norm_c + 1e-9))
        matches.append({
            "name": name, "similarity_pct": round(sim*100, 1),
            "water_req_mm": c["water_req_mm"], "kc_mid": c["kc_mid"],
            "duration_days": c["duration_days"],
            "profit_per_ha": CROP_PROFIT_DB.get(name, 40000),
            "soil_compatible": True,
        })
    matches.sort(key=lambda x: x["similarity_pct"], reverse=True)
    return jsonify({"matches": matches[:5]})


@crop_bp.route("/api/crop/<int:cid>/pest-event", methods=["POST"])
def post_pest_event(cid):
    data = request.get_json() or {}
    crops = FARM_STATE.get("crops", [])
    target = next((c for c in crops if c.get("id") == cid), None)
    if not target:
        return jsonify({"success": False, "error": "Crop not found"}), 404

    pest_type = data.get("pest_type","")
    try: coverage = float(data.get("coverage_pct", 0))
    except: coverage = 0.0
    if not pest_type or not (0 <= coverage <= 100):
        return jsonify({"success": False, "error": "Invalid pest data"}), 400

    stage_mult = {"Sowing":0.5,"Germination":0.7,"Vegetative":1.0,"Flowering":1.5,"Grain Fill":1.3,"Maturity":0.8}
    try:
        state = cms.compute_state(target)
        stage = state.lifecycle["stage"]
    except:
        stage = "Vegetative"

    mult = stage_mult.get(stage, 1.0)
    base_score = 90 if coverage >= 60 else 70 if coverage >= 30 else 45 if coverage >= 10 else 20
    score = min(100, round(base_score * mult))
    lvl = "Critical" if score>=80 else "High" if score>=60 else "Medium" if score>=35 else "Low"
    damage = round((score/100) * (coverage/100) * 40, 1)
    reco = ("Immediate chemical intervention required" if lvl=="Critical" else
            "Apply targeted pesticide within 48 hours" if lvl=="High" else
            "Monitor closely, apply biopesticide if spreading")

    event = {
        "pest_type": pest_type, "coverage_pct": coverage,
        "pest_count": data.get("pest_count", 0), "notes": data.get("notes",""),
        "date": datetime.utcnow().isoformat(), "severity_score": score,
        "severity_class": lvl, "estimated_damage_pct": damage, "stage_at_report": stage,
    }
    if "pest_events" not in target:
        target["pest_events"] = []
    target["pest_events"].append(event)
    FARM_STATE["crops"] = crops
    save_farm_state()
    CacheManager.invalidate(cid)
    return jsonify({"success": True, "pest_event": event, "recommendation": reco})