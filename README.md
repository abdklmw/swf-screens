# SWF-Screens

Digital signage for Linux Mint Xfce that checks a SharePoint Lifecycle Events list once per day and displays either an employee image or a YouTube channel (with optional marquee).

## Setup on a fresh Mint Xfce install
```bash
sudo apt update
sudo apt install python3-pip python3-tk feh chromium-browser
pip3 install --user -r requirements.txt