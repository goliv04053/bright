# SPDX-License-Identifier: GPL-3.0-or-later
"""A local stand-in for sites behind a browser check, for the clearance tests.

Paths start with the kind of check, then the address on examplechan, whose
files come from the fixtures folder (tests/make_fixtures.py):

- /auto/...    a check that passes by itself after 1.5 s (most Cloudflare checks)
- /click/...   a check that waits for a click on a button
- /strict/...  passes by itself, but only the browser may use the cookie: the
               app's own requests (urllib sends "Connection: close") are refused
- /blocked/... Cloudflare's "you have been blocked" page

The cookie of each check holds the current epoch; raising the epoch (expire())
makes every browser ask again.
"""
from __future__ import annotations

import http.server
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

BLOCKED = """<!DOCTYPE html><html><head><title>Attention Required! | Cloudflare</title></head><body>
<h1>Sorry, you have been blocked</h1><p>The action you just performed triggered the security solution.</p>
<a href="https://www.cloudflare.com/5xx-error-landing">Cloudflare</a></body></html>"""


class Server:
    def __init__(self, fixtures: str, base: str = "boards.example.test"):
        self.root = Path(fixtures) / base
        self.epoch = 1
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
                if not has:
                    extra = (CLICK if kind == "click" else AUTO_JS).format(name=name, value=server.epoch)
                    return self._send(403, CHALLENGE.format(extra=extra).encode(), "text/html")
                path = server.root / rest.split("?")[0]
                if path.is_dir():
                    path = path / "index"
                if not path.is_file():
                    return self._send(404, b"not found", "text/plain")
                ctype = "application/json" if path.suffix == ".json" else "application/octet-stream"
                self._send(200, path.read_bytes(), ctype)

            def _send(self, code, body, ctype):
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                if code == 403:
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
