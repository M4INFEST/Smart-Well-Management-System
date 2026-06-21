from flask import Blueprint, request, jsonify, session
from models.store import USERS, get_default_farm_state
import copy

auth_bp = Blueprint('auth', __name__)

@auth_bp.route('/login', methods=['POST'])
def login():
    data = request.get_json()
    username = data.get('username')
    password = data.get('password')

    try:
        from db import supabase
        if supabase:
            res = supabase.table('users').select('*').eq('username', username).execute()
            if res.data:
                user = res.data[0]
                if user['password_hash'] == password:
                    session['username'] = username
                    session['role'] = user['role']
                    session['user_id'] = username
                    
                    if user['role'] == 'admin':
                         session['viewing_user_id'] = None
                    else:
                         session['viewing_user_id'] = username

                    return jsonify({
                        "success": True, 
                        "user": {
                            "username": user['username'],
                            "role": user['role'],
                            "name": user.get('name', '')
                        }
                    })
    except Exception as e:
        print(f"Login error: {e}")
        pass
    
    # Fallback for dev mode
    user = USERS.get(username)
    if user and user['password'] == password:
        session['username'] = username
        session['role'] = user['role']
        session['user_id'] = username
        
        if user['role'] == 'admin':
             session['viewing_user_id'] = None
        else:
             session['viewing_user_id'] = username

        return jsonify({
            "success": True, 
            "user": {
                "username": user['username'],
                "role": user['role'],
                "name": user.get('name', '')
            }
        })
    
    return jsonify({"success": False, "message": "Invalid credentials"}), 401

@auth_bp.route('/signup', methods=['POST'])
def signup():
    data = request.get_json()
    username = data.get('username')
    password = data.get('password')
    mobile = data.get('mobile', '0000000000')
    name = data.get('name', username)

    try:
        from db import supabase
        if supabase:
            # Check user
            check = supabase.table('users').select('*').eq('username', username).execute()
            if check.data:
                return jsonify({"success": False, "message": "User already exists"}), 400
            
            # Create a new farm
            farm_id = f"farm-{username}"
            from models.store import get_default_farm_state
            defaults = get_default_farm_state(farm_id, f"{name}'s Farm")
            
            new_farm = {
                "id": farm_id,
                "name": f"{name}'s Farm",
                "lat": defaults['lat'],
                "lon": defaults['lon'],
                "polygon": defaults['polygon'],
                "area_ha": defaults['area_ha'],
                "field_area_ha": defaults['field_area_ha'],
                "address": defaults['address']
            }
            supabase.table('farms').insert(new_farm).execute()
            
            new_user = {
                "username": username,
                "password_hash": password,
                "role": "user",
                "name": name,
                "mobile": mobile,
                "farm_id": farm_id
            }
            supabase.table('users').insert(new_user).execute()
            
            session['username'] = username
            session['role'] = 'user'
            session['user_id'] = username
            session['viewing_user_id'] = username

            return jsonify({"success": True, "user": {"username": username, "role": "user", "name": name}})
    except Exception as e:
        print(f"Signup error: {e}")
        pass

    if username in USERS:
        return jsonify({"success": False, "message": "User already exists"}), 400

    USERS[username] = {
        "username": username,
        "password": password,
        "mobile": mobile,
        "role": "user",
        "name": name,
        "farm_state": get_default_farm_state(f"farm-{len(USERS)}", f"{name}'s Farm")
    }

    session['username'] = username
    session['role'] = 'user'
    session['user_id'] = username
    session['viewing_user_id'] = username

    return jsonify({"success": True, "user": {"username": username, "role": "user", "name": name}})

@auth_bp.route('/logout', methods=['POST', 'GET'])
def logout():
    session.clear()
    return jsonify({"success": True})

@auth_bp.route('/status', methods=['GET'])
def status():
    if 'username' in session:
        try:
            from db import supabase
            if supabase:
                res = supabase.table('users').select('*').eq('username', session['username']).execute()
                if res.data:
                    user = res.data[0]
                    return jsonify({
                        "logged_in": True,
                        "user": {
                            "username": user['username'],
                            "role": user['role'],
                            "name": user.get('name', '')
                        },
                        "viewing_user_id": session.get('viewing_user_id')
                    })
        except Exception as e:
            pass
            
        user = USERS.get(session['username'])
        if user:
            return jsonify({
                "logged_in": True,
                "user": {
                    "username": user['username'],
                    "role": user['role'],
                    "name": user.get('name', '')
                },
                "viewing_user_id": session.get('viewing_user_id')
            })
    return jsonify({"logged_in": False})

@auth_bp.route('/select-user', methods=['POST'])
def select_user():
    if session.get('role') != 'admin':
        return jsonify({"success": False, "message": "Admin only"}), 403
    
    data = request.get_json()
    target_user_id = data.get('user_id')
    
    if target_user_id == 'all':
        session['viewing_user_id'] = target_user_id
        return jsonify({"success": True, "viewing_user_id": target_user_id})
        
    try:
        from db import supabase
        if supabase:
            res = supabase.table('users').select('*').eq('username', target_user_id).execute()
            if res.data:
                session['viewing_user_id'] = target_user_id
                return jsonify({"success": True, "viewing_user_id": target_user_id})
    except Exception as e:
        pass
    
    if target_user_id in USERS:
        session['viewing_user_id'] = target_user_id
        return jsonify({"success": True, "viewing_user_id": target_user_id})
    
    return jsonify({"success": False, "message": "Invalid user"}), 400

@auth_bp.route('/list-farmers', methods=['GET'])
def list_farmers():
    try:
        from db import supabase
        if supabase:
            res = supabase.table('users').select('username, name').eq('role', 'user').execute()
            if res.data:
                farmers = [{"id": u['username'], "name": u.get('name', u['username'])} for u in res.data]
                return jsonify({"farmers": farmers})
    except Exception as e:
        pass
        
    farmers = [{"id": u, "name": USERS[u].get('name', u)} for u in USERS if USERS[u]['role'] == 'user']
    return jsonify({"farmers": farmers})
