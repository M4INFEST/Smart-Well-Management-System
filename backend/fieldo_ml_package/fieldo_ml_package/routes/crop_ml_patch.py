"""
routes/crop_ml_patch.py
=======================
ML Integration patch for crop.py
Adds/replaces these functions in crop.py:
  • _ml_predict_all()          — main ML call (replaces _aquacrop_yield)
  • _aquacrop_yield_ml()       — drop-in replacement for _aquacrop_yield
  • /ml-prediction  (GET)      — new endpoint, direct ML access
  • /ml-health      (GET)      — model status endpoint

HOW TO INTEGRATE:
1. Copy  models/ml_engine.py  into your  models/  folder
2. Copy  models/ml/           (all .pkl and .json) into  models/ml/
3. Add at top of routes/crop.py:
       from routes.crop_ml_patch import *
       from models.ml_engine import ml_engine
4. Replace _aquacrop_yield calls with _aquacrop_yield_ml

OR (simpler): just replace your crop.py with crop_full_ml.py (provided separately)
"""

from __future__ import annotations

import logging
import math
from datetime import datetime
from typing import Any, Dict, Optional

from flask import Blueprint, jsonify, request

logger = logging.getLogger("crop_ml_patch")

# ─── Lazy import ml_engine (won't crash if not installed) ─────────────────────
def _get_ml_engine():
    try:
        from models.ml_engine import ml_engine
        return ml_engine
    except ImportError:
        logger.warning("ml_engine not found — ML predictions unavailable, using physics fallback")
        return None


def _ml_predict_all(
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
    year:           int     = None,
    extra:          dict    = None,
) -> dict:
    """
    Central ML prediction call. Returns combined dict with
    yield / water / pest_risk / price predictions.
    Falls back gracefully if models not loaded.
    """
    if year is None:
        year = datetime.now().year

    engine = _get_ml_engine()
    if engine is None:
        return {"ml_available": False}

    try:
        result = engine.predict_all(
            crop_name=crop_name,
            soil_type=soil_type,
            area_ha=area_ha,
            stage=stage,
            days_elapsed=days_elapsed,
            days_remaining=days_remaining,
            well_level_m=well_level_m,
            well_diameter_m=well_diameter_m,
            irr_method=irr_method,
            district=district,
            season=season,
            eta_ratio=eta_ratio,
            year=year,
            extra=extra or {},
        )
        result["ml_available"] = True
        return result
    except Exception as e:
        logger.error(f"_ml_predict_all failed for {crop_name}: {e}")
        return {"ml_available": False, "error": str(e)}


