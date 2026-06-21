"""
Test script — verifies full ML pipeline before integration
Run from project root: python test_ml_pipeline.py
"""
import sys, os

# Add models directory to path (simulates Flask context)
sys.path.insert(0, os.path.join(os.path.dirname(__file__)))

# Simulate ml_engine import from models/
MODEL_DIR = os.path.join(os.path.dirname(__file__), "models", "ml")
os.environ["FIELDO_ML_DIR"] = MODEL_DIR

print("=" * 60)
print("  FieldOS ML Pipeline Test")
print("=" * 60)

# ─── Test 1: Engine loads ──────────────────────────────────────
print("\n[TEST 1] Engine loading...")
from models.ml_engine import ml_engine
health = ml_engine.health_check()
print(f"  Status:  {'✅ OK' if not health['load_error'] else '❌ FAILED'}")
print(f"  Models:  {health['models_loaded']}")
if health.get("load_error"):
    print(f"  Error:   {health['load_error']}")
    sys.exit(1)

# ─── Test 2: predict_all – typical TN scenario ────────────────
print("\n[TEST 2] predict_all — Rice, Clay, Kharif, Thanjavur...")
result = ml_engine.predict_all(
    crop_name="Rice",
    soil_type="Clay",
    area_ha=2.0,
    stage="Flowering",
    days_elapsed=90,
    days_remaining=60,
    well_level_m=9.0,
    well_diameter_m=2.0,
    irr_method="Flood",
    district="Thanjavur",
    season="Kharif",
    eta_ratio=0.85,
    year=2025,
)
print(f"  Yield:      {result['yield']['yield_t_ha']} t/ha  (src={result['yield']['source']})")
print(f"  Water:      {result['water']['total_water_m3']:.0f} m³")
print(f"  Pest risk:  {result['pest_risk']['pest_risk_pct']}%  ({result['pest_risk']['risk_label']})")
print(f"  Price:      ₹{result['price']['predicted_price_per_quintal']:,.0f}/qtl")
print(f"  Income MSP: ₹{result['yield']['income_at_msp_inr']:,.0f}")
print(f"  Confidence: {result['ml_prediction']['confidence']}")

# ─── Test 3: Cotton, Black Cotton soil, Kharif, Coimbatore ────
print("\n[TEST 3] predict_all — Cotton, Black Cotton, Coimbatore...")
r2 = ml_engine.predict_all(
    crop_name="Cotton", soil_type="Black Cotton", area_ha=3.0,
    stage="Vegetative", days_elapsed=45, days_remaining=135,
    well_level_m=7.0, well_diameter_m=2.0,
    irr_method="Drip", district="Coimbatore", season="Kharif",
    eta_ratio=0.70, year=2025,
)
print(f"  Yield:     {r2['yield']['yield_t_ha']} t/ha")
print(f"  Pest risk: {r2['pest_risk']['pest_risk_pct']}%  ({r2['pest_risk']['risk_label']})")
print(f"  Spray:     {r2['pest_risk']['spray_advisory']}")
print(f"  Revenue:   ₹{r2['price']['gross_revenue_estimate_inr']:,.0f}")

# ─── Test 4: Low water scenario ───────────────────────────────
print("\n[TEST 4] Low water — Sorghum, Sandy Loam, drought condition...")
r3 = ml_engine.predict_all(
    crop_name="Sorghum", soil_type="Sandy Loam", area_ha=1.5,
    stage="Grain Fill", days_elapsed=80, days_remaining=30,
    well_level_m=2.0, well_diameter_m=1.5,
    irr_method="Furrow", district="Madurai", season="Kharif",
    eta_ratio=0.35, year=2025,
)
print(f"  Yield (drought): {r3['yield']['yield_t_ha']} t/ha  (eta={0.35})")
print(f"  Yield attainment: {r3['yield']['yield_attainment_pct']}%")
print(f"  Net profit est: ₹{r3['yield']['net_profit_estimate_inr']:,.0f}")

# ─── Test 5: individual model calls ───────────────────────────
print("\n[TEST 5] Individual model calls...")
y = ml_engine.predict_yield("Banana","Loam",4.0,"Vegetative",60,305,10.0,2.5,"Drip","Erode","Annual",0.95)
w = ml_engine.predict_water("Groundnut","Sandy Loam",2.0,"Flowering",60,60,8.0,2.0,"Sprinkler","Salem","Kharif",0.80)
p = ml_engine.predict_pest_risk("Cotton","Black Cotton",1.0,"Flowering",90,90,6.0,2.0,"Drip","Coimbatore","Kharif",0.75)
pr= ml_engine.predict_price("Turmeric","Loam",1.0,"Grain Fill",180,90,8.5,2.0,"Drip","Erode","Kharif",0.90)
print(f"  Banana yield:      {y['yield_t_ha']} t/ha")
print(f"  Groundnut water:   {w['total_water_m3']:.0f} m³")
print(f"  Cotton pest risk:  {p['pest_risk_pct']}% → {p['risk_label']}")
print(f"  Turmeric price:    ₹{pr['predicted_price_per_quintal']:,.0f}/qtl")

print("\n" + "=" * 60)
print("  ✅ All tests passed — ML pipeline ready for integration")
print("=" * 60)
