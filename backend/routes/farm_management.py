"""routes/farm_management.py — Farm Management & Command Center APIs"""
import math, random, time, os
try:
    import requests  # type: ignore
except Exception:
    requests = None
from datetime import datetime, timedelta
from flask import Blueprint, jsonify, request, session
from models.store import FARM_STATE, WATER_LEVEL_HISTORY, save_farm_state
from routes import crop as crop_routes
from models.algorithms import compute_net_water_quantity, penman_monteith_eto, KalmanFilter


farm_management_bp = Blueprint('farm_management', __name__)
_kf = KalmanFilter()

# ... (weather cache and helpers remain the same)

@farm_management_bp.route('/data', methods=['GET'])
def get_farm_data():
    """Returns data specifically for the farm management page."""
    fs = FARM_STATE
    return jsonify({
        "farm_name":     fs.get('farm_name', 'My Farm'),
        "farm_id":       fs.get('farm_id', 'unknown'),
        "lat":           fs.get('lat', 11.0168),
        "lon":           fs.get('lon', 76.9558),
        "field_area_ha": fs.get('field_area_ha', 2.0),
        "area_ha":       fs.get('area_ha', 2.0),
        "crops":         fs.get('crops', [])
    })

@farm_management_bp.route('/metrics', methods=['GET'])
def get_metrics():
    # ... (content of get_metrics)
    fs = FARM_STATE
    configured = fs.get('configured', False)
    
    # Only compute if well is configured
    net = {"percentage_full": 0, "status": "Not Configured", "net_volume_m3": 0}
    if configured and all(fs.get(k) is not None for k in ['current_water_level', 'well_depth', 'sediment_depth', 'dead_storage', 'well_diameter']):
        try:
            net = compute_net_water_quantity(
                fs['current_water_level'], fs['well_depth'],
                fs['sediment_depth'], fs['dead_storage'], fs['well_diameter']
            )
        except Exception:
            pass

    crops = fs.get('crops', [])
    crop_summary = crops[0].get('name', 'None') if crops else (fs.get('crop_type') or 'Not Set')

    return jsonify({
        "farm_name":          fs.get('farm_name', 'My Farm'),
        "farm_id":            fs.get('farm_id', 'unknown'),
        "well_level_pct":     net['percentage_full'],
        "well_status":        net['status'],
        "net_water_volume":   net['net_volume_m3'],
        "current_level_m":    fs.get('current_water_level'),
        "crop_type":          crop_summary,
        "crops":              crops,
        "configured":         configured,
        "timestamp":          datetime.utcnow().isoformat()
    })

@farm_management_bp.route('/live-level', methods=['GET'])
def live_level():
    base = FARM_STATE.get('current_water_level')
    if base is None:
        base = 7.0
        allow_write = True
    else:
        allow_write = False

    raw  = base + random.gauss(0, 0.05)
    raw  = max(2.0, min(15.0, raw))
    _kf.predict()
    _kf.update([raw])
    filtered = float(_kf.x[0, 0])
    ci = 1.96 * math.sqrt(_kf.P[0, 0])
    
    if allow_write:
        FARM_STATE['current_water_level'] = round(filtered, 3)
    return jsonify({
        "raw_m":      round(raw, 3),
        "filtered_m": round(filtered, 3),
        "ci_lower":   round(filtered - ci, 3),
        "ci_upper":   round(filtered + ci, 3),
        "configured": True,
        "timestamp":  datetime.utcnow().isoformat()
    })

@farm_management_bp.route('/weather', methods=['GET'])
def weather_forecast():
    global _weather_cache
    lat = float(request.args.get('lat', FARM_STATE.get('lat', 11.0168)))
    lon = float(request.args.get('lon', FARM_STATE.get('lon', 76.9558)))
    now = time.time()
    if _weather_cache["data"] and now < _weather_cache["expires"]:
        return jsonify(_weather_cache["data"])
    data = _fetch_openweather(lat, lon) or _simulated_weather(lat, lon)
    _weather_cache = {"data": data, "expires": now + WEATHER_CACHE_TTL}
    return jsonify(data)

