# Automated Student Attendance Monitoring and Analytics System for Colleges

This solution makes creating reliable attendance records feasible by using simple multi-factor autentication standards which work on existing infrastructure.

## Features:
-> Start, Scan, Mark. Easy 3 step attendance proccess which make a 10 minute attendance roll call into a 2 minute <catchword>

-> Attendance records and insights created automatically.(In Development)

-> Dynamic QR and network BSSID based verification makes proxies a thing of the past.

## Installation:

!! Notice: This is just a proof of concept model for the idea and doesn't represent the actual implementation of the production app. !!

### Server:
Deploy the server using a cloud service of your choice, then set these
environment variables on the host:

| Variable | Required | Purpose |
| --- | --- | --- |
| `REDIS_HOST` / `REDIS_PASSWORD` / `REDIS_PORT` | yes | Redis connection (Azure Redis uses SSL on 6380). |
| `REDIS_SSL` | no | `true` (default) for Azure Redis; `false` for local Redis. |
| `TEACHER_API_KEY` | **yes** | Shared secret protecting the teacher-only endpoints. The server fails closed if it is not set. Generate one with `python -c "import secrets; print(secrets.token_hex(24))"`. |
| `TOKEN_TTL_SECONDS` | no | Server-side token expiry window (default `15`). |
| `CORS_ORIGINS` | no | `*` (default) or a comma-separated allowlist of front-end origins. |

Run under a production WSGI server, e.g.:
```
gunicorn -w 4 -b 0.0.0.0:8000 main:app
```

### Teacher's client:
1. Open teachersclient.py using a text editor and change this line so it points to your server
```
SERVER_URL = "<urlofyoursever>"
```

2. Set the `TEACHER_API_KEY` environment variable to the **same** value used on the server, so the client can authenticate:
```
# Windows (PowerShell):  $env:TEACHER_API_KEY = "your-secret"
# macOS/Linux:           export TEACHER_API_KEY="your-secret"
```

3. Install the required packages
```
pip install -r requirements.txt
```
4. Execute the file
```
python -u teachersclient.py
```
### Student's client:
1. Download the APK located in /studentsclient
2. Open the file in your phone and hit install.
3. Android might try to prevent you from installing an APK from an unknown source, so, goto Settings > Special app access > Install unknown apps > Chrome. Toggle the Allow from this source switch.
4. Try to install again.

 
## Usage:
1. Start the sever.
2. Start the Teacher's client and click on **_Start Attendance_**.
3. Start the Student's client and enter the Server URL in the textbox.(Only in testing versions)
4. Scan the generated QR visible on the teacher's client.
5. Enter the roll number and hit Mark Attendance.

## API Reference:
All teacher endpoints require an `X-API-Key: <TEACHER_API_KEY>` header.
The student endpoint (`/mark_attendance`) is public, matching the published APK.

| Method | Endpoint | Auth | Purpose |
| --- | --- | --- | --- |
| GET | `/health` | none | Liveness probe (`200` ok / `503` degraded). |
| POST | `/start_attendance` | teacher | Begin a session; returns the first QR token. |
| GET | `/get_token` | teacher | Rotate and fetch the current QR token. |
| GET | `/attendance_list` | teacher | Current roster of present roll numbers. |
| POST | `/stop_attendance` | teacher | End the session; returns the final roster. |
| POST | `/mark_attendance` | none | Student marks present (`roll_number`, `bssid`, `token`). |

## Security model (defense-in-depth, honestly scoped):
This is a proof of concept. The factors raise the **cost** of proxy attendance
rather than making it cryptographically impossible:
* **Rotating tokens** — each `/get_token` invalidates the previous token, and tokens
  also expire server-side after `TOKEN_TTL_SECONDS`. Tokens are compared in constant time.
* **BSSID check** — confirms the student is on the classroom Wi-Fi (note: BSSID is
  spoofable on a rooted device; it is one layer, not a guarantee).
* **Duplicate prevention** — atomic `SADD` makes a roll number markable only once per session.
* **Authenticated teacher endpoints** — only holders of `TEACHER_API_KEY` can start/stop/rotate.

## Expected Improvements/Additions:
1. Improved security in Student's client.
   * Prevent sending multiple attendance requests from a single device. (By using dual apps or similar tricks)
   * Bind the mark to an authenticated student identity (so a leaked QR can't be redeemed for another roll number).
2. Persist completed sessions to a durable store (e.g. MySQL) for history/analytics — currently the live session lives only in Redis.
3. Attendance Analytics (Powered By AI)
4. Multiple BSSID whitelisting (If the general area is served by multiple APs)
5. Multi-session support (the server currently tracks a single active class at a time).






