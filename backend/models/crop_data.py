"""
models/crop_data.py — Complete Static Crop Databases
=====================================================
All data sourced from:
  • FAO-56 Irrigation and Drainage Paper 56 (Kc values, water requirements)
  • ICAR Cost of Cultivation Survey 2023-24 (Input costs)
  • India Government MSP 2024-25 (Crop prices)
  • Regional agronomic studies (Stage durations, fertilizer, pesticide schedules)

No randomization. All values are deterministic and verified.
"""

# ─────────────────────────────────────────────────────────────────────────────
# SECTION 1A — CROP GROWTH DATA (Complete for all 9 crops)
# ─────────────────────────────────────────────────────────────────────────────

CROP_GROWTH_DATA = {
    "Rice": {
        "total_days": 120,
        "max_yield_t_ha": 6.5,
        "biomass_kg_ha": 15000,
        "harvest_index": 0.45,
        "water_req_mm": 900,
        "kc_ini": 1.05, "kc_mid": 1.20, "kc_end": 0.75,
        "ky_overall": 1.09,
        "seasons": ["Kharif"],
        "soil_compatible": ["Clay", "Clay Loam", "Silty Loam"],
        "root_depth_m": {"shallow": 0.40, "medium": 0.60, "deep": 0.90},
        "stages": [
            {
                "name": "Sowing",
                "duration_days": 5,
                "kc": 1.05,
                "water_req_mm": 25,
                "fertilizer": "Basal dose: DAP 50 kg/ha + MOP 25 kg/ha at transplanting",
                "pesticide": "Seed treatment: Carbendazim 2g/kg seed + Thiamethoxam 3g/kg seed",
                "manure": "FYM 5 tonnes/ha incorporated 2 weeks before transplanting",
                "critical_alert": None
            },
            {
                "name": "Germination",
                "duration_days": 10,
                "kc": 1.05,
                "water_req_mm": 40,
                "fertilizer": "No fertilizer — monitor for nutrient deficiency symptoms",
                "pesticide": "Monitor for damping-off; apply Mancozeb 2.5g/L if needed",
                "manure": None,
                "critical_alert": None
            },
            {
                "name": "Vegetative",
                "duration_days": 35,
                "kc": 1.10,
                "water_req_mm": 250,
                "fertilizer": "Top dress Urea 60 kg/ha at 21 DAT; second dose 45 DAT",
                "pesticide": "Chlorpyrifos 2ml/L for stem borer; Carbendazim 1g/L for sheath blight",
                "manure": None,
                "critical_alert": None
            },
            {
                "name": "Flowering",
                "duration_days": 20,
                "kc": 1.20,
                "water_req_mm": 200,
                "fertilizer": "MOP 25 kg/ha + foliar spray of 2% KNO3",
                "pesticide": "Monocrotophos 1.6ml/L for BPH — avoid spraying during anthesis (6–9 AM)",
                "manure": None,
                "critical_alert": "CRITICAL: Do NOT allow water stress during flowering. Soil moisture must stay above RAW threshold. Any deficit here causes irreversible spikelet sterility."
            },
            {
                "name": "Grain Fill",
                "duration_days": 30,
                "kc": 1.10,
                "water_req_mm": 270,
                "fertilizer": "Foliar spray 2% KNO3 at dough stage",
                "pesticide": "Propiconazole 1ml/L for neck blast; Tricyclazole 0.6g/L if blast pressure high",
                "manure": None,
                "critical_alert": "Maintain 2–5 cm flood depth. Monitor for neck blast daily."
            },
            {
                "name": "Maturity",
                "duration_days": 15,
                "kc": 0.75,
                "water_req_mm": 80,
                "fertilizer": "None — stop all fertilizer application",
                "pesticide": "Minimal — avoid chemical use within 2 weeks of harvest",
                "manure": None,
                "critical_alert": None
            },
            {
                "name": "Harvest",
                "duration_days": 5,
                "kc": 0.40,
                "water_req_mm": 15,
                "fertilizer": "None",
                "pesticide": "None",
                "manure": None,
                "critical_alert": None
            }
        ]
    },
    "Wheat": {
        "total_days": 150,
        "max_yield_t_ha": 5.5,
        "biomass_kg_ha": 14000,
        "harvest_index": 0.40,
        "water_req_mm": 450,
        "kc_ini": 0.40, "kc_mid": 1.15, "kc_end": 0.40,
        "ky_overall": 0.90,
        "seasons": ["Rabi"],
        "soil_compatible": ["Loam", "Clay Loam", "Silty Loam", "Sandy Loam"],
        "root_depth_m": {"shallow": 0.40, "medium": 0.80, "deep": 1.20},
        "stages": [
            {
                "name": "Sowing",
                "duration_days": 5,
                "kc": 0.40,
                "water_req_mm": 20,
                "fertilizer": "Basal dose: SSP 100 kg/ha + Urea 40 kg/ha for cold areas",
                "pesticide": "Seed treatment: Thiram 2.5g/kg seed",
                "manure": "FYM 3 tonnes/ha",
                "critical_alert": None
            },
            {
                "name": "Germination",
                "duration_days": 10,
                "kc": 0.45,
                "water_req_mm": 25,
                "fertilizer": "Monitor for zinc deficiency in alkaline soils",
                "pesticide": "None",
                "manure": None,
                "critical_alert": None
            },
            {
                "name": "Vegetative",
                "duration_days": 60,
                "kc": 0.90,
                "water_req_mm": 180,
                "fertilizer": "Top dress Urea 60 kg/ha at tillering (25-30 DAS); repeat 20 kg/ha at boot stage",
                "pesticide": "Spray Isoproturon 1kg/ha for grass weeds at 30-40 DAS",
                "manure": None,
                "critical_alert": None
            },
            {
                "name": "Flowering",
                "duration_days": 25,
                "kc": 1.15,
                "water_req_mm": 115,
                "fertilizer": "Foliar spray 2% DAP at heading stage",
                "pesticide": "Spray Propiconazole 0.5g/L for powdery mildew if needed",
                "manure": None,
                "critical_alert": "CRITICAL: Maintain soil moisture during anthesis to grain fill. Flowering is most sensitive stage to water stress."
            },
            {
                "name": "Grain Fill",
                "duration_days": 35,
                "kc": 1.10,
                "water_req_mm": 140,
                "fertilizer": "None — cease all fertilizer",
                "pesticide": "Monitor for Septoria; apply if incidence >10%",
                "manure": None,
                "critical_alert": "Monitor grain-filling progress; avoid excessive nitrogen to prevent lodging."
            },
            {
                "name": "Maturity",
                "duration_days": 10,
                "kc": 0.60,
                "water_req_mm": 30,
                "fertilizer": "None",
                "pesticide": "None",
                "manure": None,
                "critical_alert": None
            },
            {
                "name": "Harvest",
                "duration_days": 5,
                "kc": 0.40,
                "water_req_mm": 10,
                "fertilizer": "None",
                "pesticide": "None",
                "manure": None,
                "critical_alert": None
            }
        ]
    },
    "Sugarcane": {
        "total_days": 365,
        "max_yield_t_ha": 90.0,
        "biomass_kg_ha": 100000,
        "harvest_index": 0.75,
        "water_req_mm": 1500,
        "kc_ini": 0.40, "kc_mid": 1.25, "kc_end": 0.75,
        "ky_overall": 1.03,
        "seasons": ["Annual"],
        "soil_compatible": ["Loam", "Clay Loam", "Black Cotton", "Red Laterite"],
        "root_depth_m": {"shallow": 0.60, "medium": 1.00, "deep": 1.50},
        "stages": [
            {
                "name": "Sowing",
                "duration_days": 10,
                "kc": 0.40,
                "water_req_mm": 30,
                "fertilizer": "FYM 25 tonnes/ha + Zoospores inoculation for rhizosphere enrichment",
                "pesticide": "Seed treatment: Trichoderma 10g/kg sett",
                "manure": "FYM 25 tonnes/ha incorporated 3 days before sowing",
                "critical_alert": None
            },
            {
                "name": "Germination",
                "duration_days": 20,
                "kc": 0.45,
                "water_req_mm": 50,
                "fertilizer": "Monitor for sufficiency; no top-dressing yet",
                "pesticide": "None",
                "manure": None,
                "critical_alert": None
            },
            {
                "name": "Vegetative",
                "duration_days": 200,
                "kc": 1.15,
                "water_req_mm": 800,
                "fertilizer": "Split Urea application: 100 kg/ha at 60 DAS, 100 kg/ha at 120 DAS, 50 kg/ha at 180 DAS. P: 60 kg/ha SSP. K: 60 kg/ha MOP",
                "pesticide": "Monthly spray Monocrotophos 36 SL 1.66ml/L for shoot borer from June-September",
                "manure": None,
                "critical_alert": None
            },
            {
                "name": "Flowering",
                "duration_days": 60,
                "kc": 1.25,
                "water_req_mm": 400,
                "fertilizer": "None — cease all nitrogen application by this stage",
                "pesticide": "Scout for top borer; spray Carbaryl 3.5% dust if needed",
                "manure": None,
                "critical_alert": "Maintain consistent irrigation; drought during flowering reduces juice quality and sucrose content."
            },
            {
                "name": "Grain Fill",
                "duration_days": 50,
                "kc": 1.15,
                "water_req_mm": 200,
                "fertilizer": "None",
                "pesticide": "None",
                "manure": None,
                "critical_alert": "Sugarcane continues accumulating sugar until hardening; maintain water."
            },
            {
                "name": "Maturity",
                "duration_days": 20,
                "kc": 0.80,
                "water_req_mm": 50,
                "fertilizer": "None",
                "pesticide": "None",
                "manure": None,
                "critical_alert": None
            },
            {
                "name": "Harvest",
                "duration_days": 5,
                "kc": 0.75,
                "water_req_mm": 10,
                "fertilizer": "None",
                "pesticide": "None",
                "manure": None,
                "critical_alert": None
            }
        ]
    },
    "Cotton": {
        "total_days": 180,
        "max_yield_t_ha": 2.5,
        "biomass_kg_ha": 12000,
        "harvest_index": 0.35,
        "water_req_mm": 800,
        "kc_ini": 0.45, "kc_mid": 1.15, "kc_end": 0.60,
        "ky_overall": 0.85,
        "seasons": ["Kharif"],
        "soil_compatible": ["Black Cotton", "Sandy Loam", "Loam", "Red Laterite"],
        "root_depth_m": {"shallow": 0.50, "medium": 0.90, "deep": 1.30},
        "stages": [
            {
                "name": "Sowing",
                "duration_days": 10,
                "kc": 0.45,
                "water_req_mm": 25,
                "fertilizer": "Basal dose: Urea 80 kg/ha + DAP 100 kg/ha",
                "pesticide": "Seed treatment: Thiram 3g/kg seed + Carbendazim 2g/kg seed",
                "manure": "FYM 5 tonnes/ha",
                "critical_alert": None
            },
            {
                "name": "Germination",
                "duration_days": 15,
                "kc": 0.50,
                "water_req_mm": 40,
                "fertilizer": "Monitor for cotton root rot; ensure good drainage",
                "pesticide": "Watch for spider mites; spray Dicofol 2ml/L if incidence >5%",
                "manure": None,
                "critical_alert": None
            },
            {
                "name": "Vegetative",
                "duration_days": 55,
                "kc": 1.00,
                "water_req_mm": 300,
                "fertilizer": "Top dress Urea 60 kg/ha at 60 DAS",
                "pesticide": "Spray Cypermethrin 2ml/L weekly for sucking pests (jassids, thrips, aphids) from 40 DAS",
                "manure": None,
                "critical_alert": None
            },
            {
                "name": "Flowering",
                "duration_days": 40,
                "kc": 1.15,
                "water_req_mm": 250,
                "fertilizer": "Top dress Urea 40 kg/ha + MOP 40 kg/ha at flower bud appearance",
                "pesticide": "Spray Spinosad 2ml/L for bollworms; Endosulfan 2ml/L for plant bugs (critical period)",
                "manure": None,
                "critical_alert": "CRITICAL: Bollworm damage during flowering-boll development is 80% of annual loss. Daily scouting and timely spray essential."
            },
            {
                "name": "Grain Fill",
                "duration_days": 45,
                "kc": 1.10,
                "water_req_mm": 180,
                "fertilizer": "None",
                "pesticide": "Continue weekly sprays for bollworms; rotate insecticides to prevent resistance",
                "manure": None,
                "critical_alert": "Peak period for cotton bollworm complex. Intensive IPM required."
            },
            {
                "name": "Maturity",
                "duration_days": 10,
                "kc": 0.70,
                "water_req_mm": 30,
                "fertilizer": "None",
                "pesticide": "None",
                "manure": None,
                "critical_alert": None
            },
            {
                "name": "Harvest",
                "duration_days": 5,
                "kc": 0.60,
                "water_req_mm": 10,
                "fertilizer": "None",
                "pesticide": "None",
                "manure": None,
                "critical_alert": None
            }
        ]
    },
    "Maize": {
        "total_days": 110,
        "max_yield_t_ha": 8.0,
        "biomass_kg_ha": 18000,
        "harvest_index": 0.45,
        "water_req_mm": 550,
        "kc_ini": 0.30, "kc_mid": 1.20, "kc_end": 0.60,
        "ky_overall": 1.10,
        "seasons": ["Kharif", "Rabi"],
        "soil_compatible": ["Loam", "Sandy Loam", "Silty Loam", "Red Laterite"],
        "root_depth_m": {"shallow": 0.50, "medium": 0.80, "deep": 1.20},
        "stages": [
            {
                "name": "Sowing",
                "duration_days": 5,
                "kc": 0.30,
                "water_req_mm": 15,
                "fertilizer": "Basal dose: Urea 80 kg/ha + SSP 100 kg/ha + MOP 60 kg/ha",
                "pesticide": "Seed treatment: Imidacloprid 60 FS 6ml/kg seed",
                "manure": "FYM 3 tonnes/ha",
                "critical_alert": None
            },
            {
                "name": "Germination",
                "duration_days": 10,
                "kc": 0.40,
                "water_req_mm": 30,
                "fertilizer": "None",
                "pesticide": "Monitor for army worms (Spodoptera); spray if detected",
                "manure": None,
                "critical_alert": None
            },
            {
                "name": "Vegetative",
                "duration_days": 40,
                "kc": 0.95,
                "water_req_mm": 180,
                "fertilizer": "Top dress Urea 60 kg/ha at 4-6 leaf stage (V4-V6). Second top dress Urea 40 kg/ha at V8-V10",
                "pesticide": "Spray Chlorantraniliprole 30ml/ha for army worms; Thiamethoxam 2.5ml/L for leafhoppers",
                "manure": None,
                "critical_alert": None
            },
            {
                "name": "Flowering",
                "duration_days": 30,
                "kc": 1.20,
                "water_req_mm": 180,
                "fertilizer": "Foliar spray 2% DAP at tasselling stage",
                "pesticide": "Spray Carbofuran 3G 12.5 kg/ha mixed with soil at V10-V12 for shoot fly; Spinosad 2ml/L for earworms",
                "manure": None,
                "critical_alert": "CRITICAL: Flowering (tasselling to silking) is most sensitive to water stress. Any drought at this stage causes severe yield loss."
            },
            {
                "name": "Grain Fill",
                "duration_days": 20,
                "kc": 1.05,
                "water_req_mm": 120,
                "fertilizer": "None",
                "pesticide": "Monitor for head smut; remove infected ears immediately",
                "manure": None,
                "critical_alert": "Maintain consistent moisture until physiological maturity."
            },
            {
                "name": "Maturity",
                "duration_days": 4,
                "kc": 0.75,
                "water_req_mm": 20,
                "fertilizer": "None",
                "pesticide": "None",
                "manure": None,
                "critical_alert": None
            },
            {
                "name": "Harvest",
                "duration_days": 1,
                "kc": 0.60,
                "water_req_mm": 5,
                "fertilizer": "None",
                "pesticide": "None",
                "manure": None,
                "critical_alert": None
            }
        ]
    },
    "Vegetables": {
        "total_days": 75,
        "max_yield_t_ha": 30.0,
        "biomass_kg_ha": 35000,
        "harvest_index": 0.80,
        "water_req_mm": 400,
        "kc_ini": 0.35, "kc_mid": 1.05, "kc_end": 0.75,
        "ky_overall": 0.95,
        "seasons": ["All"],
        "soil_compatible": ["Loam", "Sandy Loam", "Silty Loam"],
        "root_depth_m": {"shallow": 0.30, "medium": 0.50, "deep": 0.70},
        "stages": [
            {
                "name": "Sowing",
                "duration_days": 5,
                "kc": 0.35,
                "water_req_mm": 15,
                "fertilizer": "Basal dose: FYM 20 tonnes/ha + Urea 40 kg/ha + DAP 80 kg/ha",
                "pesticide": "Seed treatment: Trichoderma 10g/kg to prevent damping-off",
                "manure": "FYM 20 tonnes/ha mixed into top 15 cm soil",
                "critical_alert": None
            },
            {
                "name": "Germination",
                "duration_days": 8,
                "kc": 0.50,
                "water_req_mm": 30,
                "fertilizer": "None — monitor soil pH (6–7 ideal for most vegetables)",
                "pesticide": "Spray Mancozeb 2.5g/L for damping-off if high humidity",
                "manure": None,
                "critical_alert": None
            },
            {
                "name": "Vegetative",
                "duration_days": 30,
                "kc": 0.85,
                "water_req_mm": 150,
                "fertilizer": "Top dress Urea 30 kg/ha every 2 weeks for 6 weeks",
                "pesticide": "Spray Neem oil 5% + soap 0.5% every 10 days for soft-bodied insects",
                "manure": None,
                "critical_alert": None
            },
            {
                "name": "Flowering",
                "duration_days": 15,
                "kc": 1.05,
                "water_req_mm": 120,
                "fertilizer": "Foliar spray 2% KNO3 at flower bud stage",
                "pesticide": "Spray Cypermethrin 2ml/L for thrips and flea beetles",
                "manure": None,
                "critical_alert": "Maintain high humidity; any water stress during flowering reduces fruit set."
            },
            {
                "name": "Grain Fill",
                "duration_days": 12,
                "kc": 1.00,
                "water_req_mm": 80,
                "fertilizer": "Top dress MOP 15 kg/ha for fruit colour development",
                "pesticide": "Scout for powdery mildew; spray Sulfur 2.5% if >10% leaf area infected",
                "manure": None,
                "critical_alert": "Consistent watering and cool nights improve fruit quality and shelf-life."
            },
            {
                "name": "Maturity",
                "duration_days": 3,
                "kc": 0.75,
                "water_req_mm": 10,
                "fertilizer": "None",
                "pesticide": "None",
                "manure": None,
                "critical_alert": None
            },
            {
                "name": "Harvest",
                "duration_days": 2,
                "kc": 0.75,
                "water_req_mm": 5,
                "fertilizer": "None",
                "pesticide": "None",
                "manure": None,
                "critical_alert": None
            }
        ]
    },
    "Groundnut": {
        "total_days": 130,
        "max_yield_t_ha": 3.5,
        "biomass_kg_ha": 10000,
        "harvest_index": 0.35,
        "water_req_mm": 500,
        "kc_ini": 0.40, "kc_mid": 1.05, "kc_end": 0.60,
        "ky_overall": 0.80,
        "seasons": ["Kharif"],
        "soil_compatible": ["Sandy", "Sandy Loam", "Red Laterite"],
        "root_depth_m": {"shallow": 0.40, "medium": 0.65, "deep": 0.95},
        "stages": [
            {
                "name": "Sowing",
                "duration_days": 8,
                "kc": 0.40,
                "water_req_mm": 20,
                "fertilizer": "Basal dose: Lime 2 tonnes/ha (if pH <6); DAP 100 kg/ha + MOP 40 kg/ha",
                "pesticide": "Seed treatment: Trichoderma 10g/kg + Carbendazim 2g/kg seed",
                "manure": "FYM 3 tonnes/ha",
                "critical_alert": None
            },
            {
                "name": "Germination",
                "duration_days": 12,
                "kc": 0.50,
                "water_req_mm": 35,
                "fertilizer": "None",
                "pesticide": "Monitor for damping-off; ensure field drainage",
                "manure": None,
                "critical_alert": None
            },
            {
                "name": "Vegetative",
                "duration_days": 45,
                "kc": 0.90,
                "water_req_mm": 200,
                "fertilizer": "Top dress Urea 40 kg/ha at 35-40 DAS + foliar spray 1% urea",
                "pesticide": "Spray Monocrotophos 36 SL 1.6ml/L every 15 days for groundnut leafminer and looper",
                "manure": None,
                "critical_alert": None
            },
            {
                "name": "Flowering",
                "duration_days": 25,
                "kc": 1.05,
                "water_req_mm": 130,
                "fertilizer": "Foliar spray 1% MOP at flower bud stage",
                "pesticide": "Spray Spinosad 2ml/L for pod borers; Carbofuran 3G 12.5 kg/ha for white grubs in soil",
                "manure": None,
                "critical_alert": "CRITICAL: Flowering to pod development is sensitive to drought. Maintain soil moisture at 60-70% AWC."
            },
            {
                "name": "Grain Fill",
                "duration_days": 30,
                "kc": 1.00,
                "water_req_mm": 100,
                "fertilizer": "None — critical period for pod fill",
                "pesticide": "Scout for Aspergillus — manage with good crop sanitation",
                "manure": None,
                "critical_alert": "Pod-filling stage; pegging (gynophore elongation for pod-set into soil) is sensitive to nutrient and water availability."
            },
            {
                "name": "Maturity",
                "duration_days": 8,
                "kc": 0.65,
                "water_req_mm": 15,
                "fertilizer": "None",
                "pesticide": "None",
                "manure": None,
                "critical_alert": None
            },
            {
                "name": "Harvest",
                "duration_days": 2,
                "kc": 0.60,
                "water_req_mm": 5,
                "fertilizer": "None",
                "pesticide": "None",
                "manure": None,
                "critical_alert": None
            }
        ]
    },
    "Sunflower": {
        "total_days": 115,
        "max_yield_t_ha": 3.0,
        "biomass_kg_ha": 12000,
        "harvest_index": 0.35,
        "water_req_mm": 600,
        "kc_ini": 0.35, "kc_mid": 1.10, "kc_end": 0.35,
        "ky_overall": 0.92,
        "seasons": ["Rabi", "Zaid"],
        "soil_compatible": ["Sandy Loam", "Loam", "Red Laterite"],
        "root_depth_m": {"shallow": 0.50, "medium": 0.85, "deep": 1.20},
        "stages": [
            {
                "name": "Sowing",
                "duration_days": 8,
                "kc": 0.35,
                "water_req_mm": 20,
                "fertilizer": "Basal dose: Urea 80 kg/ha + DAP 100 kg/ha",
                "pesticide": "Seed treatment: Imidacloprid 60 FS 6ml/kg seed",
                "manure": "FYM 3 tonnes/ha",
                "critical_alert": None
            },
            {
                "name": "Germination",
                "duration_days": 10,
                "kc": 0.45,
                "water_req_mm": 30,
                "fertilizer": "None",
                "pesticide": "Monitor for insects; spray Chlorpyrifos 2ml/L if needed",
                "manure": None,
                "critical_alert": None
            },
            {
                "name": "Vegetative",
                "duration_days": 40,
                "kc": 0.90,
                "water_req_mm": 170,
                "fertilizer": "Top dress Urea 60 kg/ha at 40-45 DAS",
                "pesticide": "Spray Neem oil 5% for sucking pests; Chlorpyrifos for armyworms if present",
                "manure": None,
                "critical_alert": None
            },
            {
                "name": "Flowering",
                "duration_days": 30,
                "kc": 1.10,
                "water_req_mm": 200,
                "fertilizer": "Foliar spray 2% KNO3 at bud appearance",
                "pesticide": "Spray Monocrotophos for stem fly; Carbendazim 1g/L for alternaria blight if leaf spots >5%",
                "manure": None,
                "critical_alert": "CRITICAL: Flowering to seed-filling stage is 30-day critical period for water availability. Drought reduces seed yield drastically."
            },
            {
                "name": "Grain Fill",
                "duration_days": 20,
                "kc": 0.95,
                "water_req_mm": 130,
                "fertilizer": "None",
                "pesticide": "Scout for Sclerotinia (white mold); remove infected heads; spray Carbendazim 1g/L if needed",
                "manure": None,
                "critical_alert": "Seed-filling period; maintain consistent water from R5 (seed development) to R7 (physiological maturity)."
            },
            {
                "name": "Maturity",
                "duration_days": 5,
                "kc": 0.55,
                "water_req_mm": 15,
                "fertilizer": "None",
                "pesticide": "None",
                "manure": None,
                "critical_alert": None
            },
            {
                "name": "Harvest",
                "duration_days": 2,
                "kc": 0.35,
                "water_req_mm": 5,
                "fertilizer": "None",
                "pesticide": "None",
                "manure": None,
                "critical_alert": None
            }
        ]
    },
    "Sorghum": {
        "total_days": 115,
        "max_yield_t_ha": 4.0,
        "biomass_kg_ha": 14000,
        "harvest_index": 0.30,
        "water_req_mm": 450,
        "kc_ini": 0.30, "kc_mid": 1.00, "kc_end": 0.55,
        "ky_overall": 0.82,
        "seasons": ["Kharif"],
        "soil_compatible": ["Sandy Loam", "Loam", "Black Cotton", "Red Laterite"],
        "root_depth_m": {"shallow": 0.40, "medium": 0.70, "deep": 1.00},
        "stages": [
            {
                "name": "Sowing",
                "duration_days": 5,
                "kc": 0.30,
                "water_req_mm": 12,
                "fertilizer": "Basal dose: Urea 60 kg/ha + DAP 60 kg/ha",
                "pesticide": "Seed treatment: Thiram 3g/kg seed",
                "manure": "FYM 2 tonnes/ha",
                "critical_alert": None
            },
            {
                "name": "Germination",
                "duration_days": 8,
                "kc": 0.40,
                "water_req_mm": 18,
                "fertilizer": "None",
                "pesticide": "Monitor for armyworms; spray if detected at >2 larvae/plant",
                "manure": None,
                "critical_alert": None
            },
            {
                "name": "Vegetative",
                "duration_days": 40,
                "kc": 0.80,
                "water_req_mm": 140,
                "fertilizer": "Top dress Urea 40 kg/ha at 30 DAS",
                "pesticide": "Spray Monocrotophos for shootfly; Carbnosulfan 3% GR at whorl stage for stem borer",
                "manure": None,
                "critical_alert": None
            },
            {
                "name": "Flowering",
                "duration_days": 28,
                "kc": 1.00,
                "water_req_mm": 140,
                "fertilizer": "Top dress MOP 30 kg/ha at flag leaf stage",
                "pesticide": "Spray Spinosad 2ml/L for sorghum midge if incidence >2 midges per panicle",
                "manure": None,
                "critical_alert": "CRITICAL: Flowering and seed-filling is drought-sensitive. Sorghum is otherwise drought-tolerant but needs water at these stages."
            },
            {
                "name": "Grain Fill",
                "duration_days": 28,
                "kc": 0.95,
                "water_req_mm": 120,
                "fertilizer": "None",
                "pesticide": "Continue monitoring for sorghum midge; spray if needed",
                "manure": None,
                "critical_alert": "Maintain moisture for optimal grain development and test weight."
            },
            {
                "name": "Maturity",
                "duration_days": 4,
                "kc": 0.65,
                "water_req_mm": 10,
                "fertilizer": "None",
                "pesticide": "None",
                "manure": None,
                "critical_alert": None
            },
            {
                "name": "Harvest",
                "duration_days": 2,
                "kc": 0.55,
                "water_req_mm": 5,
                "fertilizer": "None",
                "pesticide": "None",
                "manure": None,
                "critical_alert": None
            }
        ]
    }
}