@farm_management_bp.route('/satellite-thumbnail', methods=['GET'])
def satellite_thumbnail():
    ndvi = round(0.55 + random.gauss(0, 0.05), 3)
    stress_pct = round(max(0, min(100, (0.7 - ndvi) / 0.7 * 100)), 1)
    return jsonify({
        "ndvi_mean":       ndvi,
        "ndvi_class":      "Good" if ndvi > 0.5 else "Stressed" if ndvi > 0.3 else "Very Stressed",
        "stress_area_pct": stress_pct,
        "last_overpass":   (datetime.utcnow() - timedelta(hours=random.randint(2, 24))).strftime("%Y-%m-%d %H:%M"),
        "cloud_cover_pct": round(random.uniform(0, 20), 1)
    })

@farm_management_bp.route('/well-config', methods=['GET'])
def get_well_config():
    fs = FARM_STATE
    return jsonify({
        "farm_name":           fs.get('farm_name'),
        "farm_id":             fs.get('farm_id'),
        "well_depth":          fs.get('well_depth'),
        "well_diameter":       fs.get('well_diameter'),
        "sediment_depth":      fs.get('sediment_depth'),
        "dead_storage":        fs.get('dead_storage'),
        "current_water_level": fs.get('current_water_level'),
        "static_water_level":  fs.get('static_water_level'),
        "crop_type":           fs.get('crop_type'),
        "pump_power_hp":       fs.get('pump_power_hp'),
        "pump_flow_lpm":       fs.get('pump_flow_lpm'),
        "lat":                 fs.get('lat'),
        "lon":                 fs.get('lon'),
        "field_area_ha":       fs.get('field_area_ha'),
        "area_ha":             fs.get('area_ha'),
        "soil_texture":        fs.get('soil_texture'),
        "annual_rainfall":     fs.get('annual_rainfall'),
        "configured":          fs.get('configured', False),
    })

@farm_management_bp.route('/well-config', methods=['POST'])
def update_well_config():
    data = request.get_json(force=True)
    if not data:
        return jsonify({"error": "No data provided"}), 400
    allowed = {
        'farm_name', 'well_depth', 'well_diameter', 'sediment_depth',
        'dead_storage', 'current_water_level', 'crop_type',
        'pump_power_hp', 'pump_flow_lpm', 'lat', 'lon', 'field_area_ha'
    }
    for key in allowed:
        if key in data:
            if data[key] == "" or data[key] is None:
                continue
            try:
                FARM_STATE[key] = float(data[key]) if key not in ('farm_name', 'crop_type') else data[key]
            except (ValueError, TypeError):
                FARM_STATE[key] = data[key]
    FARM_STATE['current_water_level'] = min(FARM_STATE.get('current_water_level', 0), FARM_STATE.get('well_depth', 100))
    net = compute_net_water_quantity(
        FARM_STATE.get('current_water_level', 0), FARM_STATE.get('well_depth', 0),
        FARM_STATE.get('sediment_depth', 0), FARM_STATE.get('dead_storage', 0),
        FARM_STATE.get('well_diameter', 0)
    )
    global _weather_cache
    _weather_cache = {"data": None, "expires": 0}
    return jsonify({
        "success":          True,
        "message":          "Well configuration saved successfully",
        "net_water_volume": net['net_volume_m3'],
        "percentage_full":  net['percentage_full'],
        "status":           net['status'],
    })

@farm_management_bp.route('/map-data', methods=['GET'])
def map_data():
    lat = FARM_STATE.get('lat', 11.0168)
    lon = FARM_STATE.get('lon', 76.9558)
    area_ha = FARM_STATE.get('field_area_ha', 2.0)
    offset = math.sqrt(area_ha * 1e4) / 2 / 111320
    boundary = [[lat - offset, lon - offset], [lat - offset, lon + offset], [lat + offset, lon + offset], [lat + offset, lon - offset]]
    return jsonify({"lat": lat, "lon": lon, "farm_name": FARM_STATE.get('farm_name', 'My Farm'), "well_depth": FARM_STATE.get('well_depth', 15.0), "field_area_ha": area_ha, "boundary": boundary, "zoom": 15})

@farm_management_bp.route('/crops', methods=['GET'])
def get_crops():
    return jsonify(FARM_STATE.get('crops', []))

@farm_management_bp.route('/crops', methods=['POST'])
def update_crops():
    data = request.get_json()
    if data is not None:
        FARM_STATE['crops'] = data
        try:
            uid = session.get('viewing_user_id') or session.get('user_id') or 'unknown'
            crop_routes._PER_USER_CROPS[uid] = data
            crop_routes._invalidate_cache(uid)
        except Exception: pass
        try: save_farm_state()
        except Exception: pass
    return jsonify({'success': True, 'crops': FARM_STATE.get('crops', [])})