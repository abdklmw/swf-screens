# SWF-Screens

Digital signage for Linux Mint Xfce.

1. Queries a graphics API for today. If slides exist, displays a slideshow of the images and stops.
2. If nothing today, queries the API for tomorrow. If slides exist, shows a marquee with the names and visit types.
3. Displays the CNBC YouTube TV channel (under the marquee if one is present). YouTube is never shown when there is a today event.

## Setup on a fresh Mint Xfce install
```bash
sudo apt update
sudo apt install python3-pip python3-tk python3-venv feh google-chrome-stable
cd ~/Projects/swf-screens
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
deactivate
```

## Environment variables
Set these in the systemd service (or export them for a manual run):
```bash
export SWF_API_BASE="https://swflaunch.com/api/v1"
export SWF_API_KEY="your-api-key"
export SWF_API_SLIDESHOW_PATH="/slideshow"   # adjust if the real path differs
# Optional override
export SWF_YOUTUBE_URL="https://tv.youtube.com/watch/I-7YWn-wtFA?pli=1&noapp=1&vp=0gEEEgIwAQ%3D%3D"
```

The API key is sent as the `X-API-Key` header. Change the header name in the script if your API expects something else.

## Scheduling the 5 am run

**Recommended: systemd user timer**

Create `~/.config/systemd/user/swf-screens.service`:
```ini
[Unit]
Description=SWF Screens signage controller
After=graphical-session.target

[Service]
Type=simple
Environment=DISPLAY=:0
Environment=XAUTHORITY=%h/.Xauthority
Environment=SWF_API_BASE=https://swflaunch.com/api/v1
Environment=SWF_API_KEY=your-api-key
Environment=SWF_API_SLIDESHOW_PATH=/slideshow
ExecStart=%h/Projects/swf-screens/venv/bin/python %h/Projects/swf-screens/swf_screens.py
Restart=on-failure
RestartSec=30

[Install]
WantedBy=default.target
```

Create `~/.config/systemd/user/swf-screens.timer`:
```ini
[Unit]
Description=Run SWF Screens daily at 5am

[Timer]
OnCalendar=*-*-* 05:00:00
Persistent=true

[Install]
WantedBy=timers.target
```

Enable:
```bash
systemctl --user daemon-reload
systemctl --user enable --now swf-screens.timer
systemctl --user enable swf-screens.service
```

## Current YouTube channel
CNBC: `https://tv.youtube.com/watch/I-7YWn-wtFA?pli=1&noapp=1&vp=0gEEEgIwAQ%3D%3D`