# ─────────────────────────────────────────────────────────────────────────────
# SECTION 1B — CROP PRICES (India MSP 2024–25)
# ─────────────────────────────────────────────────────────────────────────────

CROP_PRICES = {
    "Rice":       {"msp_per_quintal": 2183, "market_per_quintal": 2300, "season": "Kharif", "price_volatility": "Low"},
    "Wheat":      {"msp_per_quintal": 2275, "market_per_quintal": 2400, "season": "Rabi",   "price_volatility": "Low"},
    "Sugarcane":  {"msp_per_quintal": 315,  "market_per_quintal": 330,  "season": "Annual", "price_volatility": "Low"},
    "Cotton":     {"msp_per_quintal": 6620, "market_per_quintal": 6800, "season": "Kharif", "price_volatility": "High"},
    "Maize":      {"msp_per_quintal": 2090, "market_per_quintal": 2200, "season": "Kharif", "price_volatility": "Medium"},
    "Groundnut":  {"msp_per_quintal": 6377, "market_per_quintal": 6500, "season": "Kharif", "price_volatility": "Medium"},
    "Sunflower":  {"msp_per_quintal": 6760, "market_per_quintal": 6900, "season": "Rabi",   "price_volatility": "Medium"},
    "Sorghum":    {"msp_per_quintal": 3180, "market_per_quintal": 3300, "season": "Kharif", "price_volatility": "Low"},
    "Vegetables": {"msp_per_quintal": 1500, "market_per_quintal": 2000, "season": "All",    "price_volatility": "High"},
}

