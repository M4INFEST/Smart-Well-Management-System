"""routes/settings.py"""
from flask import Blueprint, jsonify, request
from models.store import FARM_STATE
settings_bp = Blueprint('settings', __name__)

@settings_bp.route('/', methods=['GET'])
def get_settings():
    return jsonify({
        "farm_name":   FARM_STATE['farm_name'],
        "farm_id":     FARM_STATE['farm_id'],
        "area_ha":     FARM_STATE['area_ha'],
        "notifications": {"email": True, "sms": False, "push": True},
        "thresholds": {
            "water_critical_pct": 20,
            "water_low_pct": 40,
            "ndvi_stress_threshold": 0.3
        },
        "integrations": {"weather_api": "OpenWeatherMap", "blockchain": "Hyperledger Fabric"}
    })

@settings_bp.route('/', methods=['POST'])
def update_settings():
    data = request.get_json() or {}
    if 'farm_name' in data:
        FARM_STATE['farm_name'] = data['farm_name']
    return jsonify({"status": "updated"})
