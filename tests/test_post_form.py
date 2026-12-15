# SPDX-License-Identifier: GPL-3.0-or-later
"""post_form against a real local HTTP server (no fixtures): multipart and
url-encoded bodies both go out. (A function-level `import urllib.parse` used to
make every multipart post fail with UnboundLocalError.)"""
import http.server
import os
import sys
import threading
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from chance import posting  # noqa: E402


class _Echo(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        reply = (self.headers["Content-Type"].split(";")[0] + "\n").encode() + body
        self.send_response(200)
        self.send_header("Content-Length", str(len(reply)))
        self.end_headers()
        self.wfile.write(reply)

    def log_message(self, *args):
        pass


class PostFormTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = http.server.HTTPServer(("127.0.0.1", 0), _Echo)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.url = "http://127.0.0.1:%d/post.php" % cls.server.server_address[1]

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        env = {k: v for k, v in os.environ.items() if k != "CHANCE_FIXTURES"}
        env["no_proxy"] = env["NO_PROXY"] = "127.0.0.1,localhost"
        patcher = mock.patch.dict(os.environ, env, clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_multipart(self):
        r = posting.post_form(self.url, {"body": "olá", "thread": "1"}, {})
        self.assertEqual(r.status, 200)
        self.assertTrue(r.body.startswith("multipart/form-data\n"))
        self.assertIn('name="body"', r.body)
        self.assertIn("olá", r.body)

    def test_urlencoded(self):
        r = posting.post_form(self.url, {"a": "1", "b": ["x", "y"], "c": None}, {}, urlencoded=True)
        self.assertEqual(r.status, 200)
        self.assertEqual(r.body, "application/x-www-form-urlencoded\na=1&b=x&b=y")


if __name__ == "__main__":
    unittest.main()
