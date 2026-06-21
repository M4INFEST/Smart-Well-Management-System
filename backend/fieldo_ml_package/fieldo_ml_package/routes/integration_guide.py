"""
INTEGRATION GUIDE — crop.py ML Upgrade
=======================================
This file shows EXACTLY what to change in your existing crop.py.
Apply changes in order. Each section is clearly marked.

STEP 1: Add imports at top of crop.py (after existing imports)
STEP 2: Replace _aquacrop_yield calls in live_analysis
STEP 3: Replace _aquacrop_yield calls in yield_prediction endpoint
STEP 4: Add ml_bp registration in app.py
"""

# ═══════════════════════════════════════════════════════════════
# STEP 1 — Add these imports at top of routes/crop.py
# (after: from models.algorithms import ...)
# ═══════════════════════════════════════════════════════════════

IMPORT_BLOCK = """
# ─── ML Engine Integration ────────────────────────────────────
try:
    from models.ml_engine import ml_engine as _ML_ENGINE
    _ML_AVAILABLE = True
except ImportError:
    _ML_ENGINE = None
    _ML_AVAILABLE = False
    logger.warning("MLEngine not found — using physics fallback for yield/water/pest/price")
"""

# ═══════════════════════════════════════════════════════════════
# STEP 2 — Replace _aquacrop_yield with this new function
# Add this function to crop.py (replace or add after _aquacrop_yield)
# ═══════════════════════════════════════════════════════════════

AQUACROP_ML_FUNCTION = '''
def _aquacrop_yield_ml(
    crop_name:      str,
    crop_db:        dict,
    stage:          str,
    eta_ratio:      float,
    soil_name:      str   = "Loam",
    uid:            str   = "unknown",
    area_ha:        float = 1.0,
    days_elapsed:   int   = 30,
    days_remaining: int   = 90,
    well_level_m:   float = 8.5,
    well_diameter_m:float = 2.0,
    irr_method:     str   = "Drip",
    district:       str   = "Default",
    season:         str   = "Kharif",
    extra:          dict  = None,
) -> dict:
    """ML-powered yield prediction — drops in for _aquacrop_yield."""
    extra = extra or {}

    if _ML_AVAILABLE and _ML_ENGINE:
        try:
            result = _ML_ENGINE.predict_all(
                crop_name=crop_name, soil_type=soil_name,
                area_ha=area_ha, stage=stage,
                days_elapsed=days_elapsed, days_remaining=days_remaining,
                well_level_m=well_level_m, well_diameter_m=well_diameter_m,
                irr_method=irr_method, district=district, season=season,
                eta_ratio=eta_ratio, year=datetime.utcnow().year, extra=extra,
            )
            if "yield" in result:
                y = result["yield"]
                # Preserve all legacy keys + add new ML keys
                return {
                    "predicted_yield_t_ha":     y.get("yield_t_ha", 0),
                    "max_potential_t_ha":        y.get("max_potential_t_ha", 0),
                    "calibrated_yield_t_ha":     y.get("yield_t_ha", 0),
                    "yield_attainment_pct":      y.get("yield_attainment_pct", 0),
                    "yield_gap_pct":             y.get("yield_gap_pct", 0),
                    "soil_yield_factor":         y.get("soil_yield_factor", 0.75),
                    "calibration_factor":        1.0,
                    "yield_confidence":          y.get("confidence", "high"),
                    "water_productivity_kg_m3":  y.get("water_productivity_kg_m3", 0),
                    "income_at_msp_inr":         y.get("income_at_msp_inr", 0),
                    "break_even_yield_t_ha":     y.get("break_even_yield_t_ha", 0),
                    "stage_risk_note":           y.get("stage_risk_note", ""),
                    "eta_ratio":                 round(eta_ratio, 3),
                    "ky_factor":                 0.8,
                    "harvest_index":             crop_db.get("harvest_index", 0.45),
                    "biomass_kg_ha":             crop_db.get("biomass_kg_ha", 7000),
                    "net_profit_estimate_inr":   y.get("net_profit_estimate_inr", 0),
                    "yield_per_acre":            y.get("yield_per_acre", 0),
                    # ML extra predictions (attached so live_analysis can use them)
                    "_ml_water":                 result.get("water", {}),
                    "_ml_pest":                  result.get("pest_risk", {}),
                    "_ml_price":                 result.get("price", {}),
                    "_ml_source":                "xgboost_lgbm",
                    "_ml_active":                True,
                }
        except Exception as e:
            logger.warning(f"MLEngine predict_all failed for {crop_name}: {e}")

    # Physics fallback (original _aquacrop_yield logic kept intact)
    return _aquacrop_yield(crop_name, crop_db, stage, eta_ratio, soil_name, uid)
'''

# ═══════════════════════════════════════════════════════════════
# STEP 3 — In live_analysis(), replace:
#
#   yield_pred = _aquacrop_yield(
#       crop_name=crop_name, crop_db=crop_db, stage=stage_info["stage"],
#       eta_ratio=eta_ratio, soil_name=soil_name, uid=uid,
#   )
#
# WITH:
# ═══════════════════════════════════════════════════════════════

