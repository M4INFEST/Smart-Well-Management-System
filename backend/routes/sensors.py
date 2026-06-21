"""routes/sensors.py — IoT Sensor Hub APIs"""
import random, math
from datetime import datetime
from flask import Blueprint, jsonify, request
from models.store import FARM_STATE
from models.algorithms import detect_sensor_anomaly, predict_sediment_accumulation

sensors_bp = Blueprint('sensors', __name__)

@sensors_bp.route('/', methods=['GET'])
def list_sensors():
    """listConnectedSensors — all sensors with live values."""
    sensors = []
    for s in FARM_STATE['sensors']:
        # Add slight random variation to simulate live readings
        live_val = s['value'] + random.gauss(0, s['value'] * 0.01)
        sensors.append({
            **s,
            "live_value": round(live_val, 2),
            "last_reading": datetime.utcnow().strftime("%H:%M:%S"),
            "signal_strength": random.randint(70, 99)
        })
    return jsonify({"sensors": sensors})

@sensors_bp.route('/anomaly/<sensor_id>', methods=['GET'])
def sensor_anomaly(sensor_id):
    """detectSensorAnomalyRealtime — CUSUM + Z-score + stuck test."""
    # Generate simulated history for this sensor
    s = next((x for x in FARM_STATE['sensors'] if x['id'] == sensor_id), None)
    if not s:
        return jsonify({"error": "Sensor not found"}), 404
    history = [s['value'] + random.gauss(0, 0.1) for _ in range(30)]
    result  = detect_sensor_anomaly(history)
    return jsonify({"sensor_id": sensor_id, "anomaly_result": result,
                    "history_count": len(history)})

@sensors_bp.route('/fusion', methods=['GET','POST'])
def sensor_fusion():
    """runSensorFusion — weighted least squares across sensors."""
    wl_sensors = [s for s in FARM_STATE['sensors'] if s['type'] == 'Water Level']
    rain       = next((s for s in FARM_STATE['sensors'] if s['type'] == 'Rain Gauge'), None)
    if not wl_sensors:
        return jsonify({"error": "No water level sensors"}), 400
    # Weights proportional to battery (proxy for reliability)
    vals = [s['value'] for s in wl_sensors]
    wts  = [s['battery']/100.0 for s in wl_sensors]
    fused = sum(v*w for v,w in zip(vals,wts)) / sum(wts)
    variance = sum(w*(v-fused)**2 for v,w in zip(vals,wts)) / sum(wts)
    return jsonify({
        "fused_water_level_m": round(fused, 3),
        "uncertainty_m":       round(math.sqrt(variance), 4),
        "n_sensors":           len(wl_sensors),
        "rain_mm":             rain['value'] if rain else 0.0
    })

@sensors_bp.route('/calibrate', methods=['POST'])
def calibrate():
    """triggerRecalibration — one-point offset calibration."""
    data = request.get_json() or {}
    sensor_id = data.get('sensor_id')
    reference = float(data.get('reference_reading', 7.0))
    s = next((x for x in FARM_STATE['sensors'] if x['id'] == sensor_id), None)
    if not s:
        return jsonify({"error": "Sensor not found"}), 404
    offset = reference - s['value']
    s['value'] = reference  # apply calibration
    return jsonify({
        "sensor_id":    sensor_id,
        "old_value":    round(s['value'] - offset, 3),
        "reference":    reference,
        "offset_m":     round(offset, 4),
        "calibrated_at": datetime.utcnow().isoformat()
    })

@sensors_bp.route('/battery/<sensor_id>', methods=['GET'])
def battery_life(sensor_id):
    """estimateSensorRemainingLife — exponential smoothing on consumption."""
    s = next((x for x in FARM_STATE['sensors'] if x['id'] == sensor_id), None)
    if not s:
        return jsonify({"error": "Sensor not found"}), 404
    battery_pct = s['battery']
    # Simulate daily consumption rate (exponential smoothing result)
    daily_consumption = random.uniform(0.5, 1.5)
    days_remaining    = int(battery_pct / daily_consumption)
    return jsonify({
        "sensor_id":       sensor_id,
        "battery_pct":     battery_pct,
        "daily_consumption_pct": round(daily_consumption, 2),
        "days_remaining":  days_remaining,
        "alert": battery_pct < 20
    })
