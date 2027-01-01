#!/usr/bin/env python3
"""Read-only T3 Code status server for the phone status widget."""
import argparse
import hashlib
import json
import logging
import os
import signal
import sqlite3
import subprocess
import threading
import tempfile
import time
from contextlib import closing
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

HOME = Path.home() / ".t3"
T3 = HOME / "bin/t3"
INDEX = HOME / "userdata/statev2.sqlite"
PROJECT = Path(__file__).resolve().parent.parent
ALL_PROJECTS = False
POLL_SECONDS = 0.5
CLI_BUDGET_SECONDS = 2.0
RECHECK_SECONDS = 3.0
STALE_SECONDS = 5.0
DONE_PULSE_SECONDS = 15.0
DONE_WINDOW_SECONDS = 86400.0
DONE_STATE = HOME / "t3status-done.json"
DISCOVERY_SECONDS = 900.0
FAILED_SECONDS = 900.0
HOLD_SECONDS = 45.0
KEY = ""

# Same visible chats as "thread list" in this scratch project. A completed
# run can still have background tasks, and a queued turn can follow a live one.
QUERY = """
SELECT t.thread_id, r.run_id, r.status, r.completed_at,
       EXISTS (SELECT 1 FROM orchestration_v2_projection_runtime_requests q
               WHERE q.thread_id=t.thread_id AND q.status='pending') AS pending,
       CASE WHEN r.status='running' THEN EXISTS (
           SELECT 1 FROM orchestration_v2_projection_turn_items i
           WHERE i.thread_id=t.thread_id AND i.run_id=r.run_id
             AND i.status IN ('pending','running','waiting')
             AND i.type='dynamic_tool'
             AND json_extract(i.payload_json,'$.toolName') IN
                 ('t3_thread_wait','mcp__t3_code__t3_thread_wait')
       ) END AS blocked,
       t.updated_at,
       json_extract(t.payload_json,'$.lastVisitedAt') AS visited,
       json_extract(t.payload_json,'$.settledAt') AS settled
FROM orchestration_v2_projection_threads t
JOIN projection_projects p ON p.project_id=t.project_id
LEFT JOIN orchestration_v2_projection_runs r ON r.run_id=(
    SELECT run_id FROM orchestration_v2_projection_runs
    WHERE thread_id=t.thread_id AND status NOT IN ('queued','rolled_back')
    ORDER BY (completed_at IS NULL) DESC, ordinal DESC LIMIT 1
)
WHERE p.workspace_root=? AND p.deleted_at IS NULL AND p.archived_at IS NULL
  AND t.deleted_at IS NULL AND t.archived_at IS NULL
  AND json_extract(t.payload_json,'$.lineage.relationshipToParent') IS NOT 'subagent'
  AND json_extract(t.payload_json,'$.lineage.sideChat') IS NOT 1
  AND json_extract(t.payload_json,'$.lineage.workflowStep') IS NOT 1
  AND json_extract(t.payload_json,'$.handoff.state') IS NOT 'departed'
ORDER BY t.updated_at DESC, t.thread_id DESC
"""
QUERY_ALL = QUERY.replace("WHERE p.workspace_root=? AND ", "WHERE ")

_db = None
_db_version = None
_last_rows = None


def read_index():
    # Keep one read-only connection so PRAGMA data_version can tell whether
    # anything was written since the last query.
    global _db, _db_version, _last_rows
    try:
        if _db is None:
            _db = sqlite3.connect(INDEX.as_uri() + "?mode=ro", uri=True, timeout=0.25)
        version = _db.execute("PRAGMA data_version").fetchone()[0]
        if version == _db_version and _last_rows is not None:
            return _last_rows
        if ALL_PROJECTS:
            rows = _db.execute(QUERY_ALL).fetchall()
        else:
            rows = _db.execute(QUERY, (str(PROJECT),)).fetchall()
        _db_version = version
        _last_rows = rows
        return rows
    except sqlite3.Error:
        _db = None
        _db_version = None
        _last_rows = None
        raise


def _thread_command(args, timeout):
    # Only one refresh worker. Never wait for pipe EOF after a timeout.
    proc = subprocess.Popen(
        [T3, "thread", *args, "--json"],
        cwd=PROJECT, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL, start_new_session=True,
    )
    try:
        out, _ = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        proc.wait(timeout=0.5)
        raise
    finally:
        proc.stdout.close()
    if proc.returncode:
        raise RuntimeError("T3 thread command failed")
    return json.loads(out)


def show_thread(tid, timeout):
    return _thread_command(["show", tid, "--messages", "0"], timeout)["thread"]


def encode(running=0, waiting=0, failed=0, done=0, total=0, updated=0, rev=0,
           oldest_waiting=0, thread="", environment="", blocked=0):
    # The original wire field 'waiting' means Needs input. 'blocked' is T3's Waiting.
    return json.dumps(dict(running=running, waiting=waiting, blocked=blocked, failed=failed,
                           done=done, total=total, updated=updated,
                           rev=rev, oldestWaiting=oldest_waiting,
                           thread=thread, environment=environment),
                      separators=(",", ":")).encode()


def environment_id():
    try:
        return (HOME / "userdata" / "environment-id").read_text().strip()
    except OSError:
        return ""


# Allow the first refresh the same grace period as subsequent ones.
_cache = (time.monotonic() + STALE_SECONDS, encode())
_checks = {}
_wait_checks = {}
_done_until = {}
_done_pending = set()
_live_completed = set()
_done_loaded = None
_save_retry_at = None
_rev = 0
_signature = None
_cond = threading.Condition()


def _project_state():
    project = hashlib.sha256(b"all-projects" if ALL_PROJECTS else os.fsencode(PROJECT)).hexdigest()
    return DONE_STATE.with_name(f"{DONE_STATE.stem}-{project}{DONE_STATE.suffix}")


def _load_done_pending(current):
    global _done_loaded, _save_retry_at
    path = _project_state()
    if _done_loaded == path:
        return False
    _done_loaded = path
    _save_retry_at = None
    _done_pending.clear()
    _live_completed.clear()
    _checks.clear()
    _wait_checks.clear()
    try:
        try:
            data = json.loads(path.read_text())
        except FileNotFoundError:
            # Import only this project's visible runs from the old shared file.
            data = json.loads(DONE_STATE.read_text())
            if isinstance(data, list):
                _done_pending.update(_run_keys(data) & current)
                return True
        if isinstance(data, dict):
            _done_pending.update(_run_keys(data.get("done")))
            _live_completed.update(_run_keys(data.get("live")))
    except (OSError, ValueError, TypeError):
        pass
    return False


def _run_keys(items):
    if not isinstance(items, list):
        return set()
    return {(str(item[0]), str(item[1])) for item in items
            if isinstance(item, list) and len(item) == 2}


def _save_done_pending():
    global _save_retry_at
    path = _project_state()
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                         prefix=path.name + ".", delete=False) as output:
            temporary = Path(output.name)
            json.dump({"done": sorted(_done_pending), "live": sorted(_live_completed)}, output)
            output.flush()
            os.fsync(output.fileno())
        os.replace(temporary, path)
        temporary = None
        _save_retry_at = None
    except OSError as exc:
        if _save_retry_at is None:
            logging.warning("Cannot save completion state (%s), will retry", type(exc).__name__)
        _save_retry_at = time.monotonic() + 5.0
    finally:
        if temporary is not None:
            try:
                temporary.unlink()
            except OSError:
                pass


def _thread_status(thread, tid, rid):
    # The run may have changed between the SQLite read and the CLI response.
    if not isinstance(thread, dict) or thread.get("threadId") != tid or thread.get("latestRunId", rid) != rid:
        return "unknown"
    tasks = [task for task in thread.get("pendingBackgroundTasks") or [] if isinstance(task, dict)]
    if (thread.get("pendingRequestCount") or thread.get("waitingForInput")
            or any(task.get("needsUserAction") for task in tasks)):
        return "waiting"
    status = thread.get("status")
    if status == "running" and thread.get("activeRunId", thread.get("latestRunId")) != rid:
        return "unknown"
    # T3 also shows Waiting for awaited work while a run is still active.
    # Detached commands and monitors alone do not hold up completion.
    if status == "failed":
        return "unknown"
    if thread.get("blockedOnThreadWait") or status == "waiting":
        return "blocked"
    if any(task.get("awaited") or task.get("kind") in ("subagent", "background_task")
           for task in tasks):
        return "blocked"
    if status == "running":
        return "running"
    return None if status == "completed" else "unknown"


def live_status(tid, rid, timeout):
    return _thread_status(show_thread(tid, timeout), tid, rid)


def check_runs(active, completed, start):
    # Keep separate caches so a newly completed run is checked immediately.
    keys = active + completed
    unchecked = (float("-inf"), "unknown")
    cached = {key: _checks.get(key, unchecked) for key in active}
    cached.update({key: _wait_checks.get(key, unchecked) for key in completed})
    remaining = start + CLI_BUDGET_SECONDS - time.monotonic()
    if remaining >= 0.2 and any(start - checked >= RECHECK_SECONDS for checked, _ in cached.values()):
        try:
            if len(keys) == 1:
                timeout = min(1.5 if active else 1.0, remaining)
                states = {keys[0]: live_status(*keys[0], timeout=timeout)}
            elif ALL_PROJECTS:
                # `thread list` only covers one project; check each candidate
                # directly so chats in other projects are counted too.
                states = {}
                for key in keys:
                    remaining = start + CLI_BUDGET_SECONDS - time.monotonic()
                    if remaining < 0.2:
                        states[key] = "unknown"
                        continue
                    try:
                        states[key] = live_status(*key, timeout=min(1.5 if key in active else 1.0, remaining))
                    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError, RuntimeError):
                        states[key] = "unknown"
            else:
                # One snapshot covers every candidate within the same budget.
                threads = _thread_command(["list"], remaining)
                by_run = {(t.get("threadId"), t.get("latestRunId")): t
                          for t in threads if isinstance(t, dict)}
                states = {key: _thread_status(by_run.get(key, {}), *key) for key in keys}
        except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError, RuntimeError) as exc:
            logging.warning("T3 run check failed (%s)", type(exc).__name__)
            states = dict.fromkeys(keys, "unknown")
        now = time.monotonic()
        cached = {key: (now, state) for key, state in states.items()}
    return ({key: cached[key] for key in active}, {key: cached[key] for key in completed})


def _age(updated_at, wall):
    if not isinstance(updated_at, str) or not updated_at:
        return None
    try:
        return max(0.0, wall - datetime.fromisoformat(updated_at.replace("Z", "+00:00")).timestamp())
    except (ValueError, OverflowError, OSError):
        return None


def _acknowledged(row, age, wall):
    return age is not None and any(
        seen is not None and seen <= age
        for seen in (_age(stamp, wall) for stamp in row[7:9])
    )


def refresh_summary():
    global _cache, _checks, _wait_checks, _done_until, _rev, _signature
    start = time.monotonic()
    rows = read_index()
    current = {(row[0], row[1]) for row in rows if row[2] == "completed" and row[1]}
    migrated = _load_done_pending(current)
    previous_done = _done_pending.copy()
    previous_live = _live_completed.copy()
    _done_pending.intersection_update(current)
    _live_completed.intersection_update(current)
    wall = time.time()
    candidates = []
    completed_checks = []
    for row in rows:
        tid, rid, status, completed, pending, blocked = row[:6]
        if pending or blocked or not rid:
            continue
        key = (tid, rid)
        if status == "running" and completed is None:
            candidates.append(key)
        elif status == "completed":
            # A completed run can still be waiting on a background task.
            age = _age(completed, wall)
            unseen = (age is not None and age <= DONE_WINDOW_SECONDS
                      and key not in _done_pending and not _acknowledged(row, age, wall))
            if key in _live_completed or unseen or (age is not None and age <= DISCOVERY_SECONDS):
                completed_checks.append(key)

    _checks, _wait_checks = check_runs(candidates, completed_checks, start)
    for key, (_, state) in _wait_checks.items():
        if state in ("running", "waiting", "blocked"):
            _live_completed.add(key)
        elif state is None:
            # Only a successful check can clear known background work.
            _live_completed.discard(key)
    now = time.monotonic()
    running = blocked_count = oldest = 0
    done = {}
    waiting_ids = []
    failed_ids = []
    done_ids = []
    for row in rows:
        tid, rid, status, completed, pending, blocked = row[:6]
        updated_at = row[6] if len(row) > 6 else None
        key = (tid, rid)
        checks = _wait_checks if status == "completed" else _checks
        checked, state = checks.get(key, (0, "unknown"))
        if now - checked >= STALE_SECONDS:
            state = "unknown"
        if pending or state == "waiting":
            waiting_ids.append(tid)
            oldest = max(oldest, _age(updated_at, wall) or 0)
        elif blocked or status == "waiting" or state == "blocked":
            blocked_count += 1
        elif state == "running":
            running += 1
        elif key in _live_completed:
            # A stale or failed check is not evidence of completion.
            continue
        elif status == "completed" and rid:
            # Done stays until the chat is visited or settled after it finished.
            comp_ts = _age(completed, wall)
            if _acknowledged(row, comp_ts, wall):
                _done_pending.discard(key)
            else:
                if state is None and (key in previous_live or
                                      (comp_ts is not None and comp_ts <= DONE_WINDOW_SECONDS)):
                    _done_pending.add(key)
                if key in _done_pending:
                    done[key] = True
                    done_ids.append(tid)
        elif status == "failed":
            age = _age(completed, wall)
            if age is not None and age <= FAILED_SECONDS:
                failed_ids.append(tid)

    dirty = migrated or previous_done != _done_pending or previous_live != _live_completed
    if (dirty if _save_retry_at is None else now >= _save_retry_at):
        _save_done_pending()

    _done_until = done
    counts = (running, len(waiting_ids), len(failed_ids), len(done_ids), len(rows))
    # QUERY follows T3's newest-first order within each glow priority.
    thread = (waiting_ids or failed_ids or done_ids or [""])[0]
    # Use the stable start time of the oldest wait, not its growing age, so an
    # unchanged waiting chat does not advance the revision every second.
    oldest_since = int(wall - oldest) if oldest else 0
    signature = (*counts, blocked_count, oldest_since, thread)
    environment = environment_id()
    with _cond:
        expires = start + STALE_SECONDS
        now = time.monotonic()
        if now >= expires:
            # A refresh that stalled cannot signal recovery.
            return _current_locked(now)[1]
        changed = signature != _signature
        rev = _rev + 1 if changed else _rev
        body = encode(*counts, blocked=blocked_count, updated=int(wall), rev=rev, oldest_waiting=int(oldest),
                      thread=thread, environment=environment)
        _cache = (expires, body)
        _signature = signature
        _rev = rev
        if changed:
            _cond.notify_all()
    return body


def _current_locked(now):
    global _cache, _rev, _signature
    # Publish expiry once, even with multiple readers and a stalled worker.
    # No deadline while stale. Clearing the signature makes recovery visible
    # even if the worker comes back with exactly the previous counts.
    expires, _ = _cache
    if expires and now >= expires:
        _rev += 1
        _cache = (0.0, encode(rev=_rev))
        _signature = None
        _cond.notify_all()
    return _cache


def summary():
    with _cond:
        return _current_locked(time.monotonic())[1]


