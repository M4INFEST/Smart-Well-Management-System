from routes.app import app

if __name__ == '__main__':
    # Reuse the Flask app defined in routes/app.py
    app.run(host='0.0.0.0', port=5000, debug=True)
