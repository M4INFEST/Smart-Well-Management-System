"""
Smart Well Management & Crop Suitability System
Main Flask Application Entry Point
"""
import os
import json
import threading
import time
import math
import random
from datetime import datetime, timedelta
from flask import Flask, render_template, request, jsonify, send_file, abort
from io import BytesIO
from dotenv import load_dotenv

load_dotenv()
import warnings
try:
    from requests import RequestsDependencyWarning
except Exception:
    try:
        from requests.exceptions import RequestsDependencyWarning
    except Exception:
        RequestsDependencyWarning = None

if RequestsDependencyWarning is not None:
    warnings.filterwarnings("ignore", category=RequestsDependencyWarning)

# Import route blueprints
from routes.farm_management import farm_management_bp
from routes.well            import well_bp
from routes.sensors         import sensors_bp
from routes.satellite       import satellite_bp
from routes.crop            import crop_bp
from routes.settings        import settings_bp
from routes.auth            import auth_bp

import pathlib

# Resolve absolute paths for templates and static to avoid TemplateNotFound
_HERE = pathlib.Path(__file__).resolve()
_ROOT = _HERE.parents[2].resolve()  # move up from backend/routes -> workspace root
_TEMPLATES = str(_ROOT.joinpath('frontend', 'templates'))
_STATIC = str(_ROOT.joinpath('frontend', 'static'))

app = Flask(
    __name__,
    template_folder=_TEMPLATES,
    static_folder=_STATIC,
)
app.secret_key = os.environ.get('SECRET_KEY', 'smartwell-dev-secret-2025')

# Register blueprints (all under /api)
app.register_blueprint(auth_bp,             url_prefix='/api/auth')
app.register_blueprint(farm_management_bp,   url_prefix='/api/farm_management')
app.register_blueprint(well_bp,             url_prefix='/api/well')
app.register_blueprint(sensors_bp,          url_prefix='/api/sensors')
app.register_blueprint(satellite_bp,        url_prefix='/api/satellite')
app.register_blueprint(crop_bp,             url_prefix='/api/crop')
app.register_blueprint(settings_bp,         url_prefix='/api/settings')

# Frontend page routes (SPA-style)
PAGES = [
    ('/login',           'login'),
    ('/',                'index'),
    ('/farm_management', 'farm_management'),
    ('/well',            'well'),
    ('/sensors',         'sensors'),
    ('/satellite',       'satellite'),
    ('/crop',            'crop'),
    ('/settings',        'settings'),
]

from flask import session, redirect, url_for

# Helper to create view functions for templates
def make_view(tpl_name):
    def view():
        # Protect specific routes based on role or simple login check
        if tpl_name != 'login':
            if 'username' not in session:
                return redirect(url_for('page_login'))
                
        # Redirect authenticated users away from the login page
        if tpl_name == 'login' and 'username' in session:
            return redirect(url_for('page_index'))

        return render_template(f'{tpl_name}.html')
    return view

for route, tpl in PAGES:
    endpoint = f'page_{tpl}'
    app.add_url_rule(route, endpoint=endpoint, view_func=make_view(tpl))

@app.route('/api/health')
def health():
    return jsonify({
        'status': 'ok',
        'timestamp': datetime.utcnow().isoformat(),
        'version': '1.0.0'
    })

@app.errorhandler(404)
def not_found(e):
    return jsonify({'error': 'Not found'}), 404

@app.errorhandler(500)
def server_error(e):
    return jsonify({'error': 'Internal server error', 'detail': str(e)}), 500

@app.after_request
def auto_save_db(response):
    # Only save on state-modifying requests that succeed
    if request.method in ['POST', 'PUT', 'DELETE'] and response.status_code < 400:
        try:
            from models.store import save_farm_state
            save_farm_state()
        except Exception as e:
            print(f"Error auto-saving to DB: {e}")
    return response

if __name__ == '__main__':
    print("=" * 60)
    print("  Smart Well Management System - Starting Backend")
    print("  URL: http://localhost:5000")
    print("=" * 60)
    app.run(host='0.0.0.0', port=5000, debug=True)