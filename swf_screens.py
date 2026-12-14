#!/usr/bin/env python3
"""
SWF-Screens digital signage controller
1. Query API for today → slideshow if slides exist (then stop)
2. Else query API for tomorrow → marquee if slides exist
3. Display CNBC YouTube (under marquee if present)
"""

import os
import time
import subprocess
import datetime
from datetime import date, timedelta
from pathlib import Path

import requests

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
YOUTUBE_URL = os.environ.get(
    "SWF_YOUTUBE_URL",
    "https://tv.youtube.com/watch/I-7YWn-wtFA?pli=1&noapp=1&vp=0gEEEgIwAQ%3D%3D",
)

API_BASE = os.environ.get("SWF_API_BASE", "https://swflaunch.com/api/v1")
API_KEY = os.environ.get("SWF_API_KEY", "")
API_SLIDESHOW_PATH = os.environ.get("SWF_API_SLIDESHOW_PATH", "/slideshow")

IMAGE_CACHE_DIR = Path("/tmp/swf-screens")
IMAGE_CACHE_DIR.mkdir(exist_ok=True)

# ---------------------------------------------------------------------------
# API
# ---------------------------------------------------------------------------
def fetch_slideshow(for_date: date) -> dict | None:
    if not API_KEY:
        print("No SWF_API_KEY set", flush=True)
        return None
    url = f"{API_BASE}{API_SLIDESHOW_PATH}?date={for_date.isoformat()}"
    headers = {"X-API-Key": API_KEY, "Accept": "application/json"}
    try:
        resp = requests.get(url, headers=headers, timeout=20)
        resp.raise_for_status()
        return resp.json()
    except Exception as e:
        print(f"API error for {for_date}: {e}", flush=True)
        return None

def get_slides(for_date: date) -> list:
    data = fetch_slideshow(for_date)
    if not data or not data.get("slideshow", {}).get("slides"):
        return []
    return sorted(
        data["slideshow"]["slides"],
        key=lambda s: s.get("displayOrder", 999)
    )

def download_graphic(url: str, dest: Path) -> bool:
    try:
        resp = requests.get(url, timeout=30)
        resp.raise_for_status()
        dest.write_bytes(resp.content)
        return True
    except Exception as e:
        print(f"Download failed {url}: {e}", flush=True)
        return False

# ---------------------------------------------------------------------------
# Display
# ---------------------------------------------------------------------------
def stop_display_processes():
    subprocess.run(["pkill", "-f", "feh"], stderr=subprocess.DEVNULL)
    subprocess.run(["pkill", "-f", "google-chrome"], stderr=subprocess.DEVNULL)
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
    subprocess.Popen(
        [
            "google-chrome",
            "--kiosk",
            "--disable-infobars",
            "--noerrdialogs",
            "--disable-session-crashed-bubble",
            "--start-fullscreen",
            "--autoplay-policy=no-user-gesture-required",
            "--disable-features=PreloadMediaEngagementData,MediaEngagementBypassAutoplayPolicies",
            "--no-first-run",
            "--disable-translate",
            "--disable-background-networking",
            "--disable-sync",
            url,
        ],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )

def show_marquee(text: str):
    marquee_script = f'''
import tkinter as tk
root = tk.Tk()
root.title("SWF Marquee")
root.overrideredirect(True)
root.attributes("-topmost", True)
root.configure(bg="black")
root.geometry("1920x60+0+0")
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

def run_slideshow(slides: list):
    print(f"Starting slideshow with {len(slides)} slide(s)", flush=True)
    while True:
        for slide in slides:
            graphic_url = slide.get("graphicUrl")
            duration = int(slide.get("durationSeconds") or 10)
            name = slide.get("displayName", "Unknown")
            if not graphic_url:
                continue
            local_path = IMAGE_CACHE_DIR / f"{slide.get('slideId', 'slide')}.png"
            if download_graphic(graphic_url, local_path):
                print(f"Showing {name} for {duration}s", flush=True)
                show_image(local_path)
                time.sleep(duration)
            else:
                time.sleep(2)

def build_marquee_text(slides: list) -> str:
    parts = []
    for s in slides:
        name = s.get("displayName", "Unknown")
        # Prefer the explicit label from the API
        label = s.get("visitTypeLabel")
        if not label:
            vtype = (s.get("visitType") or "").lower()
            if "launch" in vtype:
                label = "Launchpad"
            elif "show" in vtype:
                label = "The Show"
            else:
                label = vtype.title() or "Event"
        parts.append(f"{label} for {name}")
    if not parts:
        return ""
    return "Tomorrow: " + "; ".join(parts) + " — dress to impress!"

# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main():
    print(f"[{datetime.datetime.now()}] Starting SWF-Screens", flush=True)

    today = date.today()
    tomorrow = today + timedelta(days=1)

    # 1. Today
    today_slides = get_slides(today)
    if today_slides:
        print(f"Today has {len(today_slides)} slide(s) – running slideshow", flush=True)
        run_slideshow(today_slides)          # blocks forever
        return

    # 2. Tomorrow marquee (only if no today)
    tomorrow_slides = get_slides(tomorrow)
    marquee_text = ""
    if tomorrow_slides:
        marquee_text = build_marquee_text(tomorrow_slides)
        print(f"Tomorrow marquee: {marquee_text}", flush=True)

    # 3. YouTube (always when we reach here)
    stop_display_processes()
    show_youtube(YOUTUBE_URL)
    if marquee_text:
        time.sleep(3)                        # let browser start
        show_marquee(marquee_text)

    print("Display set. Sleeping.", flush=True)
    while True:
        time.sleep(3600)

if __name__ == "__main__":
    main()
