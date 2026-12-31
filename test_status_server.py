import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

import status_server as server


class StatusServerTests(unittest.TestCase):
    def setUp(self):
        server._checks = {}
        server._wait_checks = {}
        server._done_until = {}
        server._done_pending = set()
        server._live_completed = set()
        server._done_loaded = None
        server._cache = (0, server.encode())
        server._rev = 0
        server._signature = None
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self._done_state = patch.object(server, "DONE_STATE", Path(self._tmp.name) / "done.json")
        self._done_state.start()
        self.addCleanup(self._done_state.stop)

    def test_live_and_stale_runs(self):
        rows = [
            ("active", "a", "running", None, False, False, None),
            ("stale", "s", "running", None, False, False, None),
            ("changed", "c", "running", None, False, False, None),
            ("pending", "p", "running", None, True, False, "2025-01-01T00:00:00Z"),
            ("blocked", "b", "running", None, False, True, "2025-01-01T00:00:00Z"),
            ("background", "d", "completed", "2025-01-01T00:00:00Z", False, False, None, "2025-01-01T00:00:01Z"),
            ("failed", "f", "failed", "2025-01-01T00:00:00Z", False, False, None),
        ]
        live = {"active": ("running", "a"), "stale": ("running", None),
                "changed": ("running", "other"), "background": ("completed", None)}
        def show(tid, timeout):
            st, rid = live[tid]
            return dict(threadId=tid, status=st, activeRunId=rid,
                        pendingBackgroundTasks=[{"kind": "command"}])

        with patch.object(server, "read_index", return_value=rows), \
                patch.object(server, "show_thread", side_effect=show), \
                patch.object(server.time, "monotonic", return_value=10) as clock, \
                patch.object(server.time, "time", return_value=1735689601):
            status = json.loads(server.refresh_summary())
            self.assertEqual((status["running"], status["waiting"], status["failed"],
                              status["done"], status["total"], status["updated"]),
                             (1, 2, 1, 0, 7, 1735689601))
            self.assertGreaterEqual(status["oldestWaiting"], 0)
            self.assertEqual(status["rev"], 1)
            rows[0] = ("active", "a", "completed", "2025-01-01T00:00:01Z", False, False, None)
            live["active"] = ("completed", None)
            status = json.loads(server.refresh_summary())
            self.assertEqual((status["running"], status["done"]), (0, 1))
            self.assertEqual(status["rev"], 2)
            clock.return_value += 16
            self.assertEqual(json.loads(server.refresh_summary())["done"], 1)
            rows[0] = ("active", "a", "completed", "2025-01-01T00:00:01Z", False, False, None, "2025-01-01T00:00:02Z")
            self.assertEqual(json.loads(server.refresh_summary())["done"], 0)

    def test_done_survives_restart(self):
        rows = [("chat", "r", "completed", "2025-01-01T00:00:00Z", False, False, None)]
        with patch.object(server, "read_index", return_value=rows), \
                patch.object(server, "show_thread", return_value=dict(threadId="chat", status="completed")), \
                patch.object(server.time, "monotonic", return_value=10), \
                patch.object(server.time, "time", return_value=1735689601):
            self.assertEqual(json.loads(server.refresh_summary())["done"], 1)

        # Start with fresh module globals. Only the on-disk record can explain
        # a completion older than the discovery window.
        restarted = importlib.util.module_from_spec(server.__spec__)
        server.__spec__.loader.exec_module(restarted)
        restarted.DONE_STATE = server.DONE_STATE
        with patch.object(restarted, "read_index", return_value=rows), \
                patch.object(restarted.time, "time", return_value=1735689601 + server.DONE_WINDOW_SECONDS):
            self.assertEqual(json.loads(restarted.refresh_summary())["done"], 1)

    def test_active_runs_get_first_use_of_shared_cli_budget(self):
        rows = [(tid, "r", "completed", "2025-01-01T00:00:00Z", False, False)
                for tid in ("a", "b", "c", "d")]
        rows.append(("active", "r", "running", None, False, False))
        calls = []

        def check(tid, rid, timeout):
            calls.append((tid, timeout))
            clock.return_value += timeout
            if tid == "a":
                raise subprocess.TimeoutExpired("t3", timeout)
            return "running" if tid == "active" else None

        with patch.object(server, "read_index", return_value=rows), \
                patch.object(server, "live_status", side_effect=check), \
                patch.object(server.time, "monotonic", return_value=10) as clock, \
                patch.object(server.time, "time", return_value=1735689601):
            with self.assertLogs(level="WARNING"):
                status = json.loads(server.refresh_summary())
            self.assertEqual(status["running"], 1)
            self.assertEqual(calls, [("active", 1.5), ("a", 0.5)])
            # A failed check moves to the back of the queue. Cached active
            # runs leave the whole budget available to recent completions.
            clock.return_value += server.POLL_SECONDS
            self.assertEqual(json.loads(server.refresh_summary())["running"], 1)
            self.assertEqual(calls[2:], [("b", 1.0), ("c", 1.0)])
            clock.return_value += server.POLL_SECONDS
            server.refresh_summary()
            self.assertEqual(calls[4:], [("active", 1.5), ("d", 0.5)])

    def test_cli_waiting_chat_drives_link_age_and_revision(self):
        rows = [("failure", "r", "failed", "2025-01-01T00:00:00Z", False, False),
                ("first", "r", "running", None, False, False, "2025-01-01T00:00:00Z"),
                ("second", "r", "running", None, False, False, "2025-01-01T00:00:00Z")]

        def show(tid, timeout):
            return dict(threadId=tid, status="running", activeRunId="r", waitingForInput=tid == waiting)

        with patch.object(server, "read_index", return_value=rows), \
                patch.object(server, "show_thread", side_effect=show), \
                patch.object(server.time, "monotonic", return_value=10) as clock, \
                patch.object(server.time, "time", return_value=1735689612):
            for rev, waiting in enumerate(("first", "second"), 1):
                status = json.loads(server.refresh_summary())
                self.assertEqual((status["waiting"], status["running"], status["failed"]), (1, 1, 1))
                self.assertEqual((status["thread"], status["oldestWaiting"], status["rev"]),
                                 (waiting, 12, rev))
                self.assertEqual(json.loads(server.refresh_summary())["rev"], rev)
                clock.return_value += server.RECHECK_SECONDS

    def test_recent_completions_can_still_be_live(self):
        rows = [(tid, "r", "completed", "2025-01-01T00:00:00Z", False, False, "2025-01-01T00:00:01Z")
                for tid in ("background", "question")]
        replies = [dict(threadId="background", status="waiting", pendingBackgroundTasks=["task"]),
                   dict(threadId="question", waitingForInput=True)]
        finished = [dict(threadId=tid, status="completed") for tid in ("background", "question")]
        with patch.object(server, "read_index", return_value=rows), \
                patch.object(server, "show_thread", side_effect=replies * 2 + finished) as show, \
                patch.object(server.time, "monotonic", return_value=10) as clock, \
                patch.object(server.time, "time", return_value=1735689612) as wall:
            status = json.loads(server.refresh_summary())
            self.assertEqual((status["running"], status["waiting"], status["done"]), (1, 1, 0))
            self.assertEqual((status["thread"], status["oldestWaiting"]), ("question", 11))
            wall.return_value += 901
            clock.return_value += 901
            status = json.loads(server.refresh_summary())
            self.assertEqual((status["running"], status["waiting"], status["done"]), (1, 1, 0))
            self.assertEqual(show.call_count, 4)
            clock.return_value += server.RECHECK_SECONDS
            self.assertEqual(json.loads(server.refresh_summary())["done"], 2)
            clock.return_value += server.RECHECK_SECONDS
            self.assertEqual(json.loads(server.refresh_summary())["done"], 2)
            self.assertEqual(server._wait_checks, {})
            self.assertEqual(show.call_count, 6)

    def test_background_survives_restart_and_failed_recheck(self):
        rows = [("chat", "r", "completed", "2025-01-01T00:00:00Z", False, False)]
        replies = ["running", subprocess.TimeoutExpired("t3", 1), "running", None]
        with patch.object(server, "read_index", return_value=rows), \
                patch.object(server, "live_status", side_effect=replies), \
                patch.object(server.time, "monotonic", return_value=10) as clock, \
                patch.object(server.time, "time", return_value=1735689601) as wall:
            self.assertEqual(json.loads(server.refresh_summary())["running"], 1)
            server._done_loaded = None
            wall.return_value += server.DONE_WINDOW_SECONDS
            with patch.object(server, "CLI_BUDGET_SECONDS", 0):
                self.assertEqual(json.loads(server.refresh_summary())["done"], 0)
            with self.assertLogs(level="WARNING"):
                self.assertEqual(json.loads(server.refresh_summary())["done"], 0)
            clock.return_value += server.RECHECK_SECONDS
            self.assertEqual(json.loads(server.refresh_summary())["running"], 1)
            clock.return_value += server.RECHECK_SECONDS
            self.assertEqual(json.loads(server.refresh_summary())["done"], 1)

    def test_malformed_timestamps_are_isolated(self):
        stamp = "2025-01-01T00:00:00Z"
        rows = [
            ("invalid", "r", "completed", 123, False, False),
            ("completed", "r", "completed", stamp, False, False, None, 123, ["bad"]),
            ("pending", "r", "running", None, True, False, 123),
            ("invalid-failure", "r", "failed", 123, False, False),
            ("failure", "r", "failed", stamp, False, False),
        ]
        with patch.object(server, "read_index", return_value=rows), \
                patch.object(server, "live_status", return_value=None) as check, \
                patch.object(server.time, "time", return_value=1735689601):
            status = json.loads(server.refresh_summary())
            self.assertEqual((status["done"], status["waiting"], status["failed"],
                              status["oldestWaiting"]), (1, 1, 1, 0))
            check.assert_called_once_with("completed", "r", timeout=1.0)

    def test_project_state_imports_visible_runs_and_prunes_disappeared_threads(self):
        stamp = "2025-01-01T00:00:00Z"
        rows = [("first", "r", "completed", stamp, False, False)]
        server.DONE_STATE.write_text(json.dumps([["first", "r"], ["second", "r"]]))
        with patch.object(server, "read_index", return_value=rows), \
                patch.object(server.time, "time", return_value=1735689601 + server.DONE_WINDOW_SECONDS), \
                patch.object(server, "PROJECT", Path("one")):
            self.assertEqual(json.loads(server.refresh_summary())["done"], 1)
            first = server._project_state()
            self.assertEqual(json.loads(first.read_text())["done"], [["first", "r"]])
            with patch.object(server, "PROJECT", Path("two")):
                rows[0] = ("second", "r", "completed", stamp, False, False)
                self.assertEqual(json.loads(server.refresh_summary())["done"], 1)
                second = server._project_state()
            rows.clear()
            self.assertEqual(json.loads(server.refresh_summary())["done"], 0)
            self.assertEqual(json.loads(first.read_text())["done"], [])
            self.assertEqual(json.loads(second.read_text())["done"], [["second", "r"]])

    def test_failed_and_stalled_refresh(self):
        rows = [("chat", "r", "running", None, False, False, None)]
        with patch.object(server, "read_index", return_value=rows), \
                patch.object(server, "show_thread") as show, \
                patch.object(server.time, "monotonic", return_value=10) as clock:
            show.return_value = dict(threadId="chat", status="running", activeRunId="r")
            self.assertEqual(json.loads(server.refresh_summary())["running"], 1)
            clock.return_value += 6
            self.assertEqual(json.loads(server.summary())["running"], 0)
            show.side_effect = subprocess.TimeoutExpired("t3", 1)
            with self.assertLogs(level="WARNING"):
                self.assertEqual(json.loads(server.refresh_summary())["running"], 0)
            show.side_effect = None
            clock.return_value += 4
            self.assertEqual(json.loads(server.refresh_summary())["running"], 1)

    def test_wait_for_change_returns_on_rev(self):
        server._rev = 5
        server._cache = (time.monotonic() + 10, server.encode(rev=5))
        result = {}
        ready = threading.Event()

        def waiter():
            with server._cond:
                ready.set()
                result["body"] = json.loads(server.wait_for_change(5, timeout=2))

        t = threading.Thread(target=waiter)
        t.start()
        self.assertTrue(ready.wait(1))
        rows = [("chat", "r", "running", None, False, False)]
        notify = server._cond.notify_all

        def verify_publication():
            self.assertEqual(json.loads(server.summary())["rev"], 6)
            notify()

        with patch.object(server, "read_index", return_value=rows), \
                patch.object(server, "live_status", return_value="running"), \
                patch.object(server._cond, "notify_all", side_effect=verify_publication):
            server.refresh_summary()
        t.join(1)
        self.assertFalse(t.is_alive())
        self.assertEqual(result["body"]["rev"], 6)
        self.assertEqual(result["body"]["running"], 1)

    def test_host_defaults_to_loopback_and_allows_override(self):
        for args, host in [([], "127.0.0.1"), (["--host", "0.0.0.0"], "0.0.0.0")]:
            with self.subTest(args=args), patch("sys.argv", ["status_server.py", *args]), \
                    patch.object(server.threading, "Thread"), \
                    patch.object(server, "ThreadingHTTPServer") as http:
                server.main()
                http.assert_called_once_with((host, 8787), server.Handler)

    def test_hung_cli(self):
        with tempfile.TemporaryDirectory() as directory:
            cli = Path(directory) / "t3"
            cli.write_text("#!/bin/sh\nsleep 10 &\nwait\n")
            cli.chmod(0o700)
            with patch.object(server, "T3", cli):
                start = time.monotonic()
                with self.assertRaises(subprocess.TimeoutExpired):
                    server.show_thread("chat", 0.1)
                self.assertLess(time.monotonic() - start, 1.0)


if __name__ == "__main__":
    unittest.main()
