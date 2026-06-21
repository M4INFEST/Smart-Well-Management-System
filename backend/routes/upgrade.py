"""
routes/upgrades.py
==================
All upgrade features for Smart Well System.
Uses the existing FARM_STATE LocalProxy + supabase pattern — no new ORM.

Register in backend/app.py:
    from routes.upgrades import upgrades_bp
    app.register_blueprint(upgrades_bp, url_prefix='/api/upgrades')

Requires migration_upgrades.sql to have been run in Supabase first.
"""
import json
import math
import logging
import random
import time
from datetime import datetime, date, timedelta

from flask import Blueprint, jsonify, request, session

from models.store import FARM_STATE, save_farm_state, CROP_DB

try:
    from db import supabase
except ImportError:
    supabase = None

upgrades_bp = Blueprint('upgrades', __name__)
logger = logging.getLogger('upgrades')

# ── Crop coefficients (Kc) — mid-season values ──────────────────────────────
CROP_KC = {
    'Rice': 1.20, 'Wheat': 0.95, 'Sugarcane': 1.25, 'Cotton': 0.85,
    'Maize': 1.00, 'Vegetables': 0.95, 'Groundnut': 0.90, 'Sunflower': 1.00,
    'Sorghum': 0.90, 'Pulses': 0.90, 'Ragi': 0.90, 'Banana': 1.10,
    'Turmeric': 1.00, 'Coconut': 1.00, 'Other': 1.00,
}

# ── Soil irrigation interval (days between waterings) ───────────────────────
SOIL_INTERVAL = {
    'Sandy': 2, 'Sandy Loam': 2, 'Loam': 3, 'Clay Loam': 4,
    'Clay': 4, 'Silty Loam': 3, 'Black Cotton': 4, 'Red Laterite': 2,
}

# ── Crop stage day ranges {crop: [(stage, day_start, day_end)]} ─────────────
CROP_STAGE_DAYS = {
    'Rice':      [('Sowing',0,7),('Germination',8,21),('Vegetative',22,60),
                  ('Flowering',61,85),('Grain Fill',86,105),('Maturity',106,120),('Harvest',121,150)],
    'Wheat':     [('Sowing',0,7),('Germination',8,20),('Vegetative',21,55),
                  ('Flowering',56,75),('Grain Fill',76,100),('Maturity',101,115),('Harvest',116,140)],
    'Sugarcane': [('Sowing',0,14),('Germination',15,45),('Vegetative',46,120),
                  ('Flowering',121,270),('Maturity',271,330),('Harvest',331,360)],
    'Cotton':    [('Sowing',0,10),('Germination',11,25),('Vegetative',26,65),
                  ('Flowering',66,100),('Grain Fill',101,140),('Maturity',141,165),('Harvest',166,180)],
    'Maize':     [('Sowing',0,7),('Germination',8,20),('Vegetative',21,50),
                  ('Flowering',51,70),('Grain Fill',71,95),('Maturity',96,110),('Harvest',111,120)],
    'Groundnut': [('Sowing',0,7),('Germination',8,20),('Vegetative',21,45),
                  ('Flowering',46,75),('Grain Fill',76,100),('Maturity',101,115),('Harvest',116,130)],
    'Vegetables':[('Sowing',0,7),('Germination',8,18),('Vegetative',19,40),
                  ('Flowering',41,60),('Grain Fill',61,70),('Maturity',71,75),('Harvest',76,90)],
}

# ── MSP prices 2025-26 (Rs/quintal) ─────────────────────────────────────────
_BASE_MSP = {
    'Rice': 2369, 'Wheat': 2585, 'Maize': 2265, 'Sugarcane': 340,
    'Cotton': 7521, 'Groundnut': 7263, 'Pulses': 6500, 'Sorghum': 3371,
    'Sunflower': 7280, 'Vegetables': 1800, 'Ragi': 4290, 'Banana': 1200,
    'Turmeric': 7000, 'Coconut': 3200, 'Other': 2000,
}

# ── Pump electricity constants ───────────────────────────────────────────────
_KW_PER_HP = 0.746


# ════════════════════════════════════════════════════════════════════════════
# HELPERS
# ════════════════════════════════════════════════════════════════════════════

def _farm_id() -> str:
    return FARM_STATE.get('farm_id', 'unknown')


def _uid() -> str:
    return session.get('viewing_user_id') or session.get('user_id') or 'unknown'


