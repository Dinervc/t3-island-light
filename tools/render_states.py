#!/usr/bin/env python3
"""Render indicator.html in every state with its built-in demo mode.

Usage: python3 tools/render_states.py

Writes docs/states/<state>.png (1320x240, 3x of the 440x80 widget).
Needs a headless Chromium/Chrome. Set CHROME to its path, or it looks in the
usual Playwright cache and /Applications.
"""
import http.server
import os
import subprocess
import sys
import threading
import urllib.parse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "docs", "states")

STATES = {
    "idle": "none",
    "running": "running:1",
    "waiting": "blocked:1",
    "needs-input": "waiting:1",
    "failed": "failed:1",
    "done": "done:1",
    "lost": "lost:1&lost=1",
    "mixed": "waiting:1,failed:1,done:1,running:2",
}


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


indicator = open(os.path.join(ROOT, "indicator.html"), encoding="utf-8").read()


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        parts = urllib.parse.urlparse(self.path).path.strip("/").split("/")
        if len(parts) == 3 and parts[0] == "render" and parts[1] in STATES:
            state, name = parts[1], parts[2]
            if name == "indicator.html":
                body, ctype = indicator.encode(), "text/html; charset=utf-8"
            elif name == "page.html":
                demo = STATES[state]
                src = "indicator.html?demo=" + demo if demo else "indicator.html?demo="
                body = ('<!doctype html><meta charset="utf-8"><style>html,body{margin:0;background:#000;overflow:hidden}'
                        'iframe{display:block;width:440px;height:80px;border:0;background:transparent}</style>'
                        '<iframe src="' + src + '"></iframe>').encode()
                ctype = "text/html; charset=utf-8"
            else:
                self.send_response(404); self.end_headers(); return
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_response(404); self.end_headers()


def main():
    os.makedirs(OUT, exist_ok=True)
    chrome = find_chrome()
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    for state in STATES:
        out = os.path.join(OUT, state + ".png")
        url = "http://127.0.0.1:%d/render/%s/page.html" % (port, state)
        subprocess.run([chrome, "--headless", "--disable-gpu", "--hide-scrollbars", "--no-sandbox",
                        "--force-device-scale-factor=3", "--window-size=440,80",
                        "--virtual-time-budget=2500", "--screenshot=" + out, url],
                       capture_output=True, timeout=60)
        print(state, "->", out, os.path.getsize(out) if os.path.exists(out) else "FAILED")
    srv.shutdown()


if __name__ == "__main__":
    main()
