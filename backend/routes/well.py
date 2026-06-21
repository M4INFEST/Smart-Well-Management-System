"""routes/well.py — Well Configuration & Digital Twin APIs"""
import math, random
from datetime import datetime, timedelta
from flask import Blueprint, jsonify, request
from models.store import FARM_STATE, WATER_LEVEL_HISTORY
from models.algorithms import (
    calculate_well_volume, compute_net_water_quantity,
    predict_well_recovery, theis_drawdown,
    predict_sediment_accumulation, KalmanFilter
)

well_bp = Blueprint('well', __name__)
_kf = KalmanFilter()


@well_bp.route('/volume', methods=['POST'])
def well_volume():
    """calculateWellVolume — compute total storage volume."""
    data = request.get_json() or {}
    diameter = float(data.get('diameter', FARM_STATE['well_diameter']))
    depth     = float(data.get('depth',    FARM_STATE['well_depth']))
    swl       = float(data.get('static_water_level', FARM_STATE['static_water_level']))
    result = calculate_well_volume(diameter, depth, swl)
    return jsonify(result)


@well_bp.route('/net-water', methods=['GET'])
def net_water():
    """computeNetWaterQuantity — usable water accounting for sediment/dead storage."""
    fs = FARM_STATE
    result = compute_net_water_quantity(
        fs['current_water_level'], fs['well_depth'],
        fs['sediment_depth'], fs['dead_storage'], fs['well_diameter']
    )
    return jsonify(result)


@well_bp.route('/config', methods=['GET'])
def get_config():
    """Return full well configuration."""
    fs = FARM_STATE
    vol = calculate_well_volume(fs['well_diameter'], fs['well_depth'], fs['static_water_level'])
    net = compute_net_water_quantity(
        fs['current_water_level'], fs['well_depth'],
        fs['sediment_depth'], fs['dead_storage'], fs['well_diameter']
    )
    return jsonify({
        "diameter_m":        fs['well_diameter'],
        "depth_m":           fs['well_depth'],
        "static_water_level":fs['static_water_level'],
        "current_level_m":   fs['current_water_level'],
        "sediment_depth_m":  fs['sediment_depth'],
        "dead_storage_m":    fs['dead_storage'],
        "well_age_days":     fs['well_age_days'],
        "total_volume":      vol,
        "net_water":         net
    })


@well_bp.route('/config', methods=['POST'])
def update_config():
    """Update well configuration."""
    data = request.get_json() or {}
    for key in ['well_diameter','well_depth','static_water_level',
                'current_water_level','sediment_depth','dead_storage']:
        if key in data:
            FARM_STATE[key] = float(data[key])
    return jsonify({"status": "updated", "config": {k: FARM_STATE[k] for k in
        ['well_diameter','well_depth','static_water_level','current_water_level']}})


@well_bp.route('/sensor-readings', methods=['GET'])
def sensor_readings():
    """connectIoTSensor / runKalmanFilter — filtered real-time readings."""
    raw_readings = [h['value'] for h in WATER_LEVEL_HISTORY[-50:]]
    result = _kf.filter_readings(raw_readings[-10:])
    return jsonify({
        "filtered_readings": result,
        "latest_filtered": result[-1] if result else None
    })


@well_bp.route('/recovery', methods=['POST'])
def well_recovery():
    """predictWellRecovery — Theis recovery equation."""
    data = request.get_json() or {}
    pump_rate = float(data.get('pump_rate_ls', 2.0))
    duration  = float(data.get('duration_hr',  4.0))
    T = FARM_STATE['aquifer_transmissivity']
    S = FARM_STATE['aquifer_storativity']
    result = predict_well_recovery(pump_rate, duration, T, S,
                                   well_radius=FARM_STATE['well_diameter']/2)
    return jsonify(result)


@well_bp.route('/interference', methods=['POST'])
def well_interference():
    """computeWellInterferenceZone — Theis superposition for multiple wells."""
    data  = request.get_json() or {}
    wells = data.get('wells', [
        {"distance_m": 50, "pump_rate_ls": 2.0},
        {"distance_m": 120,"pump_rate_ls": 1.5}
    ])
    T = FARM_STATE['aquifer_transmissivity']
    S = FARM_STATE['aquifer_storativity']
    t_sec = 3600 * 4  # 4 hours
    total_drawdown = 0.0
    individual = []
    for w in wells:
        s = theis_drawdown(
            Q=w['pump_rate_ls']/1000, T=T, S=S,
            r=w['distance_m'], t=t_sec
        )
        total_drawdown += s
        individual.append({
            "distance_m": w['distance_m'],
            "pump_rate_ls": w['pump_rate_ls'],
            "drawdown_m": round(s, 4)
        })
    return jsonify({
        "total_drawdown_m": round(total_drawdown, 4),
        "individual_wells": individual,
        "interference_radius_m": round(math.sqrt(4 * T * t_sec / S), 1)
    })


@well_bp.route('/sediment', methods=['GET'])
def sediment():
    """runSedimentAccumulationModel."""
    turbidity = [s['value'] for s in FARM_STATE['sensors'] if s['type'] == 'Turbidity']
    result = predict_sediment_accumulation(
        FARM_STATE['well_age_days'], turbidity
    )
    return jsonify(result)


@well_bp.route('/history', methods=['GET'])
def water_level_history():
    """Water level history for charts."""
    days = int(request.args.get('days', 7))
    points = days * 24
    history = WATER_LEVEL_HISTORY[-points:]
    return jsonify({
        "history": history,
        "count": len(history)
    })