def _net_well_litres() -> float:
    """Usable well water in litres using existing FARM_STATE fields."""
    r = (FARM_STATE.get('well_diameter') or 2.0) / 2.0
    wl = FARM_STATE.get('current_water_level') or 0
    sd = FARM_STATE.get('sediment_depth') or 0
    ds = FARM_STATE.get('dead_storage') or 0
    usable = max(0.0, wl - sd - ds)
    return math.pi * r * r * usable * 1000  # m³ → litres


def _eto_today() -> float:
    """Get ETo from weather cache or default 5 mm/day for Tamil Nadu."""
    try:
        from routes.dashboard import _weather_cache
        data = _weather_cache.get('data')
        if data and data.get('forecast'):
            return float(data['forecast'][0].get('eto_mm', 5.0))
    except Exception:
        pass
    return 5.0


def _auto_stage(crop_name: str, sowing_date_str: str) -> str:
    """Return current growth stage based on days elapsed since sowing."""
    if not sowing_date_str:
        return 'Sowing'
    try:
        sow = date.fromisoformat(str(sowing_date_str)[:10])
        days = (date.today() - sow).days
        for stage_name, start, end in CROP_STAGE_DAYS.get(crop_name, []):
            if start <= days <= end:
                return stage_name
        stages = CROP_STAGE_DAYS.get(crop_name, [])
        if stages and days > stages[-1][2]:
            return stages[-1][0]
    except Exception:
        pass
    return 'Sowing'


def _current_season() -> str:
    m = date.today().month
    if 6 <= m <= 11:
        return f'Kharif {date.today().year}'
    return f"Rabi {date.today().year}-{str(date.today().year + 1)[2:]}"


def _polygon_area_ha(coords: list) -> float:
    """Shoelace formula: lat/lon list → hectares."""
    n = len(coords)
    if n < 3:
        return 0.0
    lat0 = coords[0][0]
    m_lat = 111320.0
    m_lon = 111320.0 * math.cos(math.radians(lat0))
    pts = [(c[1] * m_lon, c[0] * m_lat) for c in coords]
    area = 0.0
    for i in range(n):
        j = (i + 1) % n
        area += pts[i][0] * pts[j][1]
        area -= pts[j][0] * pts[i][1]
    return abs(area) / 2.0 / 10000.0


def _eb_tariff() -> float:
    if supabase:
        try:
            fid = _farm_id()
            r = supabase.table('farms').select('eb_tariff_per_unit').eq('id', fid).execute()
            if r.data and r.data[0].get('eb_tariff_per_unit'):
                return float(r.data[0]['eb_tariff_per_unit'])
        except Exception:
            pass
    return 5.5  # TN default


def _pump_flow_lpm() -> float:
    return float(FARM_STATE.get('pump_flow_lpm') or 100.0)


def _pump_hp() -> float:
    return float(FARM_STATE.get('pump_power_hp') or 5.0)


def _soil_type() -> str:
    if supabase:
        try:
            r = supabase.table('farms').select('soil_type').eq('id', _farm_id()).execute()
            if r.data and r.data[0].get('soil_type'):
                return r.data[0]['soil_type']
        except Exception:
            pass
    return FARM_STATE.get('soil_texture') or 'Loam'


def _language() -> str:
    if supabase:
        try:
            r = supabase.table('farms').select('language').eq('id', _farm_id()).execute()
            if r.data and r.data[0].get('language'):
                return r.data[0]['language']
        except Exception:
            pass
    return 'en'


def _recharge_rate() -> float:
    if supabase:
        try:
            r = supabase.table('farms').select('recharge_rate_m_hr').eq('id', _farm_id()).execute()
            if r.data and r.data[0].get('recharge_rate_m_hr'):
                return float(r.data[0]['recharge_rate_m_hr'])
        except Exception:
            pass
    return 0.5


def _get_crops() -> list:
    """Get crops from FARM_STATE (already loaded from Supabase by store.py)."""
    crops = list(FARM_STATE.get('crops') or [])
    # Normalise field names — store.py maps crop_type→name, crop_area_ha→area, water_status→water
    result = []
    for c in crops:
        # polygon may be stored as a JSON string in Supabase — ensure it's a list
        poly = c.get('polygon', [])
        if isinstance(poly, str):
            try:
                poly = json.loads(poly)
            except Exception:
                poly = []

        # area may be under different keys or strings
        try:
            area_val = float(c.get('area') or c.get('crop_area_ha') or 1.0)
        except Exception:
            try:
                area_val = float(str(c.get('area') or c.get('crop_area_ha') or '1').strip())
            except Exception:
                area_val = 1.0

        result.append({
            'id':           c.get('id', 0),
            'name':         c.get('name') or c.get('crop_type', 'Rice'),
            'area':         area_val,
            'stage':        c.get('stage', 'Sowing'),
            'water':        c.get('water') or c.get('water_status', 'pending'),
            'polygon':      poly or [],
            'sowing_date':  c.get('sowing_date') or c.get('planting_date'),
        })
    return result