def _aquacrop_yield_ml(
    crop_name:  str,
    crop_db:    dict,
    stage:      str,
    eta_ratio:  float,
    soil_name:  str     = "Loam",
    uid:        str     = "unknown",
    # NEW params passed from live_analysis context
    area_ha:    float   = 1.0,
    days_elapsed:   int = 30,
    days_remaining: int = 90,
    well_level_m:   float = 8.5,
    well_diameter_m:float = 2.0,
    irr_method: str     = "Drip",
    district:   str     = "Default",
    season:     str     = "Kharif",
    extra:      dict    = None,
) -> dict:
    """
    Drop-in replacement for _aquacrop_yield in crop.py.
    Uses ML model when available, falls back to AquaCrop physics.

    Usage in crop.py — replace:
        yield_pred = _aquacrop_yield(crop_name, crop_db, stage, eta_ratio, soil_name, uid)
    With:
        yield_pred = _aquacrop_yield_ml(
            crop_name, crop_db, stage, eta_ratio, soil_name, uid,
            area_ha=area_ha, days_elapsed=stage_info.get("age_days",30),
            days_remaining=days_left, well_level_m=FARM_STATE.get("current_water_level",8.5),
            well_diameter_m=FARM_STATE.get("well_diameter",2.0),
            irr_method=irr_method, district=district, season=_season(datetime.utcnow()),
        )
    """
    extra = extra or {}

    ml = _ml_predict_all(
        crop_name=crop_name,
        soil_type=soil_name,
        area_ha=area_ha,
        stage=stage,
        days_elapsed=days_elapsed,
        days_remaining=days_remaining,
        well_level_m=well_level_m,
        well_diameter_m=well_diameter_m,
        irr_method=irr_method,
        district=district,
        season=season,
        eta_ratio=eta_ratio,
        extra=extra,
    )

    if ml.get("ml_available") and "yield" in ml:
        y = ml["yield"]
        # Add fields expected by existing crop.py code
        return {
            # Core (matches original _aquacrop_yield output shape)
            "predicted_yield_t_ha":     y.get("yield_t_ha", 0),
            "max_potential_t_ha":       y.get("max_potential_t_ha", 0),
            "calibrated_yield_t_ha":    y.get("yield_t_ha", 0),
            "yield_attainment_pct":     y.get("yield_attainment_pct", 0),
            "yield_gap_pct":            y.get("yield_gap_pct", 0),
            "soil_yield_factor":        y.get("soil_yield_factor", 0.75),
            "calibration_factor":       1.0,
            "yield_confidence":         y.get("confidence", "medium"),
            "water_productivity_kg_m3": y.get("water_productivity_kg_m3", 0),
            "income_at_msp_inr":        y.get("income_at_msp_inr", 0),
            "break_even_yield_t_ha":    y.get("break_even_yield_t_ha", 0),
            "stage_risk_note":          y.get("stage_risk_note", ""),
            "eta_ratio":                eta_ratio,
            "ky_factor":                0.8,
            "harvest_index":            crop_db.get("harvest_index", 0.45),
            "biomass_kg_ha":            crop_db.get("biomass_kg_ha", 7000),
            "net_profit_estimate_inr":  y.get("net_profit_estimate_inr", 0),
            "yield_per_acre":           y.get("yield_per_acre", 0),
            # ML extras
            "ml_source":                y.get("source", "fallback"),
            "ml_active":                True,
            "water_ml":                 ml.get("water", {}),
            "pest_ml":                  ml.get("pest_risk", {}),
            "price_ml":                 ml.get("price", {}),
        }

    # ─── Physics fallback (original AquaCrop logic) ────────────────────────
    logger.info(f"Using physics fallback for {crop_name} yield")
    KY = {
        "Rice":       {"Sowing":0.20,"Germination":0.25,"Vegetative":0.55,"Flowering":1.10,"Grain Fill":0.80,"Maturity":0.35,"Harvest":0.10},
        "Wheat":      {"Sowing":0.20,"Germination":0.20,"Vegetative":0.50,"Flowering":1.05,"Grain Fill":0.90,"Maturity":0.30,"Harvest":0.10},
        "Sugarcane":  {"Sowing":0.40,"Germination":0.40,"Vegetative":0.80,"Flowering":0.60,"Grain Fill":0.70,"Maturity":0.50,"Harvest":0.20},
        "Cotton":     {"Sowing":0.20,"Germination":0.30,"Vegetative":0.50,"Flowering":1.10,"Grain Fill":0.85,"Maturity":0.40,"Harvest":0.15},
        "Maize":      {"Sowing":0.20,"Germination":0.25,"Vegetative":0.40,"Flowering":1.20,"Grain Fill":1.00,"Maturity":0.50,"Harvest":0.15},
    }
    SOIL_YIELD_FACTOR = {
        ("Rice","Clay"):1.00,("Rice","Clay Loam"):0.92,("Rice","Loam"):0.80,("Rice","Sandy Loam"):0.55,
        ("Wheat","Loam"):1.00,("Wheat","Clay Loam"):0.90,("Wheat","Sandy Loam"):0.75,
    }
    MSP = {"Rice":2369,"Wheat":2585,"Maize":2265,"Sugarcane":340,"Cotton":7521,"Groundnut":7263,
           "Pulses":6500,"Sorghum":3371,"Sunflower":7280,"Vegetables":1800,"Ragi":4290,
           "Banana":1200,"Turmeric":7000,"Coconut":3200,"Other":2000}
    COSTS = {"Rice":65000,"Wheat":45000,"Maize":35000,"Sugarcane":120000,"Cotton":80000,
             "Groundnut":45000,"Pulses":25000,"Sorghum":22000,"Sunflower":28000,"Vegetables":60000,
             "Ragi":18000,"Banana":130000,"Turmeric":85000,"Coconut":40000,"Other":30000}

    ky_map    = KY.get(crop_name, KY.get("Wheat", {}))
    ky_val    = ky_map.get(stage, 0.8)
    HI        = crop_db.get("harvest_index", 0.45)
    B         = float(crop_db.get("biomass_kg_ha", 15000))
    Ymax      = HI * B
    syf       = SOIL_YIELD_FACTOR.get((crop_name, soil_name), 0.75)
    safe_eta  = min(1.0, max(0.0, eta_ratio))
    Ya_kg     = max(0, Ymax * syf * (1 - ky_val * (1 - safe_eta)))
    wp_mm     = float(crop_db.get("water_req_mm", 500))
    msp       = MSP.get(crop_name, 2000)
    input_cost= COSTS.get(crop_name, 30000)
    income    = round(Ya_kg / 100 * msp, 0)
    break_ev  = input_cost / (msp * 10) if msp > 0 else 0

    return {
        "predicted_yield_t_ha":     round(Ya_kg / 1000, 3),
        "max_potential_t_ha":       round(Ymax / 1000, 3),
        "calibrated_yield_t_ha":    round(Ya_kg / 1000, 3),
        "yield_attainment_pct":     round(Ya_kg / max(Ymax, 1) * 100, 1),
        "yield_gap_pct":            round((1 - Ya_kg / max(Ymax, 1)) * 100, 1),
        "soil_yield_factor":        round(syf, 2),
        "calibration_factor":       1.0,
        "yield_confidence":         "physics_fallback",
        "water_productivity_kg_m3": round(Ya_kg / (wp_mm * 10) if wp_mm > 0 else 0, 2),
        "income_at_msp_inr":        income,
        "break_even_yield_t_ha":    round(break_ev, 2),
        "stage_risk_note":          f"{stage} — Ky={ky_val}",
        "eta_ratio":                round(safe_eta, 3),
        "ky_factor":                ky_val,
        "harvest_index":            HI,
        "biomass_kg_ha":            B,
        "net_profit_estimate_inr":  round(income - input_cost * area_ha, 0),
        "yield_per_acre":           round(Ya_kg / 1000 / 2.47, 3),
        "ml_source":                "physics_fallback",
        "ml_active":                False,
    }


