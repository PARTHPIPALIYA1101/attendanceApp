from flask import Flask, request, jsonify
from flask_cors import CORS
import secrets
import redis
import os
import sys
import time
import functools

# Make stdout UTF-8 so status emojis don't crash on Windows' cp1252 console.
try:
    sys.stdout.reconfigure(encoding="utf-8")
except (AttributeError, ValueError):
    pass

app = Flask(__name__)

# --- Configuration ---
# These values are securely set in the Azure App Service configuration.
REDIS_HOST = os.environ.get('REDIS_HOST')
REDIS_PASSWORD = os.environ.get('REDIS_PASSWORD')
REDIS_PORT = int(os.environ.get('REDIS_PORT', 6380))
REDIS_SSL = os.environ.get('REDIS_SSL', 'true').lower() == 'true'

# Shared secret that authenticates the teacher-only endpoints. The student
# APK never needs this; only the teacher client does. The endpoints fail
# CLOSED if this is not set, so the API is never accidentally left open.
TEACHER_API_KEY = os.environ.get('TEACHER_API_KEY')

# How long (seconds) a rotating token stays valid server-side. Acts as a
# backstop in case the teacher client stops polling for fresh tokens.
# Set to 0 to disable the expiry window.
TOKEN_TTL_SECONDS = int(os.environ.get('TOKEN_TTL_SECONDS', 15))

# CORS origins. '*' keeps the original open behaviour; set a comma-separated
# allowlist (e.g. "https://attend.example.edu") to lock it down in production.
_cors_env = os.environ.get('CORS_ORIGINS', '*').strip()
CORS_ORIGINS = '*' if _cors_env == '*' else [o.strip() for o in _cors_env.split(',') if o.strip()]
CORS(app, resources={r"/*": {"origins": CORS_ORIGINS}})

# Redis keys for the single active attendance session.
SESSION_DETAILS_KEY = "session:details"
SESSION_ATTENDEES_KEY = "session:attendees"


# --- Redis connection (with lazy reconnect) ---
def connect_redis():
    """Open a Redis connection, returning None instead of raising on failure."""
    try:
        client = redis.StrictRedis(
            host=REDIS_HOST,
            port=REDIS_PORT,
            password=REDIS_PASSWORD,
            ssl=REDIS_SSL,
            decode_responses=True,
            socket_connect_timeout=5,
            socket_timeout=5,
        )
        client.ping()
        print("✅ Successfully connected to Redis.")
        return client
    except Exception as e:
        print(f"❌ Error connecting to Redis: {e}")
        return None


r = connect_redis()


def get_redis():
    """Return a live Redis client, retrying the connection if it dropped."""
    global r
    if r is None:
        r = connect_redis()
    return r


# --- Helpers ---
def service_unavailable():
    return jsonify({"status": "error", "message": "Service temporarily unavailable."}), 503


def require_teacher_auth(view):
    """Reject teacher-endpoint calls that don't present the shared API key.

    Fails closed: if the server has no TEACHER_API_KEY configured, the
    endpoint refuses all requests rather than silently running unprotected.
    """
    @functools.wraps(view)
    def wrapper(*args, **kwargs):
        if not TEACHER_API_KEY:
            return jsonify({"status": "error", "message": "Server auth not configured."}), 500
        provided = request.headers.get("X-API-Key", "")
        if not secrets.compare_digest(provided, TEACHER_API_KEY):
            return jsonify({"status": "error", "message": "Unauthorized."}), 401
        return view(*args, **kwargs)
    return wrapper


def generate_token():
    return secrets.token_hex(16)


# --- API Endpoints ---
@app.route('/health', methods=['GET'])
def health():
    """Liveness/readiness probe for the cloud host."""
    client = get_redis()
    redis_ok = False
    if client is not None:
        try:
            redis_ok = bool(client.ping())
        except redis.RedisError:
            redis_ok = False
    return jsonify({"status": "ok" if redis_ok else "degraded", "redis": redis_ok}), (200 if redis_ok else 503)


@app.route('/start_attendance', methods=['POST'])
@require_teacher_auth
def start_attendance():
    data = request.get_json(silent=True)
    if not data or not str(data.get('bssid', '')).strip():
        return jsonify({"status": "error", "message": "BSSID is required."}), 400

    client = get_redis()
    if client is None:
        return service_unavailable()

    first_token = generate_token()
    teacher_bssid = str(data['bssid']).strip()
    teacher_name = str(data.get('teacher', '')).strip()
    try:
        pipe = client.pipeline()
        pipe.delete(SESSION_DETAILS_KEY, SESSION_ATTENDEES_KEY)
        pipe.hset(SESSION_DETAILS_KEY, mapping={
            "active": "True",
            "token": first_token,
            "token_issued_at": str(int(time.time())),
            "allowed_bssid": teacher_bssid,
            "teacher": teacher_name,
        })
        pipe.execute()
    except redis.RedisError as e:
        print(f"❌ Redis error in start_attendance: {e}")
        return service_unavailable()

    print(f"✅ Session started. Teacher: {teacher_name or 'N/A'} | BSSID: {teacher_bssid}")
    return jsonify({"status": "success", "token": first_token})