# ════════════════════════════════════════════════════════════════════════════
# 1. FARM SETTINGS — GET / POST
# ════════════════════════════════════════════════════════════════════════════

@upgrades_bp.route('/farm', methods=['GET'])
def get_farm():
    """Return current farm state + upgrade-specific fields."""
    crops = _get_crops()
    # Auto-advance stages
    if supabase:
        try:
            fid = _farm_id()
            for c in crops:
                if c.get('sowing_date'):
                    new_stage = _auto_stage(c['name'], c['sowing_date'])
                    if new_stage != c['stage']:
                        c['stage'] = new_stage
                        supabase.table('active_crops').update(
                            {'stage': new_stage}
                        ).eq('id', c['id']).execute()
        except Exception as e:
            logger.warning(f'stage auto-advance: {e}')

    return jsonify({
        **{k: FARM_STATE.get(k) for k in [
            'farm_id', 'farm_name', 'lat', 'lon', 'field_area_ha',
            'area_ha', 'well_depth', 'well_diameter', 'sediment_depth',
            'dead_storage', 'current_water_level', 'pump_power_hp',
            'pump_flow_lpm', 'configured',
        ]},
        'soil_type':            _soil_type(),
        'language':             _language(),
        'recharge_rate_m_hr':   _recharge_rate(),
        'eb_tariff_per_unit':   _eb_tariff(),
        'crops':                crops,
    })


@upgrades_bp.route('/farm', methods=['POST'])
def update_farm():
    """Update upgrade-specific farm fields (soil_type, language, tariff, recharge)."""
    data = request.get_json() or {}
    fid = _farm_id()

    # These fields go into the farms table (upgrade columns)
    upgrade_fields = {}
    if 'soil_type' in data:
        upgrade_fields['soil_type'] = data['soil_type']
    if 'language' in data:
        upgrade_fields['language'] = data['language']
    if 'eb_tariff_per_unit' in data:
        upgrade_fields['eb_tariff_per_unit'] = float(data['eb_tariff_per_unit'])
    if 'recharge_rate_m_hr' in data:
        upgrade_fields['recharge_rate_m_hr'] = float(data['recharge_rate_m_hr'])

    if upgrade_fields and supabase:
        try:
            supabase.table('farms').update(upgrade_fields).eq('id', fid).execute()
        except Exception as e:
            logger.error(f'farm upgrade fields update: {e}')

    # Core fields go through existing FARM_STATE mechanism
    core_fields = {k: v for k, v in data.items()
                   if k in ('farm_name', 'lat', 'lon', 'field_area_ha',
                             'well_depth', 'well_diameter', 'sediment_depth',
                             'dead_storage', 'pump_power_hp', 'pump_flow_lpm')}
    for k, v in core_fields.items():
        if v is not None:
            try:
                FARM_STATE[k] = float(v) if k not in ('farm_name',) else v
            except (ValueError, TypeError):
                FARM_STATE[k] = v

    try:
        save_farm_state()
    except Exception as e:
        logger.warning(f'save_farm_state: {e}')

    return jsonify({'success': True})


# ════════════════════════════════════════════════════════════════════════════
# 2. CROPS — add with GPS polygon + sowing_date
# ════════════════════════════════════════════════════════════════════════════

@upgrades_bp.route('/crops', methods=['GET'])
def list_crops():
    crops = _get_crops()
    return jsonify({'crops': crops, 'count': len(crops)})


