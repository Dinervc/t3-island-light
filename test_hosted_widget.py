import http.client
import threading
import unittest
from http.server import ThreadingHTTPServer
from unittest.mock import patch

import status_server


class HostedWidgetTests(unittest.TestCase):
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