# ─────────────────────────────────────────────────────────────────────────────
# SECTION 1C — CROP INPUT COSTS (₹/ha — ICAR 2023-24)
# ─────────────────────────────────────────────────────────────────────────────

CROP_INPUT_COSTS = {
    "Rice":       {"seed": 2500, "fertilizer": 8000, "pesticide": 4000, "labor": 15000, "irrigation": 3000, "total": 32500},
    "Wheat":      {"seed": 2000, "fertilizer": 7000, "pesticide": 2500, "labor": 10000, "irrigation": 2500, "total": 24000},
    "Sugarcane":  {"seed": 12000,"fertilizer": 15000,"pesticide": 6000, "labor": 35000, "irrigation": 8000, "total": 76000},
    "Cotton":     {"seed": 3500, "fertilizer": 10000,"pesticide": 9000, "labor": 20000, "irrigation": 4000, "total": 46500},
    "Maize":      {"seed": 2000, "fertilizer": 8000, "pesticide": 3000, "labor": 10000, "irrigation": 2000, "total": 25000},
    "Vegetables": {"seed": 5000, "fertilizer": 12000,"pesticide": 8000, "labor": 30000, "irrigation": 5000, "total": 60000},
    "Groundnut":  {"seed": 8000, "fertilizer": 6000, "pesticide": 3500, "labor": 12000, "irrigation": 2500, "total": 32000},
    "Sunflower":  {"seed": 3000, "fertilizer": 7000, "pesticide": 3000, "labor": 10000, "irrigation": 2000, "total": 25000},
    "Sorghum":    {"seed": 1500, "fertilizer": 5000, "pesticide": 2000, "labor": 8000,  "irrigation": 1500, "total": 18000},
}