@upgrades_bp.route('/crops', methods=['POST'])
def add_crop():
    """Add crop zone. Accepts polygon (auto-calculates area) + sowing_date."""
    data = request.get_json() or {}
    logger.info('add_crop called with data: %s', data)
    fid = _farm_id()

    polygon = data.get('polygon', [])
    area_ha = float(data.get('area', data.get('area_ha', 1.0)))
    if len(polygon) >= 3:
        area_ha = round(_polygon_area_ha(polygon), 4)

    sowing_date = data.get('sowing_date') or data.get('planting_date')
    stage = data.get('stage', 'Sowing')
    if sowing_date:
        stage = _auto_stage(data.get('name', 'Rice'), sowing_date)

    row = {
        'farm_id':       fid,
        'crop_type':     data.get('name', 'Rice'),
        'crop_area_ha':  area_ha,
        'stage':         stage,
        'water_status':  data.get('water', 'pending'),
        'polygon':       json.dumps(polygon) if polygon else '[]',
        'sowing_date':   sowing_date,
    }

    if supabase:
        try:
            res = supabase.table('active_crops').insert(row).execute()
            new_id = res.data[0]['id'] if res.data else None
        except Exception as e:
            logger.error(f'add_crop supabase: {e}')
            return jsonify({'success': False, 'error': str(e)}), 500
    else:
        new_id = int(time.time() % 100000)

    logger.info('add_crop created id: %s for farm %s', new_id, fid)

    # Sync into FARM_STATE so existing pages see it immediately
    crops = list(FARM_STATE.get('crops') or [])
    crops.append({
        'id': new_id, 'name': row['crop_type'],
        'area': area_ha, 'stage': stage,
        'water': row['water_status'],
        'polygon': polygon, 'sowing_date': sowing_date,
    })
    FARM_STATE['crops'] = crops

    return jsonify({
        'success': True,
        'crop': {
            'id': new_id, 'name': row['crop_type'], 'area': area_ha,
            'stage': stage, 'water': row['water_status'],
            'polygon': polygon, 'sowing_date': sowing_date,
        }
    })


@upgrades_bp.route('/crops/<int:crop_id>', methods=['PUT'])
def update_crop(crop_id: int):
    data = request.get_json() or {}

    update = {}
    if 'polygon' in data and len(data['polygon']) >= 3:
        update['polygon'] = json.dumps(data['polygon'])
        update['crop_area_ha'] = round(_polygon_area_ha(data['polygon']), 4)
    if 'area' in data and 'polygon' not in data:
        update['crop_area_ha'] = float(data['area'])
    if 'name' in data:
        update['crop_type'] = data['name']
    if 'stage' in data:
        update['stage'] = data['stage']
    if 'water' in data:
        update['water_status'] = data['water']
    if 'sowing_date' in data:
        update['sowing_date'] = data['sowing_date']
        update['stage'] = _auto_stage(data.get('name', 'Rice'), data['sowing_date'])

    if update and supabase:
        try:
            supabase.table('active_crops').update(update).eq('id', crop_id).execute()
        except Exception as e:
            logger.error(f'update_crop: {e}')
            return jsonify({'success': False, 'error': str(e)}), 500

    # Sync FARM_STATE
    crops = list(FARM_STATE.get('crops') or [])
    for c in crops:
        if int(c.get('id', 0)) == crop_id:
            if 'crop_type' in update:   c['name']  = update['crop_type']
            if 'crop_area_ha' in update: c['area'] = update['crop_area_ha']
            if 'stage' in update:       c['stage'] = update['stage']
            if 'water_status' in update: c['water'] = update['water_status']
            if 'polygon' in update:     c['polygon'] = data.get('polygon', [])
            if 'sowing_date' in update: c['sowing_date'] = data['sowing_date']
            break
    FARM_STATE['crops'] = crops

    return jsonify({'success': True})


@upgrades_bp.route('/crops/<int:crop_id>', methods=['DELETE'])
def delete_crop(crop_id: int):
    if supabase:
        try:
            supabase.table('active_crops').delete().eq('id', crop_id).execute()
        except Exception as e:
            logger.error(f'delete_crop: {e}')

    crops = [c for c in list(FARM_STATE.get('crops') or [])
             if int(c.get('id', 0)) != crop_id]
    FARM_STATE['crops'] = crops

    return jsonify({'success': True})


# ════════════════════════════════════════════════════════════════════════════
# 3. WATER NEED CALCULATOR — ETc per crop, science-based
# ════════════════════════════════════════════════════════════════════════════

@upgrades_bp.route('/water-needs', methods=['GET'])
def water_needs():
    """
    Returns per-crop water need in litres.
    Formula: ETc = ETo × Kc  →  Litres = ETc × area_ha × 10,000
    Irrigation interval adjusted for soil type.
    """
    eto = _eto_today()
    soil = _soil_type()
    interval = SOIL_INTERVAL.get(soil, 3)
    crops = _get_crops()
    well_litres = _net_well_litres()
    pump_lpm = _pump_flow_lpm()
    pump_hp = _pump_hp()
    tariff = _eb_tariff()

    results = []
    for c in crops:
        kc = CROP_KC.get(c['name'], 1.0)
        etc_mm = eto * kc
        litres_day = etc_mm * c['area'] * 10000
        total_litres = litres_day * interval
        pump_hours = total_litres / (pump_lpm * 60) if pump_lpm > 0 else 0
        kw = pump_hp * _KW_PER_HP
        cost_rs = round(pump_hours * kw * tariff, 2)

        results.append({
            'crop_id':        c['id'],
            'crop_name':      c['name'],
            'area_ha':        round(c['area'], 2),
            'kc':             kc,
            'eto_mm':         round(eto, 2),
            'etc_mm_day':     round(etc_mm, 2),
            'litres_per_day': round(litres_day),
            'interval_days':  interval,
            'total_litres':   round(total_litres),
            'pump_hours':     round(pump_hours, 2),
            'cost_rs':        cost_rs,
            'water_status':   c['water'],
        })

    total_needed = sum(r['total_litres'] for r in results)
    deficit = max(0, total_needed - well_litres)

    return jsonify({
        'eto_mm':           round(eto, 2),
        'soil_type':        soil,
        'interval_days':    interval,
        'total_needed_L':   round(total_needed),
        'well_volume_L':    round(well_litres),
        'deficit_L':        round(deficit),
        'sufficient':       deficit == 0,
        'crops':            results,
    })


