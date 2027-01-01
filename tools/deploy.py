#!/usr/bin/env python3
"""Deploy the checked-in display and server to an existing Mac/iPhone setup."""
import argparse
import json
import os
from pathlib import Path
import plistlib
import shutil
import subprocess
import tempfile
import time
from urllib.request import urlopen

if __package__:
    from . import build_widget
else:
    import build_widget

ROOT = Path(__file__).resolve().parent.parent
DATA = Path.home() / ".local/share/t3-island-light"
LABEL = "com.dinervc.t3status"
PLIST = Path.home() / "Library/LaunchAgents" / (LABEL + ".plist")
WIDGET = "Library/Application Support/sources/installed/com.dinervc.t3status.json"
FILES = ("indicator.html", "status_server.py", "tools/build_widget.py", "ios-display.js")


def run(*cmd, **kwargs):
    subprocess.run(cmd, cwd=ROOT, check=True, **kwargs)


def copy_widget(device, direction, path):
    src, dest = (WIDGET, path) if direction == "from" else (path, WIDGET)
    run("xcrun", "devicectl", "device", "copy", direction, "--device", device,
        "--domain-type", "appDataContainer", "--domain-identifier", "com.dinervc.jinsb",
        "--source", src, "--destination", dest, "--timeout", "15", stdout=subprocess.DEVNULL)


def install(device, path):
    copy_widget(device, "to", path)
    check = path.with_suffix(".readback")
    copy_widget(device, "from", check)
    if check.read_bytes() != path.read_bytes():
        raise RuntimeError("Phone readback differs from the installed file")


def launcher(old, release):
    cfg = plistlib.loads(old)
    args = cfg["ProgramArguments"]
    index = next(i for i, a in enumerate(args) if a.endswith("/status_server.py"))
    previous = Path(args[index])
    if cfg["Label"] != LABEL or not previous.is_file():
        raise ValueError("Expected an existing T3 Status launch agent")
    if "--project" not in args:
        args.extend(["--project", str(previous.resolve().parent.parent)])
    args[index] = str(release / "status_server.py")
    if "--update-phone-display" not in args:
        args.append("--update-phone-display")
    return plistlib.dumps(cfg)


def replace_plist(data):
    with tempfile.NamedTemporaryFile(dir=PLIST.parent, delete=False) as out:
        out.write(data)
    os.replace(out.name, PLIST)


def verify(port, version):
    base = "http://127.0.0.1:" + port
    for _ in range(40):
        try:
            with urlopen(base + "/status", timeout=1) as response:
                state = json.load(response)
            if "blocked" in state and abs(time.time() - state["updated"]) < 8:
                break
        except OSError:
            pass
        time.sleep(0.25)
    else:
        raise RuntimeError("No fresh server status")
    with urlopen(base + "/widget", timeout=2) as response:
        if ('var t3DisplayVersion = "' + version + '"').encode() not in response.read():
            raise RuntimeError("Unexpected display version")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--device", help="paired iPhone identifier (defaults to local iphone file)")
    parser.add_argument("--check", action="store_true", help="verify inputs without deploying")
    args = parser.parse_args()
    phone_file = DATA / "iphone"
    device = args.device or (phone_file.read_text().strip() if phone_file.is_file() else None)
    if not device:
        parser.error("Provide --device with the paired iPhone identifier")
    run("git", "diff", "--exit-code", "--quiet", "HEAD", "--", *FILES, "tools/deploy.py")
    run("python3", "tools/build_widget.py", "--check")
    run("node", "--check", "ios-display.js")
    version, renderer = build_widget.phone_display()
    run("node", "--check", input=renderer)
    sha = subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, text=True).strip()
    old = PLIST.read_bytes()
    config = plistlib.loads(old)["ProgramArguments"]
    if "--key" in config:
        parser.error("The phone overlay does not support keyed servers")
    port = config[config.index("--port") + 1] if "--port" in config else "8787"
    parent = DATA / "releases"
    parent.mkdir(parents=True, exist_ok=True)
    # Keep a separate rollback copy even when deploying the same commit twice.
    with tempfile.TemporaryDirectory(dir=parent) as tmp:
        stage = Path(tmp)
        before = stage / "before.json"
        copy_widget(device, "from", before)
        widget = json.loads(before.read_bytes())
        if widget.get("id") != "com.dinervc.t3status" or not isinstance(widget.get("script"), str):
            raise ValueError("Unexpected installed widget")
        widget["script"] = (ROOT / "ios-display.js").read_text(encoding="utf-8")
        (stage / "update.json").write_text(json.dumps(widget, ensure_ascii=False), encoding="utf-8")
        (stage / "launcher-before.plist").write_bytes(old)
        if args.check:
            launcher(old, stage)
            print(f"Ready to deploy {sha}, display {version}")
            return
        release = Path(tempfile.mkdtemp(prefix=sha + "-", dir=parent))
        for item in stage.iterdir():
            shutil.copy2(item, release)
    for item in FILES:
        (release / item).parent.mkdir(exist_ok=True)
        shutil.copy2(ROOT / item, release / item)
    new = launcher(old, release)
    domain = "gui/" + str(os.getuid())
    print("Release and backups:", release, flush=True)
    stopped = False
    try:
        install(device, release / "update.json")
        run("launchctl", "bootout", domain + "/" + LABEL)
        stopped = True
        replace_plist(new)
        run("launchctl", "bootstrap", domain, PLIST)
        verify(port, version)
    except BaseException:
        try:
            if stopped:
                subprocess.run(["launchctl", "bootout", domain + "/" + LABEL], check=False)
                replace_plist(old)
                run("launchctl", "bootstrap", domain, PLIST)
        finally:
            install(device, release / "before.json")
        raise
    print(f"Verified phone file and server. Checking for display {version}.", flush=True)
    for _ in range(12):
        try:
            with urlopen("http://127.0.0.1:" + port + "/status", timeout=2) as response:
                if response.headers.get("X-T3-iPhone-Display") == version:
                    print("An iPhone widget confirmed the current display version.")
                    return
        except OSError:
            pass
        time.sleep(1)
    print("Live version not yet confirmed. The phone file and server are installed.")


if __name__ == "__main__":
    main()