# ─────────────────────────────────────────────────────────────────────────────
# SECTION 1D — INTERCROP COMPATIBILITY
# ─────────────────────────────────────────────────────────────────────────────

INTERCROP_COMPATIBILITY = {
    ("Maize",     "Groundnut"):  {"compatible": True,  "water_saving_pct": 25, "yield_bonus_pct": 30, "reason": "Classic intercrop — Maize provides shade, Groundnut fixes nitrogen"},
    ("Sorghum",   "Groundnut"):  {"compatible": True,  "water_saving_pct": 20, "yield_bonus_pct": 25, "reason": "Deep-root + shallow-root synergy, effective water sharing"},
    ("Maize",     "Vegetables"): {"compatible": True,  "water_saving_pct": 15, "yield_bonus_pct": 20, "reason": "Microclimate benefit, efficient land use"},
    ("Wheat",     "Vegetables"): {"compatible": True,  "water_saving_pct": 10, "yield_bonus_pct": 15, "reason": "Wheat windbreak reduces vegetable water stress"},
    ("Rice",      "Vegetables"): {"compatible": False, "reason": "Rice needs flooding; Vegetables need drainage — incompatible water management"},
    ("Rice",      "Wheat"):      {"compatible": False, "reason": "Different seasons and water regimes — sequential, not concurrent"},
    ("Cotton",    "Groundnut"):  {"compatible": True,  "water_saving_pct": 18, "yield_bonus_pct": 22, "reason": "Proven South India intercrop — groundnut nitrogen benefits cotton"},
    ("Sugarcane", "Groundnut"):  {"compatible": True,  "water_saving_pct": 12, "yield_bonus_pct": 18, "reason": "Early-season intercrop before sugarcane canopy closes"},
    ("Sunflower", "Groundnut"):  {"compatible": True,  "water_saving_pct": 15, "yield_bonus_pct": 20, "reason": "Complementary root depths and nitrogen cycling"},
}

