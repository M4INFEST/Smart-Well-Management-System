"""
FieldOS AI — Tamil Nadu Agricultural Dataset Generator
Generates 500,000+ realistic records for 4 ML models:
  1. Yield Prediction Model
  2. Water Requirement Model
  3. Pest Risk Model
  4. Price Prediction Model
Based on real TN agri conditions, soil science, FAO-56, TNAU data.
"""

import numpy as np
import pandas as pd
import os
import time

np.random.seed(2025)
N = 550_000  # total records
OUT = os.path.join(os.path.dirname(__file__), "../data")
os.makedirs(OUT, exist_ok=True)

print(f"Generating {N:,} records — TN Agricultural Dataset v2.0")
t0 = time.time()

# ─── Master distributions (TN-realistic) ────────────────────────────────────
CROPS = [
    "Rice", "Wheat", "Maize", "Sugarcane", "Cotton", "Groundnut",
    "Pulses", "Sorghum", "Sunflower", "Vegetables", "Ragi",
    "Banana", "Turmeric", "Coconut", "Other"
]
CROP_WEIGHTS = [0.18,0.05,0.10,0.07,0.08,0.10,0.08,0.06,0.04,0.06,0.05,0.04,0.03,0.03,0.03]

SOILS = ["Sandy","Sandy Loam","Loam","Clay Loam","Clay","Silty Loam","Black Cotton","Red Laterite"]
SOIL_WEIGHTS = [0.08,0.18,0.22,0.15,0.10,0.08,0.10,0.09]

SEASONS = ["Kharif","Rabi","Zaid","Annual"]
DISTRICTS = [
    "Coimbatore","Erode","Salem","Trichy","Thanjavur","Madurai","Vellore",
    "Tirunelveli","Chennai","Ooty","Dindigul","Karur","Namakkal","Nilgiris","Pudukkottai"
]
IRR_METHODS = ["Drip","Sprinkler","Furrow","Flood"]