# ════════════════════════════════════════════════════════════════════════════
# 4. IRRIGATION SCHEDULE — daily pump plan
# ════════════════════════════════════════════════════════════════════════════

@upgrades_bp.route('/schedule', methods=['GET'])
def irrigation_schedule():
    """Sequential pump schedule for all un-watered crops starting 6 AM."""
    eto = _eto_today()
    soil = _soil_type()
    interval = SOIL_INTERVAL.get(soil, 3)
    pump_lpm = _pump_flow_lpm()
    pump_hp = _pump_hp()
    tariff = _eb_tariff()
    crops = _get_crops()

    schedule = []
    start_hour = 6.0

    for c in crops:
        if c['water'] == 'watered':
            continue
        kc = CROP_KC.get(c['name'], 1.0)
        litres = eto * kc * c['area'] * 10000 * interval
        pump_h = litres / (pump_lpm * 60) if pump_lpm > 0 else 0
        kw = pump_hp * _KW_PER_HP
        cost_rs = round(pump_h * kw * tariff, 2)

        h, m = int(start_hour), int((start_hour % 1) * 60)
        end_h = start_hour + pump_h
        eh, em = int(end_h), int((end_h % 1) * 60)

        schedule.append({
            'crop_id':    c['id'],
            'crop_name':  c['name'],
            'area_ha':    round(c['area'], 2),
            'start_time': f'{h:02d}:{m:02d}',
            'end_time':   f'{eh:02d}:{em:02d}',
            'pump_hours': round(pump_h, 2),
            'litres':     round(litres),
            'cost_rs':    cost_rs,
        })
        start_hour = end_h + 0.25  # 15 min gap

    return jsonify({
        'date':     date.today().isoformat(),
        'schedule': schedule,
        'crops_pending': len(schedule),
    })


# ════════════════════════════════════════════════════════════════════════════
# 5. WELL RECHARGE TIME PREDICTOR
# ════════════════════════════════════════════════════════════════════════════

@upgrades_bp.route('/well-recharge', methods=['GET'])
def well_recharge():
    """Predict when well recovers to target % after pumping."""
    target_pct = float(request.args.get('target_pct', 80))
    well_depth = float(FARM_STATE.get('well_depth') or 12)
    well_dia   = float(FARM_STATE.get('well_diameter') or 2)
    current_wl = float(FARM_STATE.get('current_water_level') or 0)
    dead       = float(FARM_STATE.get('dead_storage') or 0.2)
    sed        = float(FARM_STATE.get('sediment_depth') or 0.5)

    max_h = well_depth - dead - sed
    curr_h = max(0.0, current_wl - dead - sed)
    current_pct = (curr_h / max_h * 100) if max_h > 0 else 0

    target_h = max_h * (target_pct / 100)
    deficit_h = max(0.0, target_h - curr_h)

    rr = _recharge_rate()
    hours_to_recover = round(deficit_h / rr, 2) if rr > 0 and deficit_h > 0 else 0.0
    ready_at = datetime.now() + timedelta(hours=hours_to_recover)

    return jsonify({
        'current_level_m':   round(current_wl, 2),
        'current_pct':       round(current_pct, 1),
        'target_pct':        target_pct,
        'hours_to_recover':  hours_to_recover,
        'ready_at':          ready_at.strftime('%Y-%m-%d %H:%M'),
        'ready_at_time':     ready_at.strftime('%I:%M %p'),
        'safe_to_pump':      current_pct >= target_pct,
        'recharge_rate_m_hr': rr,
    })


# ════════════════════════════════════════════════════════════════════════════
# 6. PUMP LOG — record run + electricity cost
# ════════════════════════════════════════════════════════════════════════════

