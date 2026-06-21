import math
import random
import time
import copy
from datetime import datetime, timedelta
from werkzeug.local import LocalProxy
from flask import session
import logging
import os

try:
    from db import supabase
except ImportError:
    supabase = None

try:
    from flask import g
except ImportError:
    pass

# ──────────────────────────────────────────────────────────────────────────────
# Blank farm state template — NO default numeric values so calculations don't
# silently succeed with fake data. Pages must show "Not configured" when keys
# are None.
# ──────────────────────────────────────────────────────────────────────────────
def get_blank_farm_state(farm_id="unknown", farm_name="My Farm"):
    """Return a completely blank farm state — no pre-filled numbers."""
    return {
        "farm_id":   farm_id,
        "farm_name": farm_name,
        "lat": None,
        "lon": None,
        "polygon": [],
        "area_ha": None,
        "field_area_ha": None,
        "centroid": {"lat": None, "lng": None},
        "address": "",
        "soil_texture": None,
        "ksat": None,
        "depth_to_water": None,
        "annual_rainfall": None,
        "aquifer_transmissivity": None,
        "aquifer_storativity": None,
        "twi": None,
        "well_diameter": None,
        "well_depth": None,
        "static_water_level": None,
        "current_water_level": None,
        "sediment_depth": None,
        "dead_storage": None,
        "well_age_days": None,
        "pump_power_hp": None,
        "pump_flow_lpm": None,
        "crop_type": None,
        "planting_date": None,
        "harvest_date": None,
        "crop_area_ha": None,
        "sensors": [],
        "crops": [],
        "maintenance_logs": [],
        "configured": False,
    }



# Legacy helper kept for signup code that may call it
def get_default_farm_state(farm_id="farm-001", farm_name="My Farm"):
    return get_blank_farm_state(farm_id, farm_name)


# ──────────────────────────────────────────────────────────────────────────────
# In-memory user store (fallback when Supabase is not configured)
# ──────────────────────────────────────────────────────────────────────────────
USERS = {
    "admin@123": {
        "username": "admin@123",
        "password": os.environ.get('SAMPLE_ADMIN_PASSWORD', 'admin123'),
        "role": "admin",
        "name": "Super Admin"
    },
    "farmer1": {
        "username": "farmer1",
        "password": os.environ.get('SAMPLE_USER_PASSWORD', 'user123'),
        "mobile": "0000000000",
        "role": "user",
        "name": "Farmer One",
        "farm_state": get_blank_farm_state("farm-001", "Farmer One's Farm")
    }
}


