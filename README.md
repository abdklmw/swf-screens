# SWF-Screens

Digital signage for Linux Mint Xfce that checks a SharePoint Lifecycle Events list once per day and displays either an employee image or a YouTube channel (with optional marquee).

## Setup on a fresh Mint Xfce install
```bash
sudo apt update
sudo apt install python3-pip python3-tk feh chromium-browser
pip3 install --user -r requirements.txt
```

## Environment variables
Set these before running (or put them in a systemd unit / cron wrapper):
```bash
export SWF_TENANT_ID="your-tenant-id"
export SWF_CLIENT_ID="your-client-id"
export SWF_CLIENT_SECRET="your-client-secret"
# Optional override (default is CNBC on YouTube TV)
export SWF_YOUTUBE_URL="https://tv.youtube.com/watch/I-7YWn-wtFA?pli=1&noapp=1&vp=0gEEEgIwAQ%3D%3D"
```

## Scheduling the 5 am run

**Recommended: systemd user timer** (best for a dedicated signage machine)

Advantages over cron:
- Better logging (`journalctl --user`)
- Restarts cleanly if the machine reboots after 5 am
- Easy to disable/enable
- Works well with auto-login sessions

Create `~/.config/systemd/user/swf-screens.service`:
```ini
[Unit]
Description=SWF Screens signage controller
After=graphical-session.target

[Service]
Type=simple
Environment=SWF_TENANT_ID=...
Environment=SWF_CLIENT_ID=...
Environment=SWF_CLIENT_SECRET=...
ExecStart=/usr/bin/python3 %h/swf-screens/swf_screens.py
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
```

**Alternative (simpler but less robust):** cron
```
0 5 * * * /usr/bin/python3 /home/you/swf-screens/swf_screens.py
```

## Image field recommendation (Employees list)

**Best field type:** Single line of text

- Internal name suggestion: `ProfilePhotoFileName`
- Store only the filename (e.g. `jane-doe.jpg`)
- The actual file lives in `Shared Documents/Profile-Photos`
- Why this is better than Hyperlink, Lookup, or Image column:
  - Simple to query via Graph
  - Easy to download by path: `/sites/.../Shared Documents/Profile-Photos/jane-doe.jpg`
  - No extra permissions or complex expansions needed
  - Works even if the file is renamed later (just update the text field)

Once the field exists, the `download_image_placeholder` function in `swf_screens.py` can be finished to:
1. Read the filename from the employee item
2. Download the file via Graph (`/sites/{id}/drive/root:/Profile-Photos/{filename}:/content`)
3. Save it to `/tmp` and pass it to `feh`

## Current YouTube channel
CNBC: `https://tv.youtube.com/watch/I-7YWn-wtFA?pli=1&noapp=1&vp=0gEEEgIwAQ%3D%3D`
