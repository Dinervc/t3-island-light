#!/usr/bin/env python3
"""Build ios-display.js from indicator.html.

The widget HTML is embedded in ios-display.js as a JSON string. Run this after
editing indicator.html:

    python3 tools/build_widget.py

It rewrites the `var T3_HTML = ...;` line in ios-display.js and leaves the rest
of the host script alone. `python3 tools/build_widget.py --check` exits non-zero
if the embedded copy is out of date.
"""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HTML = os.path.join(ROOT, "indicator.html")
HOST = os.path.join(ROOT, "ios-display.js")
BASES_ARRAY = re.compile(r"""^([ \t]*var\s+bases\s*=\s*)\[(?:\s|,|"[^"]*"|'[^']*')*\](?=\s*;)""", re.M)


def widget_html(bases="__BASES__"):
    with open(HTML, encoding="utf-8") as source:
        html = source.read()
    html, count = BASES_ARRAY.subn(lambda match: match[1] + bases, html)
    if count != 1:
        raise ValueError("indicator.html: expected one var bases address array")
    return html


def phone_renderer():
    """Bundle the web display for iPhone widgets predating the Waiting mark."""
    html = widget_html()
    icon = re.search(r"^      blocked: (.*?</svg>'),$", html, re.M | re.S)
    render = re.search(r"^    function render\(\) \{.*?^    \}$", html, re.M | re.S)
    if not icon or not render:
        raise ValueError("Missing Waiting mark or renderer in indicator.html")
    # Share the same renderer with the embedded version. The original widget
    # only checks four counts, so a Waiting-only transition also needs a redraw.
    return ("""(function () {
  if (!/iPhone/.test(navigator.userAgent) || !window.MARK || MARK.blocked ||
      !window.t3Layout || !window.t3Config ||
      !window.renderMarks || !window.publishTitle || !window.applyState ||
      !window.layout || !layout.screen || Math.min(layout.screen.w, layout.screen.h) > 700 ||
      !document.currentScript || !document.currentScript.request) return;
  MARK.blocked = """ + icon.group(1) + """;
  window.render = """ + render.group(0).strip() + """;
  var original = window.applyState;
  window.applyState = function (d) {
    var previous = state.blocked;
    original(d);
    if (previous !== d.blocked) render();
  };
  render();
})();
""").encode()


def main():
    check = "--check" in sys.argv
    host = open(HOST, encoding="utf-8").read()
    line = "var T3_HTML = " + json.dumps(widget_html(), ensure_ascii=False) + ";"
    new, n = re.subn(r"^var T3_HTML = .*;$", lambda m: line, host, count=1, flags=re.M)
    if n != 1:
        sys.exit("ios-display.js: no T3_HTML line found")
    if check:
        if new != host:
            sys.exit("ios-display.js is out of date; run python3 tools/build_widget.py")
        print("ios-display.js is in sync with indicator.html")
        return
    open(HOST, "w", encoding="utf-8").write(new)
    print("wrote ios-display.js")


if __name__ == "__main__":
    main()