# ──────────────────────────────────────────────────────────────────────────────
# Per-request FARM_STATE resolution
# ──────────────────────────────────────────────────────────────────────────────
def _get_current_farm_state():
    """
    Resolve the correct farm state for this request.
    - Farmers get their own data.
    - Admin gets data for whichever user is in session['viewing_user_id'], or
      a stub 'admin' state when viewing all (viewing_user_id == 'all' / None).
    - Falls back to the in-memory USERS store when Supabase is not available.
    """
    try:
        from flask import g
        if hasattr(g, 'farm_state'):
            return g.farm_state
    except ImportError:
        pass

    role = session.get('role', 'user')
    user_id = session.get('user_id')
    viewing_uid = session.get('viewing_user_id')

    # Determine whose data to fetch
    if role == 'admin':
        if viewing_uid and viewing_uid != 'all':
            target_uid = viewing_uid
        else:
            # Admin overview — return minimal stub
            stub = get_blank_farm_state("admin", "Admin Overview")
            stub["configured"] = True
            stub["farm_id"] = "admin"
            stub["farm_name"] = "Admin Overview"
            try:
                g.farm_state = stub
            except Exception:
                pass
            return stub
    else:
        target_uid = viewing_uid or user_id

    if not target_uid:
        blank = get_blank_farm_state("unknown", "My Farm")
        return blank

    # ── Try Supabase ──────────────────────────────────────────────────────────
    if supabase:
        try:
            res = supabase.table('users').select('*').eq('username', target_uid).execute()
            if res.data and res.data[0].get('farm_id'):
                farm_id = res.data[0]['farm_id']
                farm_res = supabase.table('farms').select('*').eq('id', farm_id).execute()
                if farm_res.data:
                    farm = farm_res.data[0]
                    farm['farm_id'] = farm['id']
                    farm['farm_name'] = farm.get('name', 'My Farm')
                    farm['centroid'] = {
                        "lat": farm.get('lat'),
                        "lng": farm.get('lon')
                    }
                    # Relationships
                    c_res = supabase.table('active_crops').select('*').eq('farm_id', farm_id).execute()
                    farm['crops'] = c_res.data or []
                    for c in farm['crops']:
                        c['name'] = c.get('crop_type', '')
                        c['area'] = c.get('crop_area_ha', 0.0)
                        c['water'] = c.get('water_status', 'pending')

                    s_res = supabase.table('sensors').select('*').eq('farm_id', farm_id).execute()
                    farm['sensors'] = s_res.data or []



                    # Fill in any missing structure keys (not values)
                    blank = get_blank_farm_state()
                    for k in blank:
                        if k not in farm:
                            farm[k] = blank[k]

                    farm['configured'] = any(
                        farm.get(k) is not None
                        for k in ['well_depth', 'area_ha', 'lat']
                    )
                    try:
                        g.farm_state = farm
                    except Exception:
                        pass
                    return farm
        except Exception as e:
            logging.error(f"Supabase farm state fetch error: {e}")

    # ── In-memory fallback ────────────────────────────────────────────────────
    user_data = USERS.get(target_uid)
    if user_data:
        state = user_data.get('farm_state')
        if state is None:
            state = get_blank_farm_state(f"farm-{target_uid}", f"{user_data.get('name', target_uid)}'s Farm")
            user_data['farm_state'] = state
        try:
            g.farm_state = state
        except Exception:
            pass
        return state

    # User not found — return blank state
    blank = get_blank_farm_state(f"farm-{target_uid}", "My Farm")
    return blank


def save_farm_state():
    """Persist current user's farm state to Supabase."""
    try:
        if not supabase:
            return
        state = FARM_STATE._get_current_object()
        farm_id = state.get('farm_id')
        if not farm_id or farm_id == 'admin':
            return

        update_data = {}
        for key in [
            "name", "lat", "lon", "polygon", "area_ha", "field_area_ha",
            "address", "soil_texture", "ksat", "depth_to_water", "annual_rainfall",
            "aquifer_transmissivity", "aquifer_storativity", "twi",
            "well_diameter", "well_depth", "static_water_level", "current_water_level",
            "sediment_depth", "dead_storage", "well_age_days",
            "pump_power_hp", "pump_flow_lpm"

        ]:
            db_key = "name" if key == "farm_name" else key
            val = state.get("farm_name" if key == "name" else key)
            if val is not None:
                update_data[db_key] = val

        if update_data:
            supabase.table('farms').update(update_data).eq('id', farm_id).execute()

        # Sync crops
        crops = state.get('crops', [])
        supabase.table('active_crops').delete().eq('farm_id', farm_id).execute()
        for c in crops:
            row = {
                "farm_id": farm_id,
                "crop_type": c.get('name', c.get('crop_type', 'Unknown')),
                "planting_date": c.get('planting_date'),
                "harvest_date": c.get('harvest_date'),
                "crop_area_ha": c.get('area', c.get('crop_area_ha')),
                "stage": c.get('stage'),
                "water_status": c.get('water', c.get('water_status')),
            }
            supabase.table('active_crops').insert(row).execute()
        
        # Sync maintenance logs
        logs = state.get('maintenance_logs', [])
        # Only keep last 100 logs for efficiency in this stub
        supabase.table('maintenance_logs').delete().eq('farm_id', farm_id).execute()
        for log in logs[:100]:
            log['farm_id'] = farm_id
            supabase.table('maintenance_logs').insert(log).execute()

    except Exception as e:
        logging.error(f"Error saving farm state: {e}")


FARM_STATE = LocalProxy(_get_current_farm_state)