@upgrades_bp.route('/pump-log', methods=['POST'])
def log_pump_run():
    data = request.get_json() or {}
    fid = _farm_id()
    duration_h = float(data.get('duration_hours', 0))
    pump_lpm = _pump_flow_lpm()
    pump_hp = _pump_hp()
    tariff = _eb_tariff()

    litres_pumped = pump_lpm * 60 * duration_h
    kw = pump_hp * _KW_PER_HP
    cost_rs = round(duration_h * kw * tariff, 2)

    row = {
        'farm_id':            fid,
        'crop_id':            data.get('crop_id'),
        'duration_hours':     duration_h,
        'litres_pumped':      round(litres_pumped),
        'litres_planned':     float(data.get('litres_planned', 0)),
        'cost_rs':            cost_rs,
        'water_level_before': data.get('water_level_before'),
        'water_level_after':  data.get('water_level_after'),
    }

    log_id = None
    if supabase:
        try:
            res = supabase.table('pump_logs').insert(row).execute()
            log_id = res.data[0]['id'] if res.data else None
        except Exception as e:
            logger.error(f'pump_log insert: {e}')

    # Update well level + mark crop as watered in FARM_STATE
    if data.get('water_level_after') is not None:
        FARM_STATE['current_water_level'] = float(data['water_level_after'])

    crop_id = data.get('crop_id')
    if crop_id:
        crops = list(FARM_STATE.get('crops') or [])
        for c in crops:
            if int(c.get('id', 0)) == int(crop_id):
                c['water'] = 'watered'
                if supabase:
                    try:
                        supabase.table('active_crops').update(
                            {'water_status': 'watered'}
                        ).eq('id', crop_id).execute()
                    except Exception:
                        pass
                break
        FARM_STATE['crops'] = crops

    try:
        save_farm_state()
    except Exception:
        pass

    return jsonify({
        'success':       True,
        'log_id':        log_id,
        'litres_pumped': round(litres_pumped),
        'cost_rs':       cost_rs,
        'duration_hours': duration_h,
    })


@upgrades_bp.route('/electricity-summary', methods=['GET'])
def electricity_summary():
    """Monthly electricity cost vs last month."""
    fid = _farm_id()
    if not supabase:
        return jsonify({'error': 'Supabase not configured'}), 503

    now = datetime.utcnow()
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    last_start  = (month_start - timedelta(days=1)).replace(day=1)

    def _fetch(start, end):
        try:
                sb = supabase
                if sb is None:
                    return []
                r = sb.table('pump_logs') \
                    .select('duration_hours,litres_pumped,cost_rs') \
                    .eq('farm_id', fid) \
                    .gte('started_at', start.isoformat()) \
                    .lt('started_at', end.isoformat()) \
                    .execute()
                return r.data or []
        except Exception as e:
            logger.error(f'electricity fetch: {e}')
            return []

    this_logs = _fetch(month_start, now)
    last_logs = _fetch(last_start, month_start)

    def _sum(logs):
        return {
            'cost_rs':   round(sum(l.get('cost_rs', 0) for l in logs), 2),
            'hours':     round(sum(l.get('duration_hours', 0) for l in logs), 2),
            'litres':    round(sum(l.get('litres_pumped', 0) for l in logs)),
            'pump_runs': len(logs),
        }

    this_m = _sum(this_logs)
    last_m = _sum(last_logs)
    savings = round(last_m['cost_rs'] - this_m['cost_rs'], 2)

    return jsonify({
        'this_month':  this_m,
        'last_month':  last_m,
        'savings_rs':  savings,
        'savings_pct': round(savings / last_m['cost_rs'] * 100, 1) if last_m['cost_rs'] > 0 else 0,
    })


# ════════════════════════════════════════════════════════════════════════════
# 7. WATER BUDGET — planned vs actual
# ════════════════════════════════════════════════════════════════════════════

@upgrades_bp.route('/water-budget', methods=['GET'])
def water_budget():
    fid = _farm_id()
    if not supabase:
        return jsonify({'error': 'Supabase not configured'}), 503

    week_start = (datetime.utcnow() - timedelta(days=7)).isoformat()
    try:
        r = supabase.table('pump_logs') \
            .select('litres_pumped,litres_planned') \
            .eq('farm_id', fid) \
            .gte('started_at', week_start) \
            .execute()
        logs = r.data or []
    except Exception as e:
        logger.error(f'water_budget: {e}')
        logs = []

    planned = sum(l.get('litres_planned', 0) for l in logs)
    actual  = sum(l.get('litres_pumped', 0) for l in logs)
    var_pct = round((actual - planned) / planned * 100, 1) if planned > 0 else 0

    return jsonify({
        'period':           '7 days',
        'planned_litres':   round(planned),
        'actual_litres':    round(actual),
        'variance_litres':  round(actual - planned),
        'variance_pct':     var_pct,
        'over_irrigated':   var_pct > 10,
        'under_irrigated':  var_pct < -10,
        'pump_runs':        len(logs),
    })