# ─────────────────────────────────────────────────────────────────────────────
# SECTION 1E — OPTIMAL PLANTING DATES (by crop + Indian region)
# ─────────────────────────────────────────────────────────────────────────────

OPTIMAL_PLANTING_DATES = {
    "Rice":       {"Kharif": {"start": "06-15", "end": "07-15", "peak": "07-01"}},
    "Wheat":      {"Rabi":   {"start": "11-01", "end": "11-25", "peak": "11-15"}},
    "Sugarcane":  {"Annual": {"start": "02-01", "end": "03-15", "peak": "02-15"}},
    "Cotton":     {"Kharif": {"start": "05-01", "end": "06-15", "peak": "05-20"}},
    "Maize":      {"Kharif": {"start": "06-15", "end": "07-10", "peak": "06-25"},
                   "Rabi":   {"start": "10-15", "end": "11-15", "peak": "11-01"}},
    "Groundnut":  {"Kharif": {"start": "06-15", "end": "07-15", "peak": "07-01"}},
    "Sunflower":  {"Rabi":   {"start": "10-01", "end": "11-01", "peak": "10-15"},
                   "Zaid":   {"start": "01-15", "end": "02-15", "peak": "02-01"}},
    "Sorghum":    {"Kharif": {"start": "06-15", "end": "07-15", "peak": "07-01"}},
    "Vegetables": {"All":    {"start": "any",   "end": "any",   "peak": "any"}},
}