LIVE_ANALYSIS_REPLACEMENT = '''
        yield_pred = _aquacrop_yield_ml(
            crop_name=crop_name,
            crop_db=crop_db,
            stage=stage_info["stage"],
            eta_ratio=eta_ratio,
            soil_name=soil_name,
            uid=uid,
            # NEW context params
            area_ha=area_ha,
            days_elapsed=int(stage_info.get("age_days", 30)),
            days_remaining=days_left,
            well_level_m=FARM_STATE.get("current_water_level", 8.5),
            well_diameter_m=FARM_STATE.get("well_diameter", 2.0),
            irr_method=irr_method,
            district=district,
            season=_season(datetime.utcnow()),
        )

        # ─── Pull ML-enhanced pest risk and price ─────────────────────
        pest_ml   = yield_pred.pop("_ml_pest",  {})
        price_ml  = yield_pred.pop("_ml_price", {})
        water_ml  = yield_pred.pop("_ml_water", {})
        ml_active = yield_pred.pop("_ml_active", False)
        ml_source = yield_pred.pop("_ml_source", "physics")

        # Attach ML extras to the result dict (added after existing results.append block)
        # These will show in the API response as extra fields on each crop:
        ml_extras = {
            "ml_active":       ml_active,
            "ml_source":       ml_source,
            "ml_pest_risk":    pest_ml  if pest_ml  else None,
            "ml_price":        price_ml if price_ml else None,
            "ml_water":        water_ml if water_ml else None,
        }
'''

# ═══════════════════════════════════════════════════════════════
# STEP 4 — In live_analysis(), add ml_extras to the results.append(...) dict
# Find the results.append({ ... }) block and add at the end:
#
#   **ml_extras,   ← add this line
#
# ═══════════════════════════════════════════════════════════════

RESULTS_APPEND_ADDITION = """
# Inside results.append({...}), add at the end:
"ml_active":    ml_active,
"ml_source":    ml_source,
"ml_pest_risk": pest_ml  if pest_ml  else None,
"ml_price":     price_ml if price_ml else None,
"ml_water_pred":water_ml if water_ml else None,
"""

# ═══════════════════════════════════════════════════════════════
# STEP 5 — In yield_prediction endpoint, replace:
#
#   result = _aquacrop_yield(crop_name, crop_db, stage["stage"], eta_ratio, soil_name, uid)
#
# WITH:
# ═══════════════════════════════════════════════════════════════

YIELD_ENDPOINT_REPLACEMENT = '''
    result = _aquacrop_yield_ml(
        crop_name=crop_name,
        crop_db=crop_db,
        stage=stage["stage"],
        eta_ratio=eta_ratio,
        soil_name=soil_name,
        uid=uid,
        area_ha=area_ha,
        days_elapsed=int(stage.get("age_days", 30)),
        days_remaining=int(stage.get("days_remaining_in_crop", 30)),
        well_level_m=FARM_STATE.get("current_water_level", 8.5),
        well_diameter_m=FARM_STATE.get("well_diameter", 2.0),
        irr_method=det.get("irrigation_method", "Drip") if "det" in dir() else "Drip",
        district=FARM_STATE.get("farm_profile", {}).get("location", "Default"),
        season=_season(datetime.utcnow()),
    )
    # Remove internal ML keys before returning
    result.pop("_ml_water", None)
    result.pop("_ml_pest", None)
    result.pop("_ml_price", None)
    result.pop("_ml_source", None)
    result.pop("_ml_active", None)
'''

# ═══════════════════════════════════════════════════════════════
# STEP 6 — In app.py, register the ML blueprint
# Add after existing blueprint registrations:
# ═══════════════════════════════════════════════════════════════

APP_PY_ADDITION = """
# ML endpoints (add alongside existing crop_bp registration)
from routes.crop_ml_patch import ml_bp
app.register_blueprint(ml_bp, url_prefix='/api/crop')
# This adds:  GET/POST  /api/crop/ml-prediction
#             GET       /api/crop/ml-health
"""

# ═══════════════════════════════════════════════════════════════
# STEP 7 — New /ai-recommendation uses ML price predictions
# In _optimize_crop_plan_lp, replace profits calculation:
# ═══════════════════════════════════════════════════════════════

LP_ML_PRICE = """
# Inside _optimize_crop_plan_lp, replace:
#   price = CROP_PRICES.get(crop["name"],{}).get("msp_per_quintal",2000)
# With ML-predicted price if available:

if _ML_AVAILABLE and _ML_ENGINE:
    try:
        pres = _ML_ENGINE.predict_price(
            crop_name=crop["name"], soil_type=soil_norm, area_ha=total_area_ha,
            stage="Vegetative", days_elapsed=30, days_remaining=90,
            well_level_m=8.5, well_diameter_m=2.0,
            irr_method="Drip", district=district, season=season,
            eta_ratio=0.85, year=datetime.now().year,
        )
        price = float(pres.get("predicted_price_per_quintal", 0)) or float(CROP_PRICES.get(crop["name"],{}).get("msp_per_quintal",2000))
    except Exception:
        price = float(CROP_PRICES.get(crop["name"],{}).get("msp_per_quintal",2000))
else:
    price = float(CROP_PRICES.get(crop["name"],{}).get("msp_per_quintal",2000))
"""

print("Integration guide loaded — see STEP 1-7 above")
print("Files needed in your project:")
print("  models/ml_engine.py         (from fieldo_ml/models/ml_engine.py)")
print("  models/ml/yield_model.pkl   (and all other .pkl + .json)")
print("  routes/crop_ml_patch.py     (from fieldo_ml/routes/crop_ml_patch.py)")