# ════════════════════════════════════════════════════════════════════════════
# 8. GOVT SCHEME ALERTS — filtered to farm's crops
# ════════════════════════════════════════════════════════════════════════════

@upgrades_bp.route('/schemes', methods=['GET'])
def govt_schemes():
    lang = request.args.get('lang', _language())
    crop_names = [c['name'].lower() for c in _get_crops()]
    today = date.today()

    schemes = []
    if supabase:
        try:
            r = supabase.table('govt_schemes').select('*').execute()
            schemes = r.data or []
        except Exception as e:
            logger.error(f'schemes fetch: {e}')

    result = []
    for s in schemes:
        eligible = s.get('eligible_crops', 'all')
        if eligible != 'all':
            eligible_list = [e.strip().lower() for e in eligible.split(',')]
            if not any(cn in eligible_list for cn in crop_names):
                continue

        days_rem = None
        urgent = False
        if s.get('deadline'):
            try:
                dl = date.fromisoformat(str(s['deadline'])[:10])
                days_rem = (dl - today).days
                urgent = days_rem <= 7
            except Exception:
                pass

        result.append({
            **s,
            'display_name': s.get('name_ta', s['name']) if lang == 'ta' and s.get('name_ta') else s['name'],
            'days_remaining': days_rem,
            'urgent': urgent,
        })

    result.sort(key=lambda x: (not x['urgent'], x.get('days_remaining') or 999))
    return jsonify({'schemes': result, 'count': len(result), 'language': lang})


# ════════════════════════════════════════════════════════════════════════════
# 9. MARKET PRICES — Agmarknet or MSP fallback
# ════════════════════════════════════════════════════════════════════════════

_price_cache: dict = {}
_price_cache_ts: float = 0.0


@upgrades_bp.route('/market-prices', methods=['GET'])
def market_prices():
    """
    Fetch mandi prices for farm's crops.
    Set AGMARKNET_API_KEY in .env for live data; falls back to MSP.
    """
    global _price_cache, _price_cache_ts

    import os
    api_key = os.environ.get('DATA_GOV_API_KEY', '')
    crop_names = list({c['name'] for c in _get_crops()})
    district = request.args.get(
        'district',
        FARM_STATE.get('farm_profile', {}).get('location', 'Coimbatore')
        if isinstance(FARM_STATE.get('farm_profile'), dict) else 'Coimbatore'
    )

    if time.time() - _price_cache_ts > 86400:  # refresh daily
        _price_cache = {}

    prices = {}
    for crop in crop_names:
        if crop in _price_cache:
            prices[crop] = _price_cache[crop]
            continue

        entry = _fetch_one_price(crop, district, api_key)
        _price_cache[crop] = entry
        prices[crop] = entry

    _price_cache_ts = time.time()

    return jsonify({
        'prices': prices,
        'district': district,
        'source': 'agmarknet' if api_key else 'MSP 2025-26',
        'as_of': date.today().isoformat(),
    })


def _fetch_one_price(crop: str, district: str, api_key: str) -> dict:
    base = _BASE_MSP.get(crop, 2000)
    if api_key:
        try:
            try:
                import requests as req_lib  # type: ignore
            except Exception:
                req_lib = None
            if req_lib is not None:
                r = req_lib.get(
                    'https://api.data.gov.in/resource/9ef84268-d588-465a-a308-a864a43d0070',
                    params={
                        'api-key': api_key, 'format': 'json', 'limit': 5,
                        'filters[commodity]': crop,
                        'filters[state]': 'Tamil Nadu',
                        'filters[district]': district,
                    },
                    timeout=6,
                )
                if r.ok:
                    records = r.json().get('records', [])
                    if records:
                        modal = float(records[0].get('modal_price', base))
                        return {
                            'price_per_quintal': round(modal),
                            'msp_per_quintal':   base,
                            'mandi':             records[0].get('market', district),
                            'date':              records[0].get('arrival_date', date.today().isoformat()),
                            'source':            'agmarknet',
                            'signal':            _price_signal(modal, base),
                        }
        except Exception as e:
            logger.info(f'agmarknet fetch for {crop}: {e}')

    # Realistic daily variation ±6% around MSP
    random.seed(date.today().toordinal() + hash(crop) % 100)
    price = round(base * random.uniform(0.94, 1.08))
    return {
        'price_per_quintal': price,
        'msp_per_quintal':   base,
        'mandi':             f'{district} APMC (simulated)',
        'date':              date.today().isoformat(),
        'source':            'simulated',
        'signal':            _price_signal(price, base),
    }


