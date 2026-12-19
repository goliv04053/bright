"""Browser checks: spotting them, the app's own requests around them, and the
waits each site learns (bright/ui/clearance.py). The hidden browser itself is
driven by tests/drive15.py."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_sites  # noqa: E402,F401  (base fixtures + BRIGHT_FIXTURES)
from cfserver import Server  # noqa: E402
from langs import InLanguage  # noqa: E402

from bright import errors, net  # noqa: E402
from bright.storage import Storage  # noqa: E402
from bright.ui import clearance  # noqa: E402

FX = os.environ["BRIGHT_FIXTURES"]


class HelperTests(unittest.TestCase):
    def test_challenge_header(self):
        # holotower answers 403 with "cf-mitigated: challenge" (real test, 2026-12-19)
        self.assertTrue(net.is_challenge_header({"cf-mitigated": "challenge"}))
        self.assertFalse(net.is_challenge_header({"server": "Apache"}))

    def test_disclaimer_and_fake_media(self):
        self.assertTrue(net.is_disclaimer("https://8chan.moe/.static/pages/disclaimer.html?r=1"))
        self.assertFalse(net.is_disclaimer("https://8chan.moe/v/res/1.html"))
        fake = {"Age": "0", "Expires": "0", "Cache-Control": "no-cache, no-store"}
        self.assertTrue(net.is_fake_media("https://8chan.moe/.media/abc.png", fake))
        self.assertFalse(net.is_fake_media("https://8chan.moe/.media/abc.png", {"Age": "10"}))
        self.assertFalse(net.is_fake_media("https://8chan.moe/boards.js", fake))

    def test_check_url(self):
        from bright.ui import clearance
        page = b"<!DOCTYPE html><html><title>Just a moment...</title>"
        cases = [("https://sys.4chan.org/captcha?board=po", page, "https://sys.4chan.org/captcha?board=po"),
                 ("https://8chan.moe/boards.js", page, "https://8chan.moe/"),
                 ("https://a.test/boards.json", page, "https://a.test/"),
                 ("https://8chan.moe/v/res/1.html", b"", "https://8chan.moe/")]
        for url, body, want in cases:
            self.assertEqual(clearance.check_url(net.GatewayRequired(url, 403, body)), want, url)

    def test_host_key(self):
        self.assertEqual(net.host_key("https://a.4cdn.org/po/catalog.json"), "4cdn.org")
        self.assertEqual(net.host_key("https://boards.4chan.org/po/"), "4chan.org")
        self.assertEqual(net.host_key("https://lainchan.org/"), "lainchan.org")
        self.assertEqual(net.host_key("http://127.0.0.1:8000/x"), "127.0.0.1")

    def test_origin(self):
        self.assertEqual(net.origin("https://a.4cdn.org/po/catalog.json?x=1"), "https://a.4cdn.org")

    def test_site_cookie_keeps_clearance(self):
        # karachan sends "regulamin=accepted" itself; cf_clearance must still go along
        import http.server
        import threading
        seen = []

        class Echo(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                seen.append(self.headers.get("Cookie"))
                self.send_response(200)
                self.send_header("Content-Length", "2")
                self.end_headers()
                self.wfile.write(b"ok")
        srv = http.server.HTTPServer(("127.0.0.1", 0), Echo)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            net.import_cookies([("127.0.0.1", "/", "cf_clearance", "abc", False, None)])
            with mock.patch.dict(os.environ, {"BRIGHT_FIXTURES": ""}):
                net.fetch(f"http://127.0.0.1:{srv.server_port}/x", headers={"Cookie": "regulamin=accepted"})
        finally:
            srv.shutdown()
            srv.server_close()
        self.assertIn("regulamin=accepted", seen[0])
        self.assertIn("cf_clearance=abc", seen[0])

    def test_karachan_rules_cookie(self):
        # the rules page hides the boards; the cookie must be in the jar (and the browser)
        from bright.sites import make_site
        make_site("karachan", {"type": "karachan", "name": "Karachan", "baseUrl": "karachan.org"})
        self.assertIn(("karachan.org", "regulamin", "accepted"), net.site_cookies())
        self.assertTrue(any(c.name == "regulamin" and c.domain == "karachan.org" for c in net._cookies))

    def test_ascii_url(self):
        # lainchan's /λ/ board: urllib refuses non-ASCII addresses
        self.assertEqual(net.ascii_url("https://lainchan.org/λ/catalog.json"),
                         "https://lainchan.org/%CE%BB/catalog.json")
        self.assertEqual(net.ascii_url("https://a.test/x%20y/ç?q=é#p1"), "https://a.test/x%20y/%C3%A7?q=%C3%A9#p1")
        self.assertEqual(net.ascii_url("https://bücher.de/"), "https://xn--bcher-kva.de/")
        self.assertEqual(net.ascii_url("https://a.test/b?c=d"), "https://a.test/b?c=d")

    def test_rewrite(self):
        with mock.patch.dict(os.environ, {"BRIGHT_REWRITE": "https://a.test=http://127.0.0.1:9/a;https://b.test=x"}):
            self.assertEqual(net.rewrite("https://a.test/b/c.json"), "http://127.0.0.1:9/a/b/c.json")
            self.assertEqual(net.rewrite("https://b.test/"), "x/")
            self.assertEqual(net.rewrite("https://c.test/"), "https://c.test/")
        self.assertEqual(net.rewrite("https://a.test/"), "https://a.test/")

    def test_challenge_titles(self):
        for t in ("Just a moment...", "Um momento…", "Attention Required! | Cloudflare", "DDoS-Guard"):
            self.assertTrue(clearance.challenge_title(t), t)
        for t in ("/po/ - Papercraft & Origami", "", "Bright"):
            self.assertFalse(clearance.challenge_title(t), t)
        self.assertTrue(clearance.is_challenge("", '<div class="cf-chl-widget">'))
        self.assertFalse(clearance.is_challenge("", '{"threads": []}'))

    def test_block_page(self):
        from cfserver import BLOCKED
        self.assertTrue(net.looks_blocked(BLOCKED.encode()))
        self.assertFalse(net.looks_blocked(b"<title>Just a moment...</title> you have been blocked"))


class AppRequestTests(InLanguage, unittest.TestCase):
    """What the app's own requests (urllib) meet behind each kind of check."""
    LANGUAGE = "en"  # the checks below read the English texts, whatever the system language

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.server = Server(FX)
        cls.env = mock.patch.dict(os.environ, {"BRIGHT_REWRITE": cls.server.rewrite_spec({
            "https://autochan.test": "auto", "https://strictchan.test": "strict",
            "https://blockchan.test": "blocked", "https://powchan.test": "pow",
            "https://barechan.test": "bare"})})
        cls.env.start()

    @classmethod
    def tearDownClass(cls):
        cls.env.stop()
        cls.server.close()
        super().tearDownClass()

    def test_check_then_cookie(self):
        with self.assertRaises(net.GatewayRequired) as cm:
            net.get_json("https://autochan.test/boards.json")
        self.assertEqual(cm.exception.page, "https://autochan.test/")
        self.assertEqual(errors.describe(cm.exception), "The site asks for a browser check")
        # What the browser hands over after passing the check
        net.import_cookies([("127.0.0.1", "/", "cf_auto", str(self.server.epoch), False, None)])
        data = net.get_json("https://autochan.test/boards.json")
        self.assertIn("boards", data)
        self.server.expire()
        with self.assertRaises(net.GatewayRequired):
            net.get_json("https://autochan.test/boards.json")

    def test_strict_site_refuses_the_app(self):
        net.import_cookies([("127.0.0.1", "/", "cf_strict", str(self.server.epoch), False, None)])
        with self.assertRaises(net.GatewayRequired):
            net.get_json("https://strictchan.test/boards.json")

    def test_blocked(self):
        with self.assertRaises(net.Blocked) as cm:
            net.get_json("https://blockchan.test/boards.json")
        self.assertEqual(errors.describe(cm.exception), "The site blocked this connection")

    def test_retry_after_without_page(self):
        with self.assertRaises(net.GatewayRequired):
            net.get_text("https://barechan.test/boards.js")

    def test_proof_of_work_then_disclaimer(self):
        with self.assertRaises(net.GatewayRequired) as cm:
            net.get_json("https://powchan.test/boards.json")
        self.assertEqual(cm.exception.status, 403)
        net.import_cookies([("127.0.0.1", "/", "cf_pow", str(self.server.epoch), False, None)])
        with self.assertRaises(net.GatewayRequired) as cm:      # redirected to "I agree"
            net.get_json("https://powchan.test/boards.json")
        self.assertEqual(cm.exception.status, 200)
        net.import_cookies([("127.0.0.1", "/", "pow_agree", str(self.server.epoch), False, None)])
        self.assertIn("boards", net.get_json("https://powchan.test/boards.json"))

    def test_browser_mode(self):
        calls = []

        def fetcher(url, headers, timeout):
            calls.append(url)
            return b'{"via": "browser"}'
        net.set_browser_fetcher(fetcher)
        try:
            net.use_browser_for("https://strictchan.test")
            self.assertEqual(net.get_json("https://strictchan.test/boards.json"), {"via": "browser"})
            self.assertEqual(calls, ["https://strictchan.test/boards.json"])
            net.use_browser_for("https://strictchan.test", False)
            self.assertFalse(net.uses_browser("https://strictchan.test"))
        finally:
            net.set_browser_fetcher(None)
            net.use_browser_for("https://strictchan.test", False)


class LearnedWaitTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        win = mock.Mock()
        win.storage = Storage(Path(self.tmp.name) / "b.db")
        self.cl = clearance.Clearance(win)

    def tearDown(self):
        net.set_browser_fetcher(None)
        self.cl.window.storage.db.close()
        self.tmp.cleanup()

    def job(self, took, user_input=False):
        j = clearance._Job("example.org", "https://example.org/", "Example")
        j.started -= took
        j.user_input = user_input
        return j

    def test_quick_check_learns_nothing(self):
        self.cl._learn(self.job(2.0), shown=False)
        self.assertIsNone(self.cl.known_wait("example.org"))

    def test_slow_check_is_remembered(self):
        self.cl._learn(self.job(7.0), shown=True)
        self.assertAlmostEqual(self.cl.known_wait("example.org"), 8.0, delta=0.2)
        self.cl._learn(self.job(5.0), shown=False)          # shorter: keep the longer wait
        self.assertAlmostEqual(self.cl.known_wait("example.org"), 8.0, delta=0.2)

    def test_too_slow_is_not_reasonable(self):
        self.cl._learn(self.job(20.0), shown=True)
        self.assertIsNone(self.cl.known_wait("example.org"))

    def test_user_input_resets(self):
        self.cl._learn(self.job(7.0), shown=True)
        self.cl._learn(self.job(9.0, user_input=True), shown=True)
        self.assertIsNone(self.cl.known_wait("example.org"))


if __name__ == "__main__":
    unittest.main()
