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
    ("idle", "Idle", "nothing to report"),
    ("running", "Running", "white arc turns continuously"),
    ("needs-input", "Needs input", "amber disc + rim"),
    ("failed", "Failed", "red cross + rim"),
    ("done", "Done", "mint check, rim stays lit until visited"),
    ("lost", "Connection lost", "dashed ring, no rim"),
    ("mixed", "Mixed", "three marks at most; running drops first"),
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
    if not os.path.exists(path):
        sys.exit("missing " + path + "; run tools/render_states.py first")
    b64 = base64.b64encode(open(path, "rb").read()).decode()
    rows.append('<div class="row"><div class="label"><b>%s</b><span>%s</span></div><img src="data:image/png;base64,%s"></div>' % (title, sub, b64))

html = '''<!doctype html><meta charset="utf-8"><style>
body{margin:0;background:#0b0b0f;font-family:-apple-system,"SF Pro Text",Helvetica,Arial,sans-serif;color:#f5f5f7;padding:28px 32px}
h1{font-size:22px;margin:0 0 4px;font-weight:700} p{margin:0 0 22px;color:#8e8e93;font-size:13px}
.row{display:flex;align-items:center;gap:18px;margin:0 0 10px}
.label{width:150px;flex:none} .label b{display:block;font-size:14px} .label span{font-size:11px;color:#8e8e93}
img{width:660px;height:120px;border-radius:10px;border:1px solid #1c1c22;display:block}
</style><h1>T3 Status — every state</h1><p>Rendered live from indicator.html in demo mode (docs/states/*.png).</p>''' + "".join(rows)

tmp = os.path.join(ROOT, "docs", ".states-sheet.html")
open(tmp, "w", encoding="utf-8").write(html)
try:
    subprocess.run([find_chrome(), "--headless", "--disable-gpu", "--hide-scrollbars", "--no-sandbox",
                    "--force-device-scale-factor=2", "--window-size=880,1060",
                    "--screenshot=" + OUT, "file://" + tmp], capture_output=True, timeout=60)
finally:
    os.remove(tmp)
print("wrote", OUT, os.path.getsize(OUT) if os.path.exists(OUT) else "FAILED")