# ─── Crop-specific data (scientific base values) ──────────────────────────────
CROP_PARAMS = {
    "Rice":       {"water_mm":1250,"duration":150,"max_yield":4.5,"profit_base":56000,"cost_ha":65000,"msp":2369,"pest_base":35,"preferred_soil":["Clay","Clay Loam","Silty Loam"],"season":["Kharif"],"kc_mid":1.20,"drought_tol":0.2,"N_fix":0},
    "Wheat":      {"water_mm":500, "duration":140,"max_yield":4.0,"profit_base":63000,"cost_ha":45000,"msp":2585,"pest_base":25,"preferred_soil":["Loam","Clay Loam","Silty Loam","Sandy Loam"],"season":["Rabi"],"kc_mid":1.15,"drought_tol":0.5,"N_fix":0},
    "Maize":      {"water_mm":600, "duration":100,"max_yield":5.5,"profit_base":68000,"cost_ha":35000,"msp":2265,"pest_base":35,"preferred_soil":["Loam","Sandy Loam","Silty Loam","Red Laterite"],"season":["Kharif","Rabi"],"kc_mid":1.20,"drought_tol":0.5,"N_fix":0},
    "Sugarcane":  {"water_mm":2200,"duration":360,"max_yield":80.0,"profit_base":130000,"cost_ha":120000,"msp":340,"pest_base":40,"preferred_soil":["Loam","Clay Loam","Black Cotton","Red Laterite"],"season":["Annual"],"kc_mid":1.25,"drought_tol":0.2,"N_fix":0},
    "Cotton":     {"water_mm":850, "duration":180,"max_yield":2.5,"profit_base":95000,"cost_ha":80000,"msp":7521,"pest_base":80,"preferred_soil":["Black Cotton","Sandy Loam","Loam","Red Laterite"],"season":["Kharif"],"kc_mid":1.20,"drought_tol":0.5,"N_fix":0},
    "Groundnut":  {"water_mm":510, "duration":120,"max_yield":2.0,"profit_base":88000,"cost_ha":45000,"msp":7263,"pest_base":30,"preferred_soil":["Sandy","Sandy Loam","Red Laterite"],"season":["Kharif","Rabi"],"kc_mid":1.15,"drought_tol":0.8,"N_fix":40},
    "Pulses":     {"water_mm":350, "duration":90, "max_yield":1.8,"profit_base":58000,"cost_ha":25000,"msp":6500,"pest_base":25,"preferred_soil":["Loam","Sandy Loam","Red Laterite"],"season":["Kharif","Rabi"],"kc_mid":1.05,"drought_tol":0.8,"N_fix":60},
    "Sorghum":    {"water_mm":450, "duration":110,"max_yield":3.2,"profit_base":52000,"cost_ha":22000,"msp":3371,"pest_base":20,"preferred_soil":["Sandy Loam","Loam","Black Cotton","Red Laterite"],"season":["Kharif","Rabi"],"kc_mid":1.10,"drought_tol":0.9,"N_fix":0},
    "Sunflower":  {"water_mm":600, "duration":90, "max_yield":2.2,"profit_base":66000,"cost_ha":28000,"msp":7280,"pest_base":30,"preferred_soil":["Sandy Loam","Loam","Red Laterite"],"season":["Rabi","Zaid"],"kc_mid":1.10,"drought_tol":0.5,"N_fix":0},
    "Vegetables": {"water_mm":450, "duration":75, "max_yield":20.0,"profit_base":110000,"cost_ha":60000,"msp":1800,"pest_base":45,"preferred_soil":["Loam","Sandy Loam","Silty Loam"],"season":["Rabi","Zaid"],"kc_mid":1.05,"drought_tol":0.2,"N_fix":0},
    "Ragi":       {"water_mm":350, "duration":120,"max_yield":2.5,"profit_base":42000,"cost_ha":18000,"msp":4290,"pest_base":15,"preferred_soil":["Sandy Loam","Red Laterite","Loam"],"season":["Kharif"],"kc_mid":1.00,"drought_tol":0.9,"N_fix":0},
    "Banana":     {"water_mm":2000,"duration":365,"max_yield":40.0,"profit_base":180000,"cost_ha":130000,"msp":1200,"pest_base":35,"preferred_soil":["Loam","Clay Loam","Silty Loam"],"season":["Annual"],"kc_mid":1.10,"drought_tol":0.2,"N_fix":0},
    "Turmeric":   {"water_mm":1500,"duration":270,"max_yield":25.0,"profit_base":145000,"cost_ha":85000,"msp":7000,"pest_base":25,"preferred_soil":["Loam","Clay Loam","Red Laterite"],"season":["Kharif"],"kc_mid":1.00,"drought_tol":0.2,"N_fix":0},
    "Coconut":    {"water_mm":1800,"duration":365,"max_yield":15000.0,"profit_base":95000,"cost_ha":40000,"msp":3200,"pest_base":20,"preferred_soil":["Sandy Loam","Loam","Red Laterite"],"season":["Annual"],"kc_mid":1.00,"drought_tol":0.5,"N_fix":0},
    "Other":      {"water_mm":600, "duration":120,"max_yield":3.0,"profit_base":55000,"cost_ha":30000,"msp":2000,"pest_base":30,"preferred_soil":["Loam","Sandy Loam"],"season":["Kharif","Rabi"],"kc_mid":1.05,"drought_tol":0.5,"N_fix":0},
}

SOIL_PARAMS = {
    "Sandy":       {"fc":0.10,"wp":0.04,"infil":50.0,"dep":0.40,"yield_factor_base":0.65,"drainage_score":5,"salinity_risk":1},
    "Sandy Loam":  {"fc":0.18,"wp":0.08,"infil":25.0,"dep":0.45,"yield_factor_base":0.82,"drainage_score":4,"salinity_risk":1},
    "Loam":        {"fc":0.28,"wp":0.12,"infil":12.0,"dep":0.50,"yield_factor_base":0.95,"drainage_score":4,"salinity_risk":1},
    "Clay Loam":   {"fc":0.34,"wp":0.18,"infil":5.0, "dep":0.55,"yield_factor_base":0.88,"drainage_score":3,"salinity_risk":2},
    "Clay":        {"fc":0.40,"wp":0.22,"infil":2.0, "dep":0.60,"yield_factor_base":0.80,"drainage_score":2,"salinity_risk":3},
    "Silty Loam":  {"fc":0.32,"wp":0.14,"infil":8.0, "dep":0.50,"yield_factor_base":0.90,"drainage_score":3,"salinity_risk":2},
    "Black Cotton":{"fc":0.42,"wp":0.24,"infil":1.5, "dep":0.60,"yield_factor_base":0.82,"drainage_score":2,"salinity_risk":3},
    "Red Laterite":{"fc":0.22,"wp":0.10,"infil":15.0,"dep":0.45,"yield_factor_base":0.85,"drainage_score":4,"salinity_risk":1},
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
    "Dindigul":    {"temp_mean":28,"rainfall_mm":750, "humidity":63,"wind_kmh":9, "eto_base":5.6},
    "Karur":       {"temp_mean":29,"rainfall_mm":700, "humidity":62,"wind_kmh":9, "eto_base":5.7},
    "Namakkal":    {"temp_mean":29,"rainfall_mm":700, "humidity":63,"wind_kmh":9, "eto_base":5.7},
    "Nilgiris":    {"temp_mean":17,"rainfall_mm":1800,"humidity":82,"wind_kmh":8, "eto_base":3.8},
    "Pudukkottai": {"temp_mean":30,"rainfall_mm":900, "humidity":68,"wind_kmh":10,"eto_base":5.8},
}

