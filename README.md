# Automated Student Attendance Monitoring and Analytics System for Colleges

This solution makes creating reliable attendance records feasible by using simple multi-factor autentication standards which work on existing infrastructure.

## Features:
-> Start, Scan, Mark. Easy 3 step attendance proccess which make a 10 minute attendance roll call into a 2 minute <catchword>

-> Attendance records and insights created automatically.(In Development)

-> Dynamic QR and network BSSID based verification makes proxies a thing of the past.

## Installation:

!! Notice: This is just a proof of concept model for the idea and doesn't represent the actual implementation of the production app. !!

### Server:
Deploy the server using a cloud service of your choice.


### Teacher's client:
1. Open teachersclient.py using a text editor and change this line so it points to your server
```
SERVER_URL = "<urlofyoursever>"
```

2. Install the required packages
```
pip install -r requirements.txt
```
3. Execute the file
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

## Expected Improvements/Additions:
1. Improved security in Student's client.
   * Prevent sending multiple attendance requests from a single device. (By using dual apps or similar tricks)
   * General security practices like HMAC to prevent data from unauthorized apps.
2. Attendance Analytics (Powered By AI)
3. Mutiple BSSID whitelisting (If the general area is served by multiple APs)