# ──────────────────────────────────────────────────────────────────────────────
# Crop reference database
# ──────────────────────────────────────────────────────────────────────────────
CROP_DB = [
    {"name": "Tomato",    "kc_ini": 0.60, "kc_mid": 1.15, "kc_end": 0.80, "days_ini": 30, "days_dev": 40, "days_mid": 40,  "days_late": 25, "water_req_mm": 600,  "profit_per_ha": 85000, "climate": "Semi-arid"},
    {"name": "Cotton",    "kc_ini": 0.45, "kc_mid": 1.20, "kc_end": 0.60, "days_ini": 45, "days_dev": 90, "days_mid": 45,  "days_late": 45, "water_req_mm": 800,  "profit_per_ha": 60000, "climate": "Arid"},
    {"name": "Rice",      "kc_ini": 1.05, "kc_mid": 1.20, "kc_end": 0.90, "days_ini": 30, "days_dev": 30, "days_mid": 60,  "days_late": 30, "water_req_mm": 1200, "profit_per_ha": 45000, "climate": "Humid"},
    {"name": "Maize",     "kc_ini": 0.30, "kc_mid": 1.20, "kc_end": 0.60, "days_ini": 25, "days_dev": 40, "days_mid": 45,  "days_late": 30, "water_req_mm": 550,  "profit_per_ha": 40000, "climate": "Semi-arid"},
    {"name": "Wheat",     "kc_ini": 0.40, "kc_mid": 1.15, "kc_end": 0.40, "days_ini": 20, "days_dev": 60, "days_mid": 60,  "days_late": 40, "water_req_mm": 450,  "profit_per_ha": 35000, "climate": "Temperate"},
    {"name": "Sugarcane", "kc_ini": 0.40, "kc_mid": 1.25, "kc_end": 0.75, "days_ini": 35, "days_dev": 60, "days_mid": 190, "days_late": 60, "water_req_mm": 1500, "profit_per_ha": 55000, "climate": "Tropical"},
    {"name": "Vegetables","kc_ini": 0.35, "kc_mid": 1.05, "kc_end": 0.75, "days_ini": 20, "days_dev": 30, "days_mid": 40,  "days_late": 20, "water_req_mm": 400,  "profit_per_ha": 70000, "climate": "Semi-arid"},
    {"name": "Groundnut", "kc_ini": 0.40, "kc_mid": 1.15, "kc_end": 0.60, "days_ini": 25, "days_dev": 35, "days_mid": 45,  "days_late": 25, "water_req_mm": 500,  "profit_per_ha": 48000, "climate": "Semi-arid"},
    {"name": "Sunflower", "kc_ini": 0.35, "kc_mid": 1.10, "kc_end": 0.35, "days_ini": 20, "days_dev": 35, "days_mid": 45,  "days_late": 25, "water_req_mm": 600,  "profit_per_ha": 42000, "climate": "Semi-arid"},
    {"name": "Sorghum",   "kc_ini": 0.30, "kc_mid": 1.00, "kc_end": 0.55, "days_ini": 20, "days_dev": 30, "days_mid": 40,  "days_late": 30, "water_req_mm": 450,  "profit_per_ha": 38000, "climate": "Arid"},
]


def generate_water_level_history(days=30):
    records = []
    base = 7.0
    now = datetime.utcnow()
    for i in range(days * 24):
        ts = now - timedelta(hours=(days * 24 - i))
        hour = ts.hour
        pump = -0.05 if 8 <= hour <= 18 else 0.0
        noise = random.gauss(0, 0.02)
        rech = 0.01 * math.sin(math.pi * i / (24 * 7))
        base = max(3.0, min(12.0, base + pump + noise + rech))
        records.append({"timestamp": ts.strftime("%Y-%m-%dT%H:%M:%S"), "value": round(base, 3)})
    return records


def generate_ndvi_history():
    records = []
    now = datetime.utcnow()
    for i in range(0, 730, 5):
        ts = now - timedelta(days=(730 - i))
        doy = ts.timetuple().tm_yday
        seasonal = 0.5 + 0.3 * math.sin(2 * math.pi * (doy - 90) / 365)
        ndvi = max(0.1, min(0.9, seasonal + random.gauss(0, 0.03)))
        records.append({
            "date": ts.strftime("%Y-%m-%d"),
            "ndvi_mean": round(ndvi, 3),
            "ndvi_p25": round(ndvi - 0.05, 3),
            "ndvi_p75": round(ndvi + 0.05, 3),
        })
    return records


WATER_LEVEL_HISTORY = generate_water_level_history()
NDVI_HISTORY = generate_ndvi_history()