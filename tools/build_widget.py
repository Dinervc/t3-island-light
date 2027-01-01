#!/usr/bin/env python3
"""Build ios-display.js from indicator.html.

The widget HTML is embedded in ios-display.js as a JSON string. Run this after
editing indicator.html:

    python3 tools/build_widget.py

It rewrites the `var T3_HTML = ...;` line in ios-display.js and leaves the rest
of the host script alone. `python3 tools/build_widget.py --check` exits non-zero
if the embedded copy is out of date.
"""
import hashlib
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
    version, _, _ = display_parts(html)
    return html.replace('var t3DisplayVersion = "embedded";',
                        'var t3DisplayVersion = "' + version + '";')


def display_parts(html):
    """Only publish the widget's CSS, marks, rim and render functions."""
    style = re.search(r"<style>(.*?)</style>", html, re.S)
    sections = re.findall(r"^    // display:start\n(.*?)^    // display:end$", html, re.M | re.S)
    if not style or len(sections) != 3:
        raise ValueError("indicator.html: expected one stylesheet and three display sections")
    css, js = style.group(1), "\n".join(sections)
    version = hashlib.sha256((css + "\0" + js).encode()).hexdigest()[:16]
    return version, css, js


def phone_display():
    """Build first-party display assets without the host, addresses or transport."""
    version, css, js = display_parts(widget_html())
    bundle = """(function (w, version, css) {
  var request = document.currentScript && document.currentScript.request;
  if (!request || request.round !== w.round || !/iPhone/.test(navigator.userAgent) ||
      !w.t3Layout || !w.t3Config || !w.MARK || !w.renderMarks || !w.publishTitle ||
      !w.applyState || !w.layout || !layout.screen || Math.min(layout.screen.w, layout.screen.h) > 700 ||
      w.t3DisplayVersion === version) return;
  var style = document.querySelector("style");
  if (!style) return;
""" + js + """
  // The original four-state viewer needs one extra change check. A viewer
  // with Waiting support already has it, including the first live update.
  if (!w.MARK.blocked && !w.t3DisplayVersion) {
    var original = w.applyState;
    w.applyState = function (d) {
      var previous = state.blocked;
      original(d);
      if (previous !== d.blocked) w.render();
    };
  }
  if (style.textContent !== css) style.textContent = css;
  Object.assign(w, {MARK, COLOR, setRim, sweepOnce, renderMarks, render});
  rimMode = null;
  render();
  sizePlate();
  w.t3DisplayVersion = version;
  // Confirm once per release, including on viewers predating versioned polls.
  if (w.fetch && document.currentScript.src) {
    var url = new URL("/status", document.currentScript.src);
    url.searchParams.set("display", version);
    w.fetch(url, {credentials: "omit", cache: "no-store"}).catch(function () {});
  }
})(window, """ + json.dumps(version) + ", " + json.dumps(css) + ");\n"
    return version, bundle.encode()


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
