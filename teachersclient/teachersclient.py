import tkinter as tk
from tkinter import messagebox
import requests
import qrcode
from PIL import Image, ImageTk
import threading
import time
import subprocess
import os
import sys

# Make stdout UTF-8 so prints don't crash on Windows' cp1252 console.
try:
    sys.stdout.reconfigure(encoding="utf-8")
except (AttributeError, ValueError):
    pass

SERVER_URL = "https://<yourserver>"

# Shared secret for the teacher-only endpoints. Must match the server's
# TEACHER_API_KEY. Read from the environment so it isn't hard-coded in source.
API_KEY = os.environ.get("TEACHER_API_KEY", "")
AUTH_HEADERS = {"X-API-Key": API_KEY}


class TeacherClient:
    def __init__(self, root):
        self.root = root
        self.root.title("Teacher Client - Smart Attendance")

        # Teacher Name input
        tk.Label(root, text="Subject Name:").pack(pady=5)
        self.teacher_name_entry = tk.Entry(root)
        self.teacher_name_entry.pack(pady=5)

        # Start/Stop buttons
        self.start_btn = tk.Button(root, text="Start Attendance", command=self.start_attendance)
        self.start_btn.pack(pady=10)

        self.stop_btn = tk.Button(root, text="Stop Attendance", command=self.stop_attendance, state=tk.DISABLED)
        self.stop_btn.pack(pady=10)

        # QR Code display
        self.qr_label = tk.Label(root)
        self.qr_label.pack(pady=10)

        # Attendance List UI
        self.view_btn = tk.Button(root, text="View Attendance", command=self.view_attendance)
        self.view_btn.pack(pady=10)

        self.attendance_listbox = tk.Listbox(root, width=40, height=10)
        self.attendance_listbox.pack(pady=10)

        # State
        self.running = False
        self.qr_thread = None
        self.current_token = None

    def get_bssid(self):
        try:
            result = subprocess.check_output("netsh wlan show interfaces", shell=True).decode("utf-8", errors="ignore")
            for line in result.splitlines():
                if "BSSID" in line:
                    return line.split(":", 1)[1].strip()  #capture full BSSID
        except Exception:
            return "UNKNOWN"
        return "UNKNOWN"

    def generate_qr(self, token):
        """Generate QR image for the token."""
        qr = qrcode.make(token)
        return ImageTk.PhotoImage(qr)

    def start_attendance(self):
        """Start attendance session on server."""
        teacher_name = self.teacher_name_entry.get().strip()
        if not teacher_name:
            messagebox.showerror("Error", "Please enter teacher name")
            return

        bssid = self.get_bssid()
        print(bssid)
        try:
            resp = requests.post(
                f"{SERVER_URL}/start_attendance",
                json={"teacher": teacher_name, "bssid": bssid},
                headers=AUTH_HEADERS,
                timeout=5
            )
            data = resp.json()
            if data.get("status") == "success":
                token = data["token"]
                self.current_token = token
                self.show_qr(token)
                self.running = True
                self.start_btn.config(state=tk.DISABLED)
                self.stop_btn.config(state=tk.NORMAL)
                # start QR refresh thread
                self.qr_thread = threading.Thread(target=self.refresh_qr_loop, daemon=True)
                self.qr_thread.start()
            else:
                messagebox.showerror("Error", data.get("message", "Failed to start attendance."))
        except Exception as e:
            messagebox.showerror("Error", f"Failed to start: {e}")

    def refresh_qr_loop(self):
        """Keep refreshing QR token every 7 seconds."""
        while self.running:
            try:
                resp = requests.get(f"{SERVER_URL}/get_token", headers=AUTH_HEADERS, timeout=5)
                data = resp.json()
                if data.get("status") == "success":
                    token = data["token"]
                    self.current_token = token
                    self.root.after(0, lambda t=token: self.show_qr(t))  # safe UI update
            except:
                pass
            time.sleep(7)

    def show_qr(self, token):
        """Display QR code on GUI."""
        img = self.generate_qr(token)
        self.qr_label.config(image=img)
        self.qr_label.image = img

    def stop_attendance(self):
        """Stop attendance session on server."""
        final_roster = []
        try:
            resp = requests.post(f"{SERVER_URL}/stop_attendance", headers=AUTH_HEADERS, timeout=5)
            final_roster = resp.json().get("attendance", [])
        except:
            pass
        self.running = False
        self.qr_label.config(image="")
        self.start_btn.config(state=tk.NORMAL)
        self.stop_btn.config(state=tk.DISABLED)
        # Show the final roster the server returned, so the record isn't lost
        # the moment the session is cleared.
        self.attendance_listbox.delete(0, tk.END)
        for roll in final_roster:
            self.attendance_listbox.insert(tk.END, roll)

    def view_attendance(self):
        """Fetch and display attendance list."""
        try:
            resp = requests.get(f"{SERVER_URL}/attendance_list", headers=AUTH_HEADERS, timeout=5)
            data = resp.json()
            students = data.get("attendance", [])

            self.attendance_listbox.delete(0, tk.END)
            for roll in students:
                self.attendance_listbox.insert(tk.END, roll)

        except Exception as e:
            messagebox.showerror("Error", f"Failed to fetch attendance: {e}")


if __name__ == "__main__":
    root = tk.Tk()
    app = TeacherClient(root)
    root.mainloop()
