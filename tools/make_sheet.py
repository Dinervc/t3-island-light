#!/usr/bin/env python3
"""Build docs/states.png (the state overview) from docs/states/*.png.

Usage: python3 tools/make_sheet.py

Needs a headless Chromium/Chrome (same lookup as tools/render_states.py).
"""
import base64
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "docs", "states.png")
STATES = [
    ("idle", "Idle", "Nothing to report. The island stays dark."),
    ("running", "Running", "A static blue dashed circle marks a live run."),
    ("waiting", "Waiting", "A gray dashed circle with a dot means a chat is waiting on other work."),
    ("needs-input", "Needs input", "The indigo rim pulses when a chat needs you."),
    ("failed", "Failed", "A red cross appears; the rim can flash once, then goes dark after about a minute."),
    ("done", "Done", "The green rim stays lit until you visit or settle the chat, or a newer run replaces it."),
    ("lost", "Connection lost", "A dashed ring replaces the chat marks."),
    ("mixed", "Mixed", "Up to three marks appear in priority order."),
]


def find_chrome():
    env = os.environ.get("CHROME")
    if env and os.path.exists(env):
        return env
    cache = os.path.expanduser("~/Library/Caches/ms-playwright")
    if os.path.isdir(cache):
        for name in sorted(os.listdir(cache), reverse=True):
            if name.startswith("chromium_headless_shell-"):
                p = os.path.join(cache, name, "chrome-headless-shell-mac-arm64", "chrome-headless-shell")
                if os.path.exists(p):
                    return p
            if name.startswith("chromium-"):
                p = os.path.join(cache, name, "chrome-mac-arm64", "Google Chrome for Testing.app", "Contents", "MacOS", "Google Chrome for Testing")
                if os.path.exists(p):
                    return p
    for p in ("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
              "/Applications/Chromium.app/Contents/MacOS/Chromium"):
        if os.path.exists(p):
            return p
    sys.exit("no headless Chrome found; set CHROME=/path/to/chrome")


rows = []
for key, title, sub in STATES:
    path = os.path.join(ROOT, "docs", "states", key + ".png")
    mime = "image/png"
    if key == "waiting" and not os.path.exists(path):
        path = os.path.join(ROOT, "docs", "states", "waiting.svg")
        mime = "image/svg+xml"
    if not os.path.exists(path):
        sys.exit("missing " + path + "; run tools/render_states.py first")
    b64 = base64.b64encode(open(path, "rb").read()).decode()
    rows.append('<div class="row"><div class="label"><b>%s</b><span>%s</span></div><img src="data:%s;base64,%s"></div>' % (title, sub, mime, b64))

html = '''<!doctype html><meta charset="utf-8"><style>
body {
  margin: 0; min-height: 100vh; padding: 0 44px; color: #fafaff;
  background: radial-gradient(ellipse at 70% 0%, #1a2035, #0b0d15 52%, #07080d);
  font-family: -apple-system, "Segoe UI", "Helvetica Neue", Arial, sans-serif;
}
header, .row { display: flex; align-items: center; }
header { height: 111px; justify-content: space-between; }
h1 { font-size: 38px; font-weight: 600; letter-spacing: -.045em; }
header span { font-size: 22px; letter-spacing: -.02em; color: #b5bed7; }
.row { height: 128px; border-top: 1px solid #ffffff19; gap: 36px; }
.label b { display: block; font-size: 23px; font-weight: 600; letter-spacing: -.02em; margin-bottom: 6px; }
.label span { font-size: 17px; color: #bfc6d8; }
img { order: -1; width: 300px; height: 98px; object-fit: cover; border-radius: 16px; }
</style><header><h1>T3 Island Light</h1><span>State guide</span></header>''' + "".join(rows)

tmp = os.path.join(ROOT, "docs", ".states-sheet.html")
open(tmp, "w", encoding="utf-8").write(html)
try:
    subprocess.run([find_chrome(), "--headless", "--disable-gpu", "--hide-scrollbars", "--no-sandbox",
                    "--force-device-scale-factor=2", "--window-size=880,1189",
                    "--screenshot=" + OUT, "file://" + tmp], capture_output=True, timeout=60)
finally:
    os.remove(tmp)
print("wrote", OUT, os.path.getsize(OUT) if os.path.exists(OUT) else "FAILED")