# ─── New Flask endpoints (register via blueprint or add directly) ──────────────
ml_bp = Blueprint("crop_ml", __name__)


@ml_bp.route("/ml-prediction", methods=["GET", "POST"])
def ml_prediction_endpoint():
    """Direct ML prediction endpoint. GET or POST."""
    data = request.get_json() if request.method == "POST" else {}
    if not data:
        data = request.args.to_dict()

    crop_name  = data.get("crop_name", data.get("crop", "Rice"))
    soil_type  = data.get("soil_type", data.get("soil", "Loam"))
    area_ha    = float(data.get("area_ha", 1.0))
    stage      = data.get("stage", "Vegetative")
    days_el    = int(data.get("days_elapsed", 30))
    days_rem   = int(data.get("days_remaining", 90))
    well_lv    = float(data.get("well_level_m", 8.5))
    well_diam  = float(data.get("well_diameter_m", 2.0))
    irr        = data.get("irr_method", data.get("irrigation_method", "Drip"))
    district   = data.get("district", "Coimbatore")
    season     = data.get("season", "Kharif")
    eta        = float(data.get("eta_ratio", 0.8))
    year       = int(data.get("year", datetime.now().year))

    result = _ml_predict_all(
        crop_name=crop_name, soil_type=soil_type, area_ha=area_ha,
        stage=stage, days_elapsed=days_el, days_remaining=days_rem,
        well_level_m=well_lv, well_diameter_m=well_diam,
        irr_method=irr, district=district, season=season,
        eta_ratio=eta, year=year,
    )
    return jsonify(result)


@ml_bp.route("/ml-health", methods=["GET"])
def ml_health():
    """ML model health check."""
    engine = _get_ml_engine()
    if engine is None:
        return jsonify({"status": "unavailable", "reason": "ml_engine not importable"}), 503
    health = engine.health_check()
    status = "ok" if health["initialized"] and not health["load_error"] else "degraded"
    return jsonify({"status": status, **health})
