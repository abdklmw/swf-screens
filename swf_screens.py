#!/usr/bin/env python3
"""
SWF-Screens digital signage controller
- Queries Lifecycle Events list once per day
- Displays employee image if today has an event
- Otherwise plays YouTube channel; adds marquee if tomorrow has an event
"""

import os
import sys
import json
import time
import subprocess
import datetime
from datetime import date, timedelta
from pathlib import Path

import requests
from msal import ConfidentialClientApplication

# ---------------------------------------------------------------------------
# Configuration (set via environment variables or edit here)
# ---------------------------------------------------------------------------
TENANT_ID = os.environ.get("SWF_TENANT_ID", "")
CLIENT_ID = os.environ.get("SWF_CLIENT_ID", "")
CLIENT_SECRET = os.environ.get("SWF_CLIENT_SECRET", "")

SITE_HOST = "southwestfundinglp.sharepoint.com"
SITE_PATH = "/sites/EmployeeLifecycleHub"

LIFECYCLE_LIST_ID = "11BA186C-402C-42D4-8588-381EBF5D73BE"
EMPLOYEES_LIST_ID = "C5CAF3AD-DEB3-4C6A-9400-685EAE0FE39A"

# CNBC on YouTube TV
YOUTUBE_URL = os.environ.get(
    "SWF_YOUTUBE_URL",
    "https://tv.youtube.com/watch/I-7YWn-wtFA?pli=1&noapp=1&vp=0gEEEgIwAQ%3D%3D",
)
IMAGE_CACHE_DIR = Path("/tmp/swf-screens")
IMAGE_CACHE_DIR.mkdir(exist_ok=True)

# ---------------------------------------------------------------------------
# Microsoft Graph helpers
# ---------------------------------------------------------------------------
def get_access_token() -> str:
    app = ConfidentialClientApplication(
        CLIENT_ID,
        authority=f"https://login.microsoftonline.com/{TENANT_ID}",
        client_credential=CLIENT_SECRET,
    )
    result = app.acquire_token_for_client(scopes=["https://graph.microsoft.com/.default"])
    if "access_token" not in result:
        raise RuntimeError(f"Auth failed: {result.get('error_description')}")
    return result["access_token"]


def graph_get(token: str, url: str) -> dict:
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/json"}
    resp = requests.get(url, headers=headers, timeout=30)
    resp.raise_for_status()
    return resp.json()


def get_site_id(token: str) -> str:
    url = f"https://graph.microsoft.com/v1.0/sites/{SITE_HOST}:{SITE_PATH}"
    data = graph_get(token, url)
    return data["id"]


def get_employee_fullname(token: str, site_id: str, employee_lookup_id: str) -> str:
    if not employee_lookup_id:
        return "Unknown"
    url = (
        f"https://graph.microsoft.com/v1.0/sites/{site_id}/lists/{EMPLOYEES_LIST_ID}"
        f"/items/{employee_lookup_id}?$expand=fields($select=FullName)"
    )
    try:
        data = graph_get(token, url)
        return data.get("fields", {}).get("FullName", "Unknown")
    except Exception:
        return "Unknown"


def fetch_lifecycle_events(token: str, site_id: str) -> list:
    # Fetch recent items and filter client-side (safer than date filters on non-indexed columns)
    url = (
        f"https://graph.microsoft.com/v1.0/sites/{site_id}/lists/{LIFECYCLE_LIST_ID}/items"
        f"?$expand=fields($select=LaunchPadDate,ShowDate,EmployeeLookupId)&$top=200"
    )
    data = graph_get(token, url)
    return data.get("value", [])


# ---------------------------------------------------------------------------
# Display helpers
# ---------------------------------------------------------------------------
def stop_display_processes():
    subprocess.run(["pkill", "-f", "feh"], stderr=subprocess.DEVNULL)
    subprocess.run(["pkill", "-f", "chromium"], stderr=subprocess.DEVNULL)
    subprocess.run(["pkill", "-f", "swf_marquee"], stderr=subprocess.DEVNULL)


def show_image(image_path: Path):
    stop_display_processes()
    subprocess.Popen(
        ["feh", "--fullscreen", "--auto-zoom", "--hide-pointer", str(image_path)],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )


def show_youtube(url: str):
    stop_display_processes()
    # Chromium kiosk mode
    subprocess.Popen(
        [
            "chromium-browser",
            "--kiosk",
            "--disable-infobars",
            "--noerrdialogs",
            "--disable-session-crashed-bubble",
            "--start-fullscreen",
            url,
        ],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )


def show_marquee(text: str):
    """Simple always-on-top marquee using a tiny Tkinter window."""
    marquee_script = f'''
import tkinter as tk
root = tk.Tk()
root.title("SWF Marquee")
root.overrideredirect(True)
root.attributes("-topmost", True)
root.configure(bg="black")
root.geometry("1920x60+0+0")  # adjust width to your screen
label = tk.Label(root, text="{text}", fg="white", bg="black", font=("Sans", 24, "bold"))
label.pack(fill="both", expand=True)
def scroll():
    x = label.winfo_x()
    if x < -label.winfo_width():
        x = root.winfo_width()
    label.place(x=x-2, y=10)
    root.after(20, scroll)
scroll()
root.mainloop()
'''
    script_path = IMAGE_CACHE_DIR / "swf_marquee.py"
    script_path.write_text(marquee_script)
    subprocess.Popen(["python3", str(script_path)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def download_image_placeholder(token: str, site_id: str, employee_id: str) -> Path | None:
    """Placeholder – replace with real logic once the image field is known.

    Recommended SharePoint field type on Employees list:
    - Single line of text (internal name e.g. ProfilePhotoFileName)
    - Store just the filename (e.g. "jane-doe.jpg") that exists in
      Shared Documents/Profile-Photos
    - Then download via Graph drive item by path.
    """
    # TODO: query employee record for ProfilePhotoFileName and download
    print(f"[INFO] Image selection for employee {employee_id} not yet implemented")
    return None


# ---------------------------------------------------------------------------
# Main logic
# ---------------------------------------------------------------------------
def main():
    if not all([TENANT_ID, CLIENT_ID, CLIENT_SECRET]):
        print("Missing SWF_TENANT_ID / SWF_CLIENT_ID / SWF_CLIENT_SECRET environment variables", file=sys.stderr)
        sys.exit(1)

    print(f"[{datetime.datetime.now()}] Starting SWF-Screens check")
    token = get_access_token()
    site_id = get_site_id(token)

    items = fetch_lifecycle_events(token, site_id)
    today = date.today()
    tomorrow = today + timedelta(days=1)

    today_events = []
    tomorrow_events = []

    for item in items:
        fields = item.get("fields", {})
        emp_lookup = fields.get("EmployeeLookupId")
        fullname = get_employee_fullname(token, site_id, emp_lookup) if emp_lookup else "Unknown"

        for field_name, event_type in (("LaunchPadDate", "Launch Pad"), ("ShowDate", "Show")):
            raw = fields.get(field_name)
            if not raw:
                continue
            try:
                event_date = datetime.datetime.fromisoformat(raw.replace("Z", "+00:00")).date()
            except Exception:
                continue
            if event_date == today:
                today_events.append({"type": event_type, "name": fullname, "employee_id": emp_lookup})
            elif event_date == tomorrow:
                tomorrow_events.append({"type": event_type, "name": fullname, "employee_id": emp_lookup})

    stop_display_processes()

    if today_events:
        event = today_events[0]
        print(f"Today: {event['type']} for {event['name']}")
        image_path = download_image_placeholder(token, site_id, event["employee_id"])
        if image_path and image_path.exists():
            show_image(image_path)
        else:
            # Fallback until image logic is finished
            show_youtube(YOUTUBE_URL)
    else:
        show_youtube(YOUTUBE_URL)
        if tomorrow_events:
            event = tomorrow_events[0]
            marquee = f"Tomorrow: {event['type']} for {event['name']}; dress to impress!"
            print(marquee)
            time.sleep(3)  # give browser a moment to start
            show_marquee(marquee)

    print(f"[{datetime.datetime.now()}] Display mode set. Sleeping until next run.")
    # Keep the process alive so the display stays up (cron/systemd will restart daily)
    while True:
        time.sleep(3600)


if __name__ == "__main__":
    main()
