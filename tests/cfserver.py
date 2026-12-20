# SPDX-License-Identifier: GPL-3.0-or-later
"""A local stand-in for sites behind a browser check, for the clearance tests.

Paths start with the kind of check, then the address on examplechan, whose
files come from the fixtures folder (tests/make_fixtures.py):

- /auto/...    a check that passes by itself after 1.5 s (most Cloudflare checks)
- /click/...   a check that waits for a click on a button
- /strict/...  passes by itself, but only the browser may use the cookie: the
               app's own requests (urllib sends "Connection: close") are refused
- /blocked/... Cloudflare's "you have been blocked" page
- /pow/...     8chan's POWBlock: a proof of work that takes 7 s (longer than the
               usual wait) on the home page; other addresses answer 403 +
               Retry-After with no page. Then an "I agree"
               page at /.static/pages/disclaimer.html
- /bare/...    403 + Retry-After and no page at all

The cookie of each check holds the current epoch; raising the epoch (expire())
makes every browser ask again.
"""
from __future__ import annotations

import http.server
import os
import threading
from http.cookies import SimpleCookie
from pathlib import Path

CHALLENGE = """<!DOCTYPE html><html><head><title>Just a moment...</title></head>
<body><div id="cf-chl-widget">Checking your browser</div>{extra}</body></html>"""

AUTO_JS = """<script>setTimeout(function() {{
  document.cookie = "{name}={value}; path=/";
  location.reload();
}}, 1500);</script>"""

CLICK = """<p>Confirm you are human.</p><button id="human" onclick="document.cookie='{name}={value}; path=/';
location.reload();">I am human</button>"""

POW = """<!DOCTYPE html><html><head><title>POWBlock Check…</title></head><body>
<h1>Just a moment...</h1><div id="progressFill"></div><p>POWBlock</p>
<script>setTimeout(function() {{
  document.cookie = "{name}={value}; path=/";
  location.reload();
}}, 7000);</script></body></html>"""

DISCLAIMER = """<!DOCTYPE html><html><head><title>8chan</title></head><body>
<h1><a id="agree" href="#" onclick="document.cookie='pow_agree={value}; path=/';
location.href = location.href.replace(/\\.static.*/, ''); return false;">I agree</a></h1></body></html>"""

BLOCKED = """<!DOCTYPE html><html><head><title>Attention Required! | Cloudflare</title></head><body>
<h1>Sorry, you have been blocked</h1><p>The action you just performed triggered the security solution.</p>
<a href="https://www.cloudflare.com/5xx-error-landing">Cloudflare</a></body></html>"""


class Server:
    def __init__(self, fixtures: str, base: str = "boards.example.test"):
        self.root = Path(fixtures) / base
        self.epoch = 1
        self.pow_page = True    # /pow/ refusals carry the check page (not shown by a browser)
        self.log: list[tuple[str, str, bool]] = []      # (kind, path, passed)
        server = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                kind, _sep, rest = self.path.lstrip("/").partition("/")
                name = f"cf_{kind}"
                jar = SimpleCookie(self.headers.get("Cookie", ""))
                has = name in jar and jar[name].value == str(server.epoch)
                if kind == "strict" and self.headers.get("Connection", "").lower() == "close":
                    has = False
                server.log.append((kind, rest, has))
                if kind == "blocked":
                    return self._send(403, BLOCKED.encode(), "text/html")
                if kind == "bare":
                    return self._send(403, b"", "text/plain", {"Retry-After": "1"})
                if kind == "pow":
                    if not has:       # like 8chan: the check page at the top; elsewhere a refusal
                        body = POW.format(name=name, value=server.epoch).encode()  # that a browser
                        if rest == "":                                            # does not show
                            return self._send(403, body, "text/html", {"Retry-After": "1"})
                        return self._send(403, body if server.pow_page else b"", "application/octet-stream",
                                          {"Retry-After": "1"})
                    if rest.startswith(".static/pages/disclaimer.html"):
                        return self._send(200, DISCLAIMER.format(value=server.epoch).encode(), "text/html")
                    if not ("pow_agree" in jar and jar["pow_agree"].value == str(server.epoch)):
                        return self._send(302, b"", "text/html",
                                          {"Location": "/pow/.static/pages/disclaimer.html"})
                    if rest == "":
                        return self._send(200, b"<html><head><title>8chan</title></head><body>Home</body></html>",
                                          "text/html")
                if not has:
                    extra = (CLICK if kind == "click" else AUTO_JS).format(name=name, value=server.epoch)
                    return self._send(403, CHALLENGE.format(extra=extra).encode(), "text/html")
                # Only files under the fixtures folder: no "../" out of it.
                root = os.path.realpath(server.root)
                path = os.path.realpath(os.path.join(root, rest.split("?")[0]))
                if path != root and not path.startswith(root + os.sep):
                    return self._send(404, b"not found", "text/plain")
                path = Path(path)
                if path.is_dir():
                    path = path / "index"
                if not path.is_file():
                    return self._send(404, b"not found", "text/plain")
                ctype = "application/json" if path.suffix == ".json" else "application/octet-stream"
                self._send(200, path.read_bytes(), ctype)

            def _send(self, code, body, ctype, headers=None):
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                for k, v in (headers or {}).items():
                    self.send_header(k, v)
                if code == 403 and not headers:
                    self.send_header("cf-mitigated", "challenge")
                self.end_headers()
                self.wfile.write(body)

        self.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def url(self, kind: str) -> str:
        return f"http://127.0.0.1:{self.port}/{kind}"

    def rewrite_spec(self, hosts: dict[str, str]) -> str:
        """{"https://autochan.test": "auto", ...} -> BRIGHT_REWRITE value."""
        return ";".join(f"{src}={self.url(kind)}" for src, kind in hosts.items())

    def expire(self):
        self.epoch += 1

    def close(self):
        self.httpd.shutdown()
