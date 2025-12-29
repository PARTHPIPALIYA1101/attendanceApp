from flask import Flask, request, jsonify
from flask_cors import CORS
import secrets
import redis
import os

app = Flask(__name__)
CORS(app) # Enable Cross-Origin Resource Sharing
#trigger
# --- Configuration ---
# These values will be securely set in the Azure App Service configuration.
REDIS_HOST = os.environ.get('REDIS_HOST')
REDIS_PASSWORD = os.environ.get('REDIS_PASSWORD')
REDIS_PORT = int(os.environ.get('REDIS_PORT', 6380))

try:
    # Connect to Azure Redis, which requires SSL
    r = redis.StrictRedis(
        host=REDIS_HOST,
        port=REDIS_PORT,
        password=REDIS_PASSWORD,
        ssl=True,
        decode_responses=True
    )
    r.ping()
    print("✅ Successfully connected to Redis.")
except Exception as e:
    print(f"❌ Error connecting to Redis: {e}")

# --- API Endpoints ---
# (The rest of your API functions like /start_attendance, /get_token, etc., go here)
# (This code is identical to the one from the "rewrite the code so it runs on the internet perfectly" step)
@app.route('/start_attendance', methods=['POST'])
def start_attendance():
    data = request.get_json()
    if not data or 'bssid' not in data:
        return jsonify({"status": "error", "message": "BSSID is required."}), 400
    first_token = generate_token()
    teacher_bssid = data['bssid']
    pipe = r.pipeline()
    pipe.delete("session:details", "session:attendees")
    pipe.hset("session:details", mapping={
        "active": "True",
        "token": first_token,
        "allowed_bssid": teacher_bssid
    })
    pipe.execute()
    print(f"✅ Session started. BSSID: {teacher_bssid}")
    return jsonify({"status": "success", "token": first_token})

@app.route('/get_token', methods=['GET'])
def get_token():
    if not r.hget("session:details", "active"):
        return jsonify({"status": "error", "message": "No active session."}), 403
    new_token = generate_token()
    r.hset("session:details", "token", new_token)
    return jsonify({"token": new_token})

@app.route('/stop_attendance', methods=['POST'])
def stop_attendance():
    r.delete("session:details", "session:attendees")
    print("🛑 Session stopped.")
    return jsonify({"status": "success", "message": "Session stopped."})

@app.route('/mark_attendance', methods=['POST'])
def mark_attendance():
    session_data = r.hgetall("session:details")
    if not session_data or session_data.get("active") != "True":
        return jsonify({"status": "error", "message": "No active attendance session."}), 403
    student_data = request.get_json()
    roll_number = student_data.get('roll_number')
    student_bssid = student_data.get('bssid')
    student_token = student_data.get('token')
    if r.sismember("session:attendees", roll_number):
        return jsonify({"status": "error", "message": "Attendance already marked."}), 409
    if student_token != session_data.get("token"):
        return jsonify({"status": "error", "message": "Invalid or expired QR code."}), 401
    if student_bssid != session_data.get("allowed_bssid"):
        return jsonify({"status": "error", "message": "Wi-Fi network mismatch."}), 403
    r.sadd("session:attendees", roll_number)
    print(f"✔️ Successful scan by Roll No: {roll_number}")
    return jsonify({"status": "success", "message": "Attendance marked successfully!"})

def generate_token():
    return secrets.token_hex(16)