SOIL_CROP_YIELD_FACTOR = {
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

print("  Sampling base features...")

# ─── Sample base fields ───────────────────────────────────────────────────────
crop_arr    = np.random.choice(CROPS, N, p=CROP_WEIGHTS)
soil_arr    = np.random.choice(SOILS, N, p=SOIL_WEIGHTS)
district_arr= np.random.choice(DISTRICTS, N)
irr_arr     = np.random.choice(IRR_METHODS, N, p=[0.35,0.25,0.25,0.15])
year_arr    = np.random.randint(2015, 2026, N)
area_arr    = np.round(np.random.exponential(scale=2.0, size=N).clip(0.25, 20.0), 2)

# ─── Derived features ─────────────────────────────────────────────────────────
print("  Computing derived features...")

water_mm_base     = np.array([CROP_PARAMS[c]["water_mm"] for c in crop_arr], dtype=float)
duration_arr      = np.array([CROP_PARAMS[c]["duration"] for c in crop_arr], dtype=float)
max_yield_arr     = np.array([CROP_PARAMS[c]["max_yield"] for c in crop_arr], dtype=float)
cost_ha_arr       = np.array([CROP_PARAMS[c]["cost_ha"] for c in crop_arr], dtype=float)
msp_arr           = np.array([CROP_PARAMS[c]["msp"] for c in crop_arr], dtype=float)
pest_base_arr     = np.array([CROP_PARAMS[c]["pest_base"] for c in crop_arr], dtype=float)
kc_mid_arr        = np.array([CROP_PARAMS[c]["kc_mid"] for c in crop_arr], dtype=float)
drought_tol_arr   = np.array([CROP_PARAMS[c]["drought_tol"] for c in crop_arr], dtype=float)
n_fix_arr         = np.array([CROP_PARAMS[c]["N_fix"] for c in crop_arr], dtype=float)

soil_fc_arr       = np.array([SOIL_PARAMS[s]["fc"] for s in soil_arr], dtype=float)
soil_wp_arr       = np.array([SOIL_PARAMS[s]["wp"] for s in soil_arr], dtype=float)
soil_infil_arr    = np.array([SOIL_PARAMS[s]["infil"] for s in soil_arr], dtype=float)
soil_dep_arr      = np.array([SOIL_PARAMS[s]["dep"] for s in soil_arr], dtype=float)
soil_drain_arr    = np.array([SOIL_PARAMS[s]["drainage_score"] for s in soil_arr], dtype=float)
soil_salin_arr    = np.array([SOIL_PARAMS[s]["salinity_risk"] for s in soil_arr], dtype=float)
soil_yield_factor = np.array([SOIL_CROP_YIELD_FACTOR.get((c, s), 0.75) for c, s in zip(crop_arr, soil_arr)], dtype=float)

dist_temp   = np.array([DISTRICT_CLIMATE[d]["temp_mean"] for d in district_arr], dtype=float)
dist_rain   = np.array([DISTRICT_CLIMATE[d]["rainfall_mm"] for d in district_arr], dtype=float)
dist_humid  = np.array([DISTRICT_CLIMATE[d]["humidity"] for d in district_arr], dtype=float)
dist_wind   = np.array([DISTRICT_CLIMATE[d]["wind_kmh"] for d in district_arr], dtype=float)
dist_eto    = np.array([DISTRICT_CLIMATE[d]["eto_base"] for d in district_arr], dtype=float)

# Random noise and variability (realistic field-level variation)
temp_noise     = np.random.normal(0, 2.0, N)
rain_noise     = np.random.normal(0, 120, N)
temp_arr       = (dist_temp + temp_noise).clip(10, 42)
rainfall_arr   = (dist_rain + rain_noise).clip(0, 2500)

# Season mapping from crop preferred seasons
season_arr = np.array([
    np.random.choice(CROP_PARAMS[c]["season"])
    for c in crop_arr
])

# Growth stage at observation
STAGES = ["Sowing","Germination","Vegetative","Flowering","Grain Fill","Maturity","Harvest"]
stage_arr = np.random.choice(STAGES, N, p=[0.05,0.10,0.30,0.20,0.20,0.10,0.05])

# Irrigation efficiency
IRR_EFF = {"Drip":0.90,"Sprinkler":0.80,"Furrow":0.65,"Flood":0.55}
irr_eff_arr = np.array([IRR_EFF[m] for m in irr_arr], dtype=float)

# Well level (simulated)
well_level_arr = np.round(np.random.uniform(2.0, 14.0, N), 2)
well_diam_arr  = np.random.choice([1.5, 2.0, 2.5, 3.0], N, p=[0.2,0.5,0.2,0.1])
well_vol_arr   = np.round(
    np.pi * (well_diam_arr/2)**2 * (well_level_arr - 0.7).clip(0),
    2
)

# Days elapsed in crop lifecycle
days_elapsed_arr = np.array([
    np.random.randint(0, int(dur)) for dur in duration_arr
], dtype=float)
progress_arr = (days_elapsed_arr / duration_arr * 100).clip(0, 100)
days_left_arr = (duration_arr - days_elapsed_arr).clip(0)

# ETo adjusted by temp noise
eto_arr = (dist_eto + temp_noise * 0.1).clip(2.0, 9.0)

# Effective rainfall
eff_rain_arr = (rainfall_arr * 0.8).clip(0)

# ─── Water Requirement (TARGET 1) ─────────────────────────────────────────────
print("  Computing water requirement targets...")

# TAW = 1000*(FC-WP)*root_depth
root_depth = np.where(
    np.isin(crop_arr, ["Rice","Ragi","Vegetables","Banana"]), 0.5,
    np.where(np.isin(crop_arr, ["Cotton","Sunflower","Sugarcane","Coconut"]), 1.1, 0.8)
)
TAW_arr = 1000 * (soil_fc_arr - soil_wp_arr) * root_depth
RAW_arr = soil_dep_arr * TAW_arr

# ETc = kc_mid * eto (simplified for dataset)
ETc_daily = kc_mid_arr * eto_arr
water_needed_gross = (ETc_daily * days_left_arr / irr_eff_arr * area_arr * 10)  # m³
# Add noise
water_noise = np.random.normal(1.0, 0.08, N).clip(0.8, 1.25)
water_target_m3 = np.round(water_needed_gross * water_noise, 1)

# ─── Yield Prediction (TARGET 2) ──────────────────────────────────────────────
print("  Computing yield targets...")

# KY stage factors
KY_STAGE = {
    "Sowing":0.20,"Germination":0.25,"Vegetative":0.50,"Flowering":1.10,"Grain Fill":0.85,"Maturity":0.35,"Harvest":0.10
}
ky_arr = np.array([KY_STAGE.get(s, 0.5) for s in stage_arr], dtype=float)

# eta_ratio = well_vol / water_needed (capped 0-1)
eta_denom = water_target_m3.copy()
eta_denom[eta_denom < 1] = 1.0
eta_ratio_arr = (well_vol_arr / eta_denom).clip(0, 1)

# Harvest index & biomass
HI_arr = np.where(np.isin(crop_arr,["Rice"]),0.50,
         np.where(np.isin(crop_arr,["Sugarcane"]),0.88,
         np.where(np.isin(crop_arr,["Vegetables","Banana"]),0.75, 0.42)))
biomass_arr = max_yield_arr / HI_arr  # t/ha

Ymax_arr = HI_arr * biomass_arr * 1000  # kg/ha
Ya_arr   = np.maximum(0, Ymax_arr * soil_yield_factor * (1 - ky_arr * (1 - eta_ratio_arr)))

# Calibration factor (field-level variation ±15%)
calib_arr = np.random.normal(1.0, 0.10, N).clip(0.70, 1.30)
yield_target = np.round((Ya_arr * calib_arr) / 1000, 3)  # t/ha

# ─── Pest Risk (TARGET 3) ─────────────────────────────────────────────────────
print("  Computing pest risk targets...")

# Pest risk = f(temp, humidity, stage, crop base risk, drainage)
pest_temp_factor   = np.where(temp_arr > 30, 1.2, np.where(temp_arr < 20, 0.7, 1.0))
pest_humid_factor  = (dist_humid / 60.0).clip(0.5, 2.0)
pest_stage_factor  = np.array([
    {"Sowing":0.4,"Germination":0.5,"Vegetative":1.0,"Flowering":1.4,"Grain Fill":1.2,"Maturity":0.8,"Harvest":0.5}.get(s,1.0)
    for s in stage_arr
])
pest_drain_penalty = np.where(soil_drain_arr < 3, 1.3, 1.0)  # poor drainage = more fungal
pest_rain_factor   = np.where(rainfall_arr > 1200, 1.3, np.where(rainfall_arr < 400, 0.8, 1.0))

pest_score_raw = (
    pest_base_arr
    * pest_temp_factor
    * pest_humid_factor
    * pest_stage_factor
    * pest_drain_penalty
    * pest_rain_factor
)
pest_noise = np.random.normal(1.0, 0.15, N).clip(0.6, 1.5)
pest_risk_pct = np.clip(np.round(pest_score_raw * pest_noise, 1), 0, 100)
pest_high = (pest_risk_pct > 50).astype(int)

# ─── Price Prediction (TARGET 4) ─────────────────────────────────────────────
print("  Computing price targets...")

# Price = f(MSP, year trend, season, yield, supply pressure)
year_trend   = 1 + (year_arr - 2015) * 0.045  # ~4.5% annual inflation
season_factor = np.where(
    np.isin(crop_arr,["Rice","Ragi"]) & (season_arr == "Kharif"), 1.05,
    np.where(np.isin(crop_arr,["Wheat"]) & (season_arr == "Rabi"), 1.03, 1.0)
)
yield_pressure = np.where(yield_target > max_yield_arr * 0.8, 0.95, 1.05)  # high yield = lower price
price_noise = np.random.normal(1.0, 0.12, N).clip(0.75, 1.35)

price_target = np.round(msp_arr * year_trend * season_factor * yield_pressure * price_noise, 0)

# ─── Additional engineered features ──────────────────────────────────────────
print("  Engineering additional features...")

# Soil moisture index
smi = (soil_fc_arr - soil_wp_arr) * (1 - eta_ratio_arr)  # deficit

# Water productivity
wp_kg_m3 = np.where(water_target_m3 > 0, yield_target * 1000 / water_target_m3.clip(1), 0)

# Budget utilisation (area × cost vs typical budget)
budget_util = np.clip(area_arr * cost_ha_arr / 100000, 0, 2.0)

# Intercrop flag (random 20% intercrop)
intercrop_flag = np.random.choice([0, 1], N, p=[0.8, 0.2])

# Organic input flag (30% use organic)
organic_flag = np.random.choice([0, 1], N, p=[0.7, 0.3])

# Previous crop was legume (nitrogen benefit)
prev_legume = np.random.choice([0, 1], N, p=[0.65, 0.35])
n_available = n_fix_arr * prev_legume + np.random.normal(80, 20, N).clip(20, 200)

# ─── Crop & soil label encodings ──────────────────────────────────────────────
crop_enc  = {c: i for i, c in enumerate(CROPS)}
soil_enc  = {s: i for i, s in enumerate(SOILS)}
season_enc= {"Kharif":0,"Rabi":1,"Zaid":2,"Annual":3}
irr_enc   = {"Drip":0,"Sprinkler":1,"Furrow":2,"Flood":3}
stage_enc = {s: i for i, s in enumerate(STAGES)}
district_enc = {d: i for i, d in enumerate(DISTRICTS)}

crop_id_arr    = np.array([crop_enc[c] for c in crop_arr])
soil_id_arr    = np.array([soil_enc[s] for s in soil_arr])
season_id_arr  = np.array([season_enc[s] for s in season_arr])
irr_id_arr     = np.array([irr_enc[m] for m in irr_arr])
stage_id_arr   = np.array([stage_enc[s] for s in stage_arr])
district_id_arr= np.array([district_enc[d] for d in district_arr])

print("  Assembling DataFrame...")

# ─── Master DataFrame ─────────────────────────────────────────────────────────
df = pd.DataFrame({
    # Identifiers
    "crop":             crop_arr,
    "soil_type":        soil_arr,
    "district":         district_arr,
    "season":           season_arr,
    "irrigation_method":irr_arr,
    "growth_stage":     stage_arr,
    "year":             year_arr,

    # Encodings
    "crop_id":          crop_id_arr,
    "soil_id":          soil_id_arr,
    "season_id":        season_id_arr,
    "irr_id":           irr_id_arr,
    "stage_id":         stage_id_arr,
    "district_id":      district_id_arr,

    # Crop parameters
    "water_mm_base":    water_mm_base,
    "duration_days":    duration_arr,
    "kc_mid":           kc_mid_arr,
    "drought_tolerance":drought_tol_arr,
    "N_fixation_kg_ha": n_fix_arr,
    "N_available_kg_ha":np.round(n_available, 1),

    # Soil parameters
    "soil_fc":          soil_fc_arr,
    "soil_wp":          soil_wp_arr,
    "soil_infiltration":soil_infil_arr,
    "soil_depletion":   soil_dep_arr,
    "soil_drainage_score":soil_drain_arr,
    "soil_salinity_risk":soil_salin_arr,
    "soil_yield_factor":soil_yield_factor,
    "TAW_mm":           np.round(TAW_arr, 1),
    "RAW_mm":           np.round(RAW_arr, 1),
    "root_depth_m":     root_depth,

    # Farm characteristics
    "area_ha":          area_arr,
    "well_level_m":     well_level_arr,
    "well_diameter_m":  well_diam_arr,
    "well_volume_m3":   well_vol_arr,
    "irr_efficiency":   irr_eff_arr,
    "budget_utilisation":np.round(budget_util, 3),
    "intercrop_flag":   intercrop_flag,
    "organic_input_flag":organic_flag,
    "prev_legume_crop": prev_legume,

    # Climate/weather
    "temp_mean":        np.round(temp_arr, 1),
    "rainfall_mm":      np.round(rainfall_arr, 1),
    "humidity_pct":     dist_humid,
    "wind_kmh":         dist_wind,
    "eto_mm_day":       np.round(eto_arr, 2),

    # Derived
    "days_elapsed":     np.round(days_elapsed_arr, 0),
    "days_remaining":   np.round(days_left_arr, 0),
    "progress_pct":     np.round(progress_arr, 1),
    "eta_ratio":        np.round(eta_ratio_arr, 3),
    "soil_moisture_index": np.round(smi, 4),
    "water_productivity_kg_m3": np.round(wp_kg_m3, 3),

    # Targets
    "yield_t_ha":       yield_target,
    "water_need_m3":    water_target_m3,
    "pest_risk_pct":    pest_risk_pct,
    "pest_high_risk":   pest_high,
    "price_inr_quintal":price_target,
})

# ─── Quality checks ───────────────────────────────────────────────────────────
print(f"  Rows: {len(df):,} | Columns: {len(df.columns)}")
print(f"  Yield: mean={df.yield_t_ha.mean():.2f}, max={df.yield_t_ha.max():.2f} t/ha")
print(f"  Water: mean={df.water_need_m3.mean():.0f}, max={df.water_need_m3.max():.0f} m³")
print(f"  Pest:  mean={df.pest_risk_pct.mean():.1f}%")
print(f"  Price: mean=₹{df.price_inr_quintal.mean():.0f}/qtl")

# Drop any inf/nan
df.replace([np.inf, -np.inf], np.nan, inplace=True)
df.dropna(inplace=True)
print(f"  After cleaning: {len(df):,} rows")

# ─── Save ─────────────────────────────────────────────────────────────────────
out_path = os.path.join(OUT, "tn_agri_dataset.parquet")
df.to_parquet(out_path, index=False, compression="snappy")
print(f"\n✅ Dataset saved: {out_path} ({os.path.getsize(out_path)/1e6:.1f} MB)")
print(f"   Total time: {time.time()-t0:.1f}s")