def _price_signal(current: float, base: float) -> str:
    pct = (current - base) / base * 100
    if pct >= 5:  return 'good_sell'
    if pct >= 0:  return 'neutral'
    return 'wait'


# ════════════════════════════════════════════════════════════════════════════
# 10. HARVEST LOG — season yield tracking
# ════════════════════════════════════════════════════════════════════════════

@upgrades_bp.route('/harvest', methods=['GET'])
def list_harvests():
    fid = _farm_id()
    if not supabase:
        return jsonify({'harvests': [], 'error': 'Supabase not configured'})

    try:
        r = supabase.table('harvest_logs') \
            .select('*') \
            .eq('farm_id', fid) \
            .order('harvest_date', desc=True) \
            .execute()
        logs = r.data or []
    except Exception as e:
        logger.error(f'harvest list: {e}')
        logs = []

    for h in logs:
        area = h.get('area_ha') or 1
        h['yield_per_ha'] = round(h.get('yield_kg', 0) / area, 1) if area > 0 else 0

    return jsonify({'harvests': logs, 'count': len(logs)})


@upgrades_bp.route('/harvest', methods=['POST'])
def add_harvest():
    fid = _farm_id()
    data = request.get_json() or {}

    area_ha  = float(data.get('area_ha', 1.0))
    yield_kg = float(data.get('yield_kg', 0))
    price    = float(data.get('market_price_per_quintal', 0))
    revenue  = round((yield_kg / 100) * price, 2)

    row = {
        'farm_id':                  fid,
        'crop_id':                  data.get('crop_id'),
        'crop_name':                data.get('crop_name', 'Rice'),
        'season':                   data.get('season', _current_season()),
        'harvest_date':             data.get('harvest_date', date.today().isoformat()),
        'area_ha':                  area_ha,
        'yield_kg':                 yield_kg,
        'market_price_per_quintal': price,
        'revenue_rs':               revenue,
        'notes':                    data.get('notes', ''),
    }

    new_id = None
    if supabase:
        try:
            res = supabase.table('harvest_logs').insert(row).execute()
            new_id = res.data[0]['id'] if res.data else None
        except Exception as e:
            logger.error(f'harvest insert: {e}')
            return jsonify({'success': False, 'error': str(e)}), 500

    return jsonify({
        'success': True,
        'harvest': {**row, 'id': new_id, 'yield_per_ha': round(yield_kg / area_ha, 1)},
    })


# ════════════════════════════════════════════════════════════════════════════
# 11. LANGUAGE PREFERENCE
# ════════════════════════════════════════════════════════════════════════════

@upgrades_bp.route('/language', methods=['GET'])
def get_language():
    return jsonify({'language': _language()})


@upgrades_bp.route('/language', methods=['POST'])
def set_language():
    data = request.get_json() or {}
    lang = data.get('lang', 'en')
    if lang not in ('en', 'ta'):
        return jsonify({'error': 'Supported: en, ta'}), 400

    if supabase:
        try:
            supabase.table('farms').update({'language': lang}).eq('id', _farm_id()).execute()
        except Exception as e:
            logger.error(f'language set: {e}')

    return jsonify({'success': True, 'language': lang})


# ════════════════════════════════════════════════════════════════════════════
# 12. WELL RECHARGE SETTINGS UPDATE
# ════════════════════════════════════════════════════════════════════════════

@upgrades_bp.route('/well-settings', methods=['POST'])
def update_well_settings():
    """Update upgrade-specific well params (recharge rate, EB tariff)."""
    data = request.get_json() or {}
    update = {}
    if 'recharge_rate_m_hr' in data:
        update['recharge_rate_m_hr'] = float(data['recharge_rate_m_hr'])
    if 'eb_tariff_per_unit' in data:
        update['eb_tariff_per_unit'] = float(data['eb_tariff_per_unit'])
    if 'soil_type' in data:
        update['soil_type'] = data['soil_type']

    if update and supabase:
        try:
            supabase.table('farms').update(update).eq('id', _farm_id()).execute()
        except Exception as e:
            logger.error(f'well settings: {e}')
            return jsonify({'success': False, 'error': str(e)}), 500

    return jsonify({'success': True, **update})