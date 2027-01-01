import http.client
import json
import threading
import time
import unittest
from http.server import ThreadingHTTPServer
from unittest.mock import patch

import status_server
from tools.build_widget import phone_display


class HostedWidgetTests(unittest.TestCase):
    def test_renderer_expires_and_never_changes_json(self):
        class Update(status_server.Handler):
            display_version, renderer = phone_display()
            renderer_until = time.monotonic() + 60

        self.assertIn(b'blocked:', Update.renderer)
        self.assertNotIn(b'__BASES__', Update.renderer)
        with ThreadingHTTPServer(("127.0.0.1", 0), Update) as server:
            def get(path, agent="iPhone"):
                client = http.client.HTTPConnection(*server.server_address, timeout=2)
                try:
                    client.request("GET", path, headers={"User-Agent": agent})
                    server.handle_request()
                    return client.getresponse().read()
                finally:
                    client.close()

            self.assertIn("blocked", json.loads(get("/status")))
            self.assertTrue(get("/t3status.js").startswith(Update.renderer + b"t3status("))
            self.assertTrue(get("/t3status.js", "iPad").startswith(b"t3status("))
            current = "/t3status.js?display=" + Update.display_version
            self.assertFalse(getattr(server, "display_confirmed", False))
            self.assertTrue(get(current).startswith(b"t3status("))
            self.assertTrue(server.display_confirmed)
            Update.renderer_until = 0
            with patch.object(status_server, "wait_for_change", side_effect=AssertionError):
                self.assertTrue(get("/t3status.js?display=old&since=0").startswith(Update.renderer))
            self.assertTrue(get("/t3status.js").startswith(b"t3status("))

    def test_public_widget_points_only_at_its_keyed_server(self):
        with ThreadingHTTPServer(("127.0.0.1", 0), status_server.Handler) as server, \
                patch.object(status_server, "KEY", "fixture"):
            worker = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01})
            worker.start()
            try:
                client = http.client.HTTPConnection(*server.server_address, timeout=2)
                try:
                    client.request("GET", "/widget")
                    page = client.getresponse()
                    html = page.read().decode()
                    self.assertEqual(page.status, 200)
                    self.assertIn("var bases = [\"\"];", html)
                    self.assertNotIn("http://localhost:8787", html)
                    self.assertIn("script-src 'self'", page.getheader("Content-Security-Policy"))
                    for path, code in [("/t3status.js", 403), ("/t3status.js?key=fixture", 200)]:
                        client.request("GET", path)
                        response = client.getresponse()
                        response.read()
                        self.assertEqual(response.status, code)
                finally:
                    client.close()
            finally:
                server.shutdown()
                worker.join()