@app.route('/get_token', methods=['GET'])
@require_teacher_auth
def get_token():
    client = get_redis()
    if client is None:
        return service_unavailable()
    try:
        if client.hget(SESSION_DETAILS_KEY, "active") != "True":
            return jsonify({"status": "error", "message": "No active session."}), 403
        new_token = generate_token()
        client.hset(SESSION_DETAILS_KEY, mapping={
            "token": new_token,
            "token_issued_at": str(int(time.time())),
        })
    except redis.RedisError as e:
        print(f"❌ Redis error in get_token: {e}")
        return service_unavailable()
    # NOTE: returns a "status" field so the teacher client's QR-refresh loop
    # actually recognises success (previously it only sent {"token": ...}).
    return jsonify({"status": "success", "token": new_token})


@app.route('/attendance_list', methods=['GET'])
@require_teacher_auth
def attendance_list():
    """Return the current session's attendees. Called by the teacher client's
    "View Attendance" button (previously missing, so that button never worked)."""
    client = get_redis()
    if client is None:
        return service_unavailable()
    try:
        details = client.hgetall(SESSION_DETAILS_KEY)
        attendees = sorted(client.smembers(SESSION_ATTENDEES_KEY))
    except redis.RedisError as e:
        print(f"❌ Redis error in attendance_list: {e}")
        return service_unavailable()
    return jsonify({
        "status": "success",
        "active": details.get("active") == "True",
        "teacher": details.get("teacher"),
        "count": len(attendees),
        "attendance": attendees,
    })


@app.route('/stop_attendance', methods=['POST'])
@require_teacher_auth
def stop_attendance():
    client = get_redis()
    if client is None:
        return service_unavailable()
    try:
        # Read the final roster back before clearing it, so the teacher client
        # can persist/display it instead of losing the record on stop.
        attendees = sorted(client.smembers(SESSION_ATTENDEES_KEY))
        teacher = client.hget(SESSION_DETAILS_KEY, "teacher")
        client.delete(SESSION_DETAILS_KEY, SESSION_ATTENDEES_KEY)
    except redis.RedisError as e:
        print(f"❌ Redis error in stop_attendance: {e}")
        return service_unavailable()
    print(f"🛑 Session stopped. {len(attendees)} attendee(s) recorded.")
    return jsonify({
        "status": "success",
        "message": "Session stopped.",
        "teacher": teacher,
        "count": len(attendees),
        "attendance": attendees,
    })


@app.route('/mark_attendance', methods=['POST'])
def mark_attendance():
    # NOTE: intentionally NOT behind require_teacher_auth — this is the
    # student-facing endpoint hit by the published APK. The request/response
    # contract (roll_number, bssid, token -> {status, message}) is unchanged.
    client = get_redis()
    if client is None:
        return service_unavailable()
    try:
        session_data = client.hgetall(SESSION_DETAILS_KEY)
    except redis.RedisError as e:
        print(f"❌ Redis error in mark_attendance: {e}")
        return service_unavailable()

    if not session_data or session_data.get("active") != "True":
        return jsonify({"status": "error", "message": "No active attendance session."}), 403

    student_data = request.get_json(silent=True) or {}
    roll_number = student_data.get('roll_number')
    student_bssid = student_data.get('bssid')
    student_token = student_data.get('token')

    if not roll_number or not student_bssid or not student_token:
        return jsonify({"status": "error", "message": "roll_number, bssid and token are required."}), 400

    roll_number = str(roll_number).strip()

    try:
        if client.sismember(SESSION_ATTENDEES_KEY, roll_number):
            return jsonify({"status": "error", "message": "Attendance already marked."}), 409

        # Constant-time token compare avoids leaking the token via timing.
        token_ok = secrets.compare_digest(str(student_token), session_data.get("token", ""))

        # Server-side expiry: reject a token older than the rotation window,
        # even if the teacher client stopped fetching fresh ones.
        issued_at = int(session_data.get("token_issued_at", "0") or "0")
        not_expired = (TOKEN_TTL_SECONDS <= 0) or (int(time.time()) - issued_at <= TOKEN_TTL_SECONDS)

        if not token_ok or not not_expired:
            return jsonify({"status": "error", "message": "Invalid or expired QR code."}), 401

        if not secrets.compare_digest(str(student_bssid), session_data.get("allowed_bssid", "")):
            return jsonify({"status": "error", "message": "Wi-Fi network mismatch."}), 403

        # SADD is atomic and returns 0 if the roll number was already present,
        # closing the race between the SISMEMBER check above and this write.
        if client.sadd(SESSION_ATTENDEES_KEY, roll_number) == 0:
            return jsonify({"status": "error", "message": "Attendance already marked."}), 409
    except redis.RedisError as e:
        print(f"❌ Redis error in mark_attendance: {e}")
        return service_unavailable()

    print(f"✔️ Successful scan by Roll No: {roll_number}")
    return jsonify({"status": "success", "message": "Attendance marked successfully!"})


if __name__ == '__main__':
    # Local development only. In production this runs under gunicorn
    # (see requirements.txt / start command).
    app.run(host='0.0.0.0', port=int(os.environ.get('PORT', 5000)))