def wait_for_change(since, timeout=HOLD_SECONDS):
    deadline = time.monotonic() + timeout
    with _cond:
        while True:
            now = time.monotonic()
            expires, body = _current_locked(now)
            if since != _rev or now >= deadline:
                return body
            # Unchanged refreshes extend expiry silently. Recheck at the
            # previous expiry without extending the client's original hold.
            wake = min(deadline, expires) if expires else deadline
            _cond.wait(wake - now)


def refresh_loop():
    while True:
        try:
            refresh_summary()
        except Exception as exc:
            logging.warning("T3 Island Light status refresh failed (%s)", type(exc).__name__)
        time.sleep(POLL_SECONDS)


class Handler(BaseHTTPRequestHandler):
    # Older widgets can't advertise a version. Limit their update to startup.
    renderer = b""
    display_version = ""
    renderer_until = 0

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        if path == "/widget":
            # A relative base keeps browser requests on this host and port.
            # Remove any addresses configured for standalone use before serving.
            try:
                from tools.build_widget import widget_html
                body = widget_html('[""]').encode()
            except (ImportError, OSError, ValueError):
                self.send_error(503, "Widget assets unavailable")
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'self' 'unsafe-inline'; style-src 'unsafe-inline'; base-uri 'none'")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if path not in ("/t3status.json", "/status", "/t3status.js"):
            self.send_response(404)
            self.end_headers()
            return
        query = parse_qs(parsed.query)
        if KEY and (query.get("key") or [""])[0] != KEY:
            self.send_response(403)
            self.end_headers()
            return
        since = (query.get("since") or [None])[0]
        display = query.get("display", [None])[0]
        phone = self.renderer and "iPhone" in self.headers.get("User-Agent", "")
        if phone and display == self.display_version:
            self.server.display_confirmed = True
        update = (path == "/t3status.js" and phone and
                  (display != self.display_version if display else
                   time.monotonic() < self.renderer_until))
        # A stale viewer may reconnect with the same counts after a release.
        if not (update and display) and since is not None and since.isdigit():
            body = wait_for_change(int(since))
        else:
            body = summary()
        if path == "/t3status.js":
            body = b"t3status(" + body + b");"
            if update and (display or time.monotonic() < self.renderer_until):
                body = self.renderer + body
            content_type = "application/javascript"
        else:
            content_type = "application/json"
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Access-Control-Allow-Origin", "*")
        if (self.client_address[0] == "127.0.0.1" and
                getattr(self.server, "display_confirmed", False)):
            self.send_header("X-T3-iPhone-Display", self.display_version)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *args):
        pass


def main():
    global PROJECT, ALL_PROJECTS, DONE_PULSE_SECONDS, FAILED_SECONDS, KEY
    ap = argparse.ArgumentParser(description="Read-only T3 Code status server for the phone status widget.")
    ap.add_argument("--port", type=int, default=8787)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--project", default=str(PROJECT), help="T3 Code project folder (default: parent of this script's folder)")
    ap.add_argument("--all-projects", action="store_true", help="monitor every non-archived T3 Code project instead of one --project folder")
    ap.add_argument("--done-seconds", type=float, default=DONE_PULSE_SECONDS)
    ap.add_argument("--failed-minutes", type=float, default=FAILED_SECONDS / 60)
    ap.add_argument("--key", default="", help="optional access key required as ?key=")
    ap.add_argument("--update-phone-display", action="store_true",
                    help="refresh outdated iPhone displays (60-second startup window for legacy views)")
    args = ap.parse_args()
    PROJECT = Path(args.project).resolve()
    ALL_PROJECTS = args.all_projects
    DONE_PULSE_SECONDS = args.done_seconds
    FAILED_SECONDS = args.failed_minutes * 60
    KEY = args.key
    if args.update_phone_display:
        from tools.build_widget import phone_display
        Handler.display_version, Handler.renderer = phone_display()
        Handler.renderer_until = time.monotonic() + 60
    threading.Thread(target=refresh_loop, daemon=True).start()
    ThreadingHTTPServer((args.host, args.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
