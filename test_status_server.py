import importlib.util
import json
from pathlib import Path
import sqlite3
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
        server._cache = (time.monotonic() + server.STALE_SECONDS, server.encode())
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
        live = [dict(threadId="active", latestRunId="a", status="running"),
                dict(threadId="stale", latestRunId=None, status="running"),
                dict(threadId="changed", latestRunId="other", status="running"),
                dict(threadId="background", latestRunId="d", status="completed",
                     pendingBackgroundTasks=[{"kind": "command"}])]

        with patch.object(server, "read_index", return_value=rows), \
                patch.object(server, "_thread_command", return_value=live), \
                patch.object(server.time, "monotonic", return_value=10) as clock, \
                patch.object(server.time, "time", return_value=1735689601):
            status = json.loads(server.refresh_summary())
            self.assertEqual((status["running"], status["waiting"], status["failed"],
                              status["done"], status["total"], status["updated"]),
                             (1, 1, 1, 0, 7, 1735689601))
            self.assertEqual(status["blocked"], 1)
            self.assertGreaterEqual(status["oldestWaiting"], 0)
            self.assertEqual(status["rev"], 1)
            rows[0] = ("active", "a", "completed", "2025-01-01T00:00:01Z", False, False, None)
            live[0]["status"] = "completed"
            status = json.loads(server.refresh_summary())
            self.assertEqual((status["running"], status["blocked"], status["done"]), (0, 1, 1))
            self.assertEqual(status["rev"], 2)
            clock.return_value += 16
            self.assertEqual(json.loads(server.refresh_summary())["done"], 1)
            rows[0] = ("active", "a", "completed", "2025-01-01T00:00:01Z", False, False, None, "2025-01-01T00:00:02Z")
            self.assertEqual(json.loads(server.refresh_summary())["done"], 0)

    def test_query_and_link_follow_t3_order_within_glow_priority(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.executescript("""
            CREATE TABLE projection_projects(project_id, workspace_root, deleted_at, archived_at);
            CREATE TABLE orchestration_v2_projection_threads(
                thread_id, project_id, updated_at, payload_json, deleted_at, archived_at);
            CREATE TABLE orchestration_v2_projection_runs(thread_id, run_id, ordinal, status, completed_at);
            CREATE TABLE orchestration_v2_projection_runtime_requests(thread_id, status);
            CREATE TABLE orchestration_v2_projection_turn_items(thread_id, run_id, status, type, payload_json);
            INSERT INTO projection_projects VALUES (1, 'project', NULL, NULL);
        """)
        for tid, second, status in [("old", 1, "running"), ("done", 5, "completed"),
                                    ("ask-a", 2, "running"), ("ask-b", 2, "running"),
                                    ("fail", 3, "failed"), ("work", 6, "running"),
                                    ("child", 7, "running")]:
            stamp = f"2025-01-01T00:00:{second:02d}Z"
            data = {"lineage": {"relationshipToParent": "subagent"}} if tid == "child" else {}
            db.execute("INSERT INTO orchestration_v2_projection_threads VALUES (?,1,?,?,NULL,NULL)",
                       (tid, stamp, json.dumps(data)))
            db.execute("INSERT INTO orchestration_v2_projection_runs VALUES (?,?,1,?,?)",
                       (tid, tid, status, None if status == "running" else stamp))
            if status == "running" and tid != "work":
                db.execute("INSERT INTO orchestration_v2_projection_runtime_requests VALUES (?,'pending')", (tid,))

        def query():
            return db.execute(server.QUERY, ("project",)).fetchall()

        live = [dict(threadId="work", latestRunId="work", status="running"),
                dict(threadId="done", latestRunId="done", status="completed")]
        with patch.object(server, "read_index", side_effect=query), \
                patch.object(server, "_thread_command", return_value=live), \
                patch.object(server.time, "time", return_value=1735689612):
            status = json.loads(server.refresh_summary())
            self.assertEqual((status["total"], status["running"], status["waiting"],
                              status["failed"], status["done"]), (6, 1, 3, 1, 1))
            self.assertEqual((status["thread"], status["oldestWaiting"]), ("ask-b", 11))
            for tid, expected in [("ask-b", "ask-a"), ("ask-a", "old"), ("old", "fail"),
                                  ("fail", "done"), ("done", "")]:
                db.execute("UPDATE orchestration_v2_projection_threads SET archived_at=1 WHERE thread_id=?", (tid,))
                self.assertEqual(json.loads(server.refresh_summary())["thread"], expected)

            db.execute("""INSERT INTO orchestration_v2_projection_turn_items
                          VALUES ('work','work','running','dynamic_tool',?)""",
                       (json.dumps({"toolName": "t3_thread_wait"}),))
            status = json.loads(server.refresh_summary())
            self.assertEqual((status["blocked"], status["running"], status["waiting"]), (1, 0, 0))
            db.execute("INSERT INTO orchestration_v2_projection_runtime_requests VALUES ('work','pending')")
            status = json.loads(server.refresh_summary())
            self.assertEqual((status["blocked"], status["waiting"], status["thread"]), (0, 1, "work"))

    def test_all_projects_query_includes_other_workspaces(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.executescript("""
            CREATE TABLE projection_projects(project_id, workspace_root, deleted_at, archived_at);
            CREATE TABLE orchestration_v2_projection_threads(
                thread_id, project_id, updated_at, payload_json, deleted_at, archived_at);
            CREATE TABLE orchestration_v2_projection_runs(thread_id, run_id, ordinal, status, completed_at);
            CREATE TABLE orchestration_v2_projection_runtime_requests(thread_id, status);
            CREATE TABLE orchestration_v2_projection_turn_items(thread_id, run_id, status, type, payload_json);
            INSERT INTO projection_projects VALUES (1, 'one', NULL, NULL);
            INSERT INTO projection_projects VALUES (2, 'two', NULL, NULL);
        """)
        for tid, pid in [("a", 1), ("b", 2)]:
            db.execute("INSERT INTO orchestration_v2_projection_threads VALUES (?,?,?,?,NULL,NULL)",
                       (tid, pid, "2025-01-01T00:00:00Z", "{}"))
            db.execute("INSERT INTO orchestration_v2_projection_runs VALUES (?,?,1,'running',NULL)", (tid, tid))
        self.assertEqual([r[0] for r in db.execute(server.QUERY, ("one",))], ["a"])
        self.assertEqual(sorted(r[0] for r in db.execute(server.QUERY_ALL)), ["a", "b"])

    def test_unseen_done_between_discovery_and_done_windows(self):
        stamp = "2025-01-01T00:00:00Z"
        rows = [("unseen", "r", "completed", stamp, False, False),
                ("seen", "s", "completed", stamp, False, False, None, stamp),
                ("settled", "t", "completed", stamp, False, False, None, None, stamp)]
        with patch.object(server, "read_index", return_value=rows), \
                patch.object(server, "show_thread", return_value=dict(threadId="unseen", status="completed")) as show, \
                patch.object(server.time, "time", return_value=1735689600 + server.DISCOVERY_SECONDS + 1):
            status = json.loads(server.refresh_summary())
            self.assertEqual((status["done"], status["thread"]), (1, "unseen"))
            show.assert_called_once_with("unseen", 1.0)

    def test_running_to_completed_needs_confirmation(self):
        rows = [("chat", "r", "running", None, False, False)]
        with patch.object(server, "read_index", return_value=rows), \
                patch.object(server, "live_status", side_effect=["running", "unknown", "running", None]), \
                patch.object(server.time, "monotonic", return_value=10) as clock, \
                patch.object(server.time, "time", return_value=1735689601):
            self.assertEqual(json.loads(server.refresh_summary())["running"], 1)
            rows[0] = ("chat", "r", "completed", "2025-01-01T00:00:00Z", False, False)
            for running, done in [(0, 0), (1, 0), (0, 1)]:
                status = json.loads(server.refresh_summary())
                self.assertEqual((status["running"], status["done"]), (running, done))
                clock.return_value += server.RECHECK_SECONDS

    def test_interrupted_save_preserves_previous_file_and_retries(self):
        stamp = "2025-01-01T00:00:00Z"
        rows = [("old", "a", "completed", stamp, False, False)]
        with patch.object(server, "read_index", return_value=rows), \
                patch.object(server, "live_status", return_value=None), \
                patch.object(server.time, "time", return_value=1735689601), \
                patch.object(server.time, "monotonic", return_value=10) as clock:
            server.refresh_summary()
            path = server._project_state()
            original = path.read_bytes()
            rows[0] = ("new", "b", "completed", stamp, False, False)
            with patch.object(server.os, "replace", side_effect=OSError) as replace:
                with self.assertLogs(level="WARNING"):
                    self.assertEqual(json.loads(server.refresh_summary())["done"], 1)
                self.assertEqual(path.read_bytes(), original)
                self.assertEqual(list(path.parent.iterdir()), [path])
                clock.return_value += 1
                server.refresh_summary()
                self.assertEqual(replace.call_count, 1)
            clock.return_value += 5
            server.refresh_summary()
            self.assertEqual(json.loads(path.read_bytes())["done"], [["new", "b"]])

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

    def test_one_snapshot_covers_all_runs_and_rejects_changed_or_missing_runs(self):
        stamp = "2025-01-01T00:00:00Z"
        rows = [(str(i), "r", "completed", stamp, False, False) for i in range(30)]
        rows.append(("active", "r", "running", None, False, False))
        threads = [dict(threadId=str(i), latestRunId="r", status="completed") for i in range(29)]
        threads[0]["latestRunId"] = "newer"
        threads[1]["status"] = "failed"
        threads[-1].update(status="waiting", waitingForInput=True)
        threads.append(dict(threadId="active", latestRunId="r", status="running"))
        with patch.object(server, "read_index", return_value=rows), \
                patch.object(server, "_thread_command", return_value=threads) as command, \
                patch.object(server.time, "monotonic", return_value=10) as clock, \
                patch.object(server.time, "time", return_value=1735689601):
            status = json.loads(server.refresh_summary())
            self.assertEqual((status["running"], status["waiting"], status["done"]), (1, 1, 26))
            self.assertEqual(status["thread"], "28")
            clock.return_value += server.POLL_SECONDS
            self.assertEqual(json.loads(server.refresh_summary()), status)
            command.assert_called_once_with(["list"], server.CLI_BUDGET_SECONDS)
            clock.return_value += server.RECHECK_SECONDS
            command.side_effect = subprocess.TimeoutExpired("t3", 2)
            with self.assertLogs(level="WARNING"):
                status = json.loads(server.refresh_summary())
            self.assertEqual((status["running"], status["waiting"], status["done"]), (0, 0, 26))

    def test_input_takes_precedence_over_background_work(self):
        thread = dict(threadId="chat", latestRunId="r", status="waiting")
        for fields, expected in [
            ({}, "blocked"),
            (dict(status="running", blockedOnThreadWait=True), "blocked"),
            (dict(status="running", pendingBackgroundTasks=[{"kind": "subagent"}]), "blocked"),
            (dict(status="completed", pendingBackgroundTasks=[{"kind": "background_task"}]), "blocked"),
            (dict(status="running", pendingBackgroundTasks=[{"kind": "monitor"}]), "running"),
            (dict(status="completed", pendingBackgroundTasks=[{"kind": "command"}]), None),
            (dict(status="completed", pendingBackgroundTasks=[{"kind": "command", "awaited": True}]), "blocked"),
            (dict(pendingBackgroundTasks=[{"kind": "subagent", "needsUserAction": True}]), "waiting"),
            (dict(pendingBackgroundTasks=[{"kind": "subagent"}], waitingForInput=True), "waiting"),
            (dict(blockedOnThreadWait=True, pendingRequestCount=1), "waiting"),
            (dict(status="running", activeRunId=None), "unknown"),
            (dict(status="running", activeRunId="other"), "unknown"),
            (dict(status="completed", latestRunId="other"), "unknown"),
        ]:
            with self.subTest(fields=fields):
                self.assertEqual(server._thread_status({**thread, **fields}, "chat", "r"), expected)

    def test_passive_wait_changes_revision_without_input_age_or_link(self):
        rows = [("chat", "r", "running", None, False, True, "2025-01-01T00:00:00Z")]
        with patch.object(server, "read_index", return_value=rows), \
                patch.object(server, "live_status", return_value="running") as show:
            status = json.loads(server.refresh_summary())
            self.assertEqual((status["running"], status["blocked"], status["waiting"]), (0, 1, 0))
            self.assertEqual((status["thread"], status["oldestWaiting"]), ("", 0))
            self.assertEqual(json.loads(server.refresh_summary())["rev"], status["rev"])
            show.assert_not_called()
            rows[0] = ("chat", "r", "running", None, True, True)
            question = json.loads(server.refresh_summary())
            self.assertEqual((question["blocked"], question["waiting"], question["thread"]), (0, 1, "chat"))
            rows[0] = ("chat", "r", "running", None, False, False)
            resumed = json.loads(server.refresh_summary())
            self.assertEqual((resumed["blocked"], resumed["running"]), (0, 1))
            rows[0] = ("chat", "r", "waiting", None, False, False)
            paused = json.loads(server.refresh_summary())
            self.assertEqual((paused["blocked"], paused["waiting"], paused["running"]), (1, 0, 0))
            rows[0] = ("chat", "r", "interrupted", None, False, False)
            idle = json.loads(server.refresh_summary())
            self.assertEqual((idle["blocked"], idle["rev"]), (0, paused["rev"] + 1))

    def test_cli_waiting_chat_drives_link_age_and_revision(self):
        rows = [("failure", "r", "failed", "2025-01-01T00:00:00Z", False, False),
                ("first", "r", "running", None, False, False, "2025-01-01T00:00:00Z"),
                ("second", "r", "running", None, False, False, "2025-01-01T00:00:00Z")]

        def snapshot(args, timeout):
            return [dict(threadId=tid, latestRunId="r", status="running", waitingForInput=tid == waiting)
                    for tid in ("second", "first")]

        with patch.object(server, "read_index", return_value=rows), \
                patch.object(server, "_thread_command", side_effect=snapshot), \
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
        replies = [dict(threadId="background", latestRunId="r", status="waiting", pendingBackgroundTasks=[{"kind": "subagent"}]),
                   dict(threadId="question", latestRunId="r", waitingForInput=True)]
        finished = [dict(threadId=tid, latestRunId="r", status="completed") for tid in ("background", "question")]
        with patch.object(server, "read_index", return_value=rows), \
                patch.object(server, "_thread_command", side_effect=[replies, replies, finished]) as show, \
                patch.object(server.time, "monotonic", return_value=10) as clock, \
                patch.object(server.time, "time", return_value=1735689612) as wall:
            status = json.loads(server.refresh_summary())
            self.assertEqual((status["running"], status["blocked"], status["waiting"], status["done"]), (0, 1, 1, 0))
            self.assertEqual((status["thread"], status["oldestWaiting"]), ("question", 11))
            wall.return_value += 901
            clock.return_value += 901
            status = json.loads(server.refresh_summary())
            self.assertEqual((status["running"], status["blocked"], status["waiting"], status["done"]), (0, 1, 1, 0))
            self.assertEqual(show.call_count, 2)
            clock.return_value += server.RECHECK_SECONDS
            self.assertEqual(json.loads(server.refresh_summary())["done"], 2)
            clock.return_value += server.RECHECK_SECONDS
            self.assertEqual(json.loads(server.refresh_summary())["done"], 2)
            self.assertEqual(server._wait_checks, {})
            self.assertEqual(show.call_count, 3)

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

    def test_held_poll_expires_once_and_wakes_on_identical_recovery(self):
        rows = [("chat", "r", "running", None, True, False, None)]
        with patch.object(server, "read_index", return_value=rows), \
                patch.object(server, "environment_id", return_value="env"), \
                patch.object(server.time, "monotonic", return_value=10) as clock:
            fresh = json.loads(server.refresh_summary())
            clock.return_value += 2

            def stall(timeout):
                self.assertEqual(timeout, server.STALE_SECONDS - 2)
                clock.return_value += timeout
                return False

            with patch.object(server._cond, "wait", side_effect=stall) as wait:
                stale = server.wait_for_change(fresh["rev"])
                wait.assert_called_once()
                self.assertEqual(stale, server.encode(rev=fresh["rev"] + 1))
                self.assertEqual(server.summary(), stale)
                self.assertEqual(server.wait_for_change(fresh["rev"]), stale)
                wait.assert_called_once()

            def recover(timeout):
                self.assertEqual(timeout, server.HOLD_SECONDS)
                clock.return_value += 1
                server.refresh_summary()
                return True

            stale_rev = json.loads(stale)["rev"]
            with patch.object(server._cond, "wait", side_effect=recover) as wait, \
                    patch.object(server._cond, "notify_all") as notify:
                recovered = json.loads(server.wait_for_change(stale_rev))
                wait.assert_called_once()
                notify.assert_called_once()
            self.assertEqual(recovered["rev"], stale_rev + 1)
            self.assertGreater(recovered["updated"], 0)
            self.assertEqual((recovered["waiting"], recovered["thread"]), (1, "chat"))

    def test_late_refresh_cannot_end_or_restart_a_stale_hold(self):
        with patch.object(server, "read_index", return_value=[]), \
                patch.object(server, "environment_id", return_value="") as environment, \
                patch.object(server.time, "monotonic", return_value=10) as clock:
            fresh = json.loads(server.refresh_summary())
            clock.return_value += server.STALE_SECONDS
            stale = server.summary()
            self.assertEqual(stale, server.encode(rev=fresh["rev"] + 1))

            def slow_lookup():
                clock.return_value += server.STALE_SECONDS
                return "env"

            environment.side_effect = slow_lookup
            with patch.object(server._cond, "notify_all") as notify:
                self.assertEqual(server.refresh_summary(), stale)
                notify.assert_not_called()

            def timeout(seconds):
                self.assertEqual(seconds, server.HOLD_SECONDS)
                clock.return_value += seconds
                return False

            with patch.object(server._cond, "wait", side_effect=timeout) as wait:
                self.assertEqual(server.wait_for_change(json.loads(stale)["rev"]), stale)
                wait.assert_called_once()

    def test_unchanged_refresh_extends_freshness_but_not_poll_deadline(self):
        with patch.object(server, "read_index", return_value=[]), \
                patch.object(server, "environment_id", return_value=""), \
                patch.object(server.time, "monotonic", return_value=10) as clock:
            fresh = json.loads(server.refresh_summary())
            waits = []

            def renew(timeout):
                waits.append(timeout)
                self.assertLessEqual(len(waits), 2)
                if len(waits) == 1:
                    clock.return_value += 4
                    server.refresh_summary()
                    clock.return_value += 1
                else:
                    clock.return_value += timeout
                return False

            with patch.object(server._cond, "wait", side_effect=renew):
                result = server.wait_for_change(fresh["rev"], timeout=7)
            self.assertEqual(waits, [5, 2])
            self.assertEqual(json.loads(result)["rev"], fresh["rev"])
            self.assertGreater(json.loads(result)["updated"], 0)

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
