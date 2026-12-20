# SPDX-License-Identifier: GPL-3.0-or-later
"""HTTP for the app: blocking helpers run on a thread pool, results delivered
on the GTK main loop.

Only the standard library is used so the AppImage can rely on the system
Python. Set BRIGHT_FIXTURES=/some/dir to answer requests from files instead of
the network (used by the tests and for screenshots): the URL
``https://host/a/b.json`` is read from ``DIR/host/a/b.json``.
"""
from __future__ import annotations

import gzip
import hashlib
import http.cookiejar
import json
import os
import threading
import urllib.error
import urllib.parse
import urllib.request
import zlib
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path

from . import VERSION
from .i18n import _

USER_AGENT = (f"Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
              f"Chrome/131.0 Safari/537.36 Bright/{VERSION}")

_pool = ThreadPoolExecutor(max_workers=8, thread_name_prefix="net")
_cookies = http.cookiejar.CookieJar()


class _CookieProcessor(urllib.request.HTTPCookieProcessor):
    """Like urllib's, but a Cookie header a site sets itself (karachan's
    "regulamin=accepted", vichan settings) is sent together with the jar's
    cookies. urllib's own drops the jar then, and with it cf_clearance."""

    def http_request(self, request):
        own = request.get_header("Cookie")
        if own:
            request.remove_header("Cookie")
        request = super().http_request(request)
        if own:
            jar = request.get_header("Cookie")
            request.remove_header("Cookie")
            request.add_unredirected_header("Cookie", f"{own}; {jar}" if jar else own)
        return request

    https_request = http_request


_opener = urllib.request.build_opener(_CookieProcessor(_cookies))
_lock = threading.Lock()


class HTTPError(Exception):
    def __init__(self, status: int, url: str, body: bytes = b""):
        super().__init__(f"HTTP {status} at {url}")
        self.status = status
        self.url = url
        self.body = body


class GatewayRequired(HTTPError):
    """The site answered with a browser check (Cloudflare, DDoS-Guard, 8chan's
    POWBlock, a disclaimer page…). The UI opens the page in the in-app browser
    and copies its cookies back with import_cookies()."""

    def __init__(self, url: str, status: int = 403, body: bytes = b""):
        super().__init__(status, url, body)
        u = urllib.parse.urlsplit(url)
        self.page = f"{u.scheme}://{u.netloc}/"

    def __str__(self):
        return _("The site asks for a browser check")


class Blocked(HTTPError):
    """The site's firewall blocked this connection ("You have been blocked").
    Passing a check does not help, so nothing is retried."""

    def __str__(self):
        return _("The site blocked this connection")


BLOCK_MARKERS = (b"you have been blocked", b"the action you just performed triggered the security solution",
                 b"cloudflare.com/5xx-error-landing")


def looks_blocked(body: bytes) -> bool:
    """Cloudflare's block page (Chance's _bodyMatchesBlock): all three markers."""
    low = body[:60000].lower()
    return all(m in low for m in BLOCK_MARKERS)


GATEWAY_MARKERS = (b"cf-chl", b"challenge-platform", b"Just a moment", b"cf_chl_opt", b"DDoS-Guard",
                   b"POWBlock", b"Checking\xe2\x80\xa6", b"ddos-guard", b"/.static/pages/disclaimer.html")


def looks_like_gateway(body: bytes) -> bool:
    head = body[:20000]
    return any(m in head for m in GATEWAY_MARKERS)


def is_challenge_header(headers) -> bool:
    """Cloudflare marks its checks with "cf-mitigated: challenge", even when
    the page itself is compressed or has none of the markers above."""
    return (headers.get("cf-mitigated") or "").lower() == "challenge"


DISCLAIMER_PATH = "/.static/pages/disclaimer.html"   # 8chan's "I agree" page


def is_disclaimer(url: str) -> bool:
    return urllib.parse.urlsplit(url).path.endswith(DISCLAIMER_PATH)


def is_fake_media(url: str, headers) -> bool:
    """8chan answers a picture with a stand-in image (and no error) once its
    POWBlock pass runs out (Chance's Site8ChanPoWBlockFakePngInterceptor)."""
    return (urllib.parse.urlsplit(url).path.startswith("/.media/")
            and headers.get("Age") == "0" and headers.get("Expires") == "0"
            and "no-cache" in (headers.get("Cache-Control") or ""))


def origin(url: str) -> str:
    u = urllib.parse.urlsplit(url)
    return f"{u.scheme}://{u.netloc}"


def host_key(url: str) -> str:
    """The site's main domain (a.4cdn.org -> 4cdn.org): browser checks are
    passed once for all its hosts, like Chance's per-domain lock."""
    host = urllib.parse.urlsplit(url).hostname or url
    parts = host.split(".")
    if len(parts) <= 2 or host.replace(".", "").isdigit():
        return host
    return ".".join(parts[-2:])


def rewrite(url: str) -> str:
    """Tests: BRIGHT_REWRITE="https://a.test=http://127.0.0.1:8000;..." sends
    those addresses to a local server (and past BRIGHT_FIXTURES)."""
    spec = os.environ.get("BRIGHT_REWRITE")
    if spec:
        for pair in spec.split(";"):
            src, _sep, dst = pair.partition("=")
            if src and url.startswith(src):
                return dst + url[len(src):]
    return url


def ascii_url(url: str) -> str:
    """The address as HTTP wants it: non-ASCII characters percent-encoded
    (lainchan's /λ/ board) and the host in IDNA. Already-encoded parts stay."""
    try:
        url.encode("ascii")
        return url
    except UnicodeEncodeError:
        pass
    u = urllib.parse.urlsplit(url)
    host = u.hostname or ""
    try:
        host = host.encode("idna").decode("ascii")
    except UnicodeError:
        pass
    netloc = host + (f":{u.port}" if u.port else "")
    if u.username:
        netloc = u.username + (f":{u.password}" if u.password else "") + "@" + netloc
    safe = "/%:@!$&'()*+,;=~-._"
    return urllib.parse.urlunsplit((u.scheme, netloc, urllib.parse.quote(u.path, safe=safe),
                                    urllib.parse.quote(u.query, safe=safe + "?"),
                                    urllib.parse.quote(u.fragment, safe=safe + "?")))


# Origins whose requests go through the in-app browser after its check, for
# sites that only accept the browser itself (Chance's "cloudflare" requests).
# The UI sets the fetcher; it is called from worker threads and blocks.
_browser_origins: set[str] = set()
_browser_fetcher = None


def set_browser_fetcher(fn) -> None:
    global _browser_fetcher
    _browser_fetcher = fn


# Pages whose answer only exists after their own scripts ran (4chan's captcha
# with Spur's Monocle script): the UI loads them in a hidden browser view and
# hands back what the page posts with postMessage. Called from worker threads.
_page_runner = None


def set_page_runner(fn) -> None:
    global _page_runner
    _page_runner = fn


def can_run_pages() -> bool:
    return _page_runner is not None


def page_message(url: str, key: str, referer: str | None = None, timeout: float = 45):
    """The first message the page at url posts whose data has `key` (decoded
    JSON). Raises TimeoutError if none comes."""
    if _page_runner is None:
        raise RuntimeError("no browser to run the page in")
    return _page_runner(url, key, referer, timeout)


def use_browser_for(origin_: str, on: bool = True) -> None:
    (_browser_origins.add if on else _browser_origins.discard)(origin_)


def uses_browser(origin_: str) -> bool:
    return _browser_fetcher is not None and origin_ in _browser_origins


def cookie_value(host: str, name: str) -> str | None:
    for c in _cookies:
        if c.name == name and (c.domain.lstrip(".") == host or host.endswith(c.domain)):
            return c.value
    return None


def import_cookies(cookies) -> None:
    """cookies: iterable of (domain, path, name, value, secure, expires_or_None)."""
    import http.cookiejar as cj
    for domain, path, name, value, secure, expires in cookies:
        _cookies.set_cookie(cj.Cookie(
            0, name, value, None, False, domain, True, domain.startswith("."), path or "/", True,
            bool(secure), expires, expires is None, None, None, {}))


_site_cookies: list[tuple[str, str, str]] = []
_site_cookie_hooks: list = []


def add_site_cookie(host: str, name: str, value: str) -> None:
    """A cookie a site needs on every visit (karachan's "rules accepted").
    It goes in the app's jar and in the built-in browser, so the check
    window and browser-mode requests carry it too."""
    entry = (host, name, value)
    if entry in _site_cookies:
        return
    _site_cookies.append(entry)
    import_cookies([(host, "/", name, value, False, None)])
    for hook in _site_cookie_hooks:
        hook(*entry)


def site_cookies() -> list[tuple[str, str, str]]:
    return list(_site_cookies)


def media_cache_size() -> int:
    total = 0
    for p in (cache_dir() / "media").rglob("*"):
        try:
            if p.is_file():
                total += p.stat().st_size
        except OSError:
            pass
    return total


def clear_media_cache() -> None:
    import shutil
    shutil.rmtree(cache_dir() / "media", ignore_errors=True)


def cache_dir() -> Path:
    base = os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache")
    d = Path(base) / "bright"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _fixture_path(url: str) -> Path | None:
    root = os.environ.get("BRIGHT_FIXTURES")
    if not root:
        return None
    u = urllib.parse.urlsplit(url)
    path = u.path.lstrip("/") or "index"
    if u.query:
        path += "?" + u.query
    return Path(root) / u.netloc / path


def get_bytes(url: str, headers: dict | None = None, timeout: float = 30) -> bytes:
    return fetch(url, headers, timeout)[0]


def fetch(url: str, headers: dict | None = None, timeout: float = 30) -> tuple[bytes, str]:
    """GET following redirects; returns (body, final_url)."""
    real = rewrite(url)
    fx = _fixture_path(url) if real == url else None
    if fx is not None:
        loc = fx.with_name(fx.name + ".location")
        if loc.is_file():                      # tests: emulate a redirect
            return fetch(loc.read_text().strip(), headers, timeout)
        if fx.is_dir():
            fx = fx / "index"
        if fx.is_file():
            return fx.read_bytes(), url
        raise HTTPError(404, url)
    if uses_browser(origin(url)):
        return _browser_fetcher(url, headers or {}, timeout), url
    req = urllib.request.Request(ascii_url(real), headers={
        "User-Agent": USER_AGENT,
        "Accept-Encoding": "gzip, deflate",
        **(headers or {}),
    })
    try:
        with _opener.open(req, timeout=timeout) as resp:
            data = resp.read()
            enc = resp.headers.get("Content-Encoding", "")
            real_final = resp.geturl()
            final = real_final if real == url else url
    except urllib.error.HTTPError as e:
        body = e.read() if e.fp else b""
        if e.headers.get("Content-Encoding") == "gzip":
            try:
                body = gzip.decompress(body)
            except OSError:
                pass
        if e.code in (403, 503) and looks_blocked(body):
            raise Blocked(e.code, url, body) from None
        if e.code in (403, 429, 503) and (looks_like_gateway(body) or is_challenge_header(e.headers)
                                           or e.headers.get("Retry-After")
                                           and (e.code == 403 or b"<html" in body[:2000].lower())):
            # 8chan's POWBlock answers 403 + Retry-After, often with no page at all
            raise GatewayRequired(url, e.code, body) from None
        raise HTTPError(e.code, url, body) from None
    if enc == "gzip":
        data = gzip.decompress(data)
    elif enc == "deflate":
        data = zlib.decompress(data)
    if is_disclaimer(real_final):
        raise GatewayRequired(url, 200, data)
    return data, final


def get_json(url: str, **kw):
    data = get_bytes(url, **kw)
    try:
        return json.loads(data.decode("utf-8", "replace"))
    except ValueError:
        if data.lstrip()[:1] == b"<" and looks_like_gateway(data):
            raise GatewayRequired(url, 200, data) from None
        raise


def get_text(url: str, **kw) -> str:
    return get_bytes(url, **kw).decode("utf-8", "replace")


def download(url: str, dest: Path, headers: dict | None = None, progress=None,
             chunk: int = 256 * 1024) -> Path:
    """Stream url into dest (atomically). progress(done, total_or_0) is called
    from the worker thread."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(dest.name + f".{threading.get_ident()}.part")
    real = rewrite(url)
    fx = _fixture_path(url) if real == url else None
    if fx is not None:
        if not fx.is_file():
            raise HTTPError(404, url)
        data = fx.read_bytes()
        tmp.write_bytes(data)
        if progress:
            progress(len(data), len(data))
        tmp.replace(dest)
        return dest
    if uses_browser(origin(url)):   # pictures of a browser-only site come through the browser too
        data = _browser_fetcher(url, headers or {}, 60)
        tmp.write_bytes(data)
        if progress:
            progress(len(data), len(data))
        tmp.replace(dest)
        return dest
    req = urllib.request.Request(ascii_url(real), headers={"User-Agent": USER_AGENT, **(headers or {})})
    try:
        with _opener.open(req, timeout=60) as resp, open(tmp, "wb") as out:
            if is_fake_media(url, resp.headers):
                raise GatewayRequired(url, resp.status)
            total = int(resp.headers.get("Content-Length") or 0)
            done = 0
            while True:
                block = resp.read(chunk)
                if not block:
                    break
                out.write(block)
                done += len(block)
                if progress:
                    progress(done, total)
    except urllib.error.HTTPError as e:
        tmp.unlink(missing_ok=True)
        if e.code == 403 and (e.headers.get("Retry-After") or is_challenge_header(e.headers)):
            raise GatewayRequired(url, e.code) from None
        raise HTTPError(e.code, url) from None
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise
    tmp.replace(dest)
    return dest


def cached_bytes(url: str, headers: dict | None = None, progress=None) -> bytes:
    """Fetch with an on-disk cache (for media, which never changes)."""
    path = cached_path(url)
    if not path.is_file():
        download(url, path, headers=headers, progress=progress)
    return path.read_bytes()


def cached_path(url: str) -> Path:
    key = hashlib.sha1(url.encode()).hexdigest()
    return cache_dir() / "media" / key[:2] / key


_offline = False
_offline_listeners = []


def on_offline_changed(cb):
    """cb(offline: bool) on the GTK main loop whenever requests start failing
    because the network is down, or work again."""
    _offline_listeners.append(cb)


def _set_offline(value: bool):
    global _offline
    if value == _offline:
        return
    _offline = value
    for cb in list(_offline_listeners):
        cb(value)


def submit(fn, *args, callback=None, error=None, **kw) -> Future:
    """Run fn(*args, **kw) on the pool; call callback(result) or error(exc)
    on the GTK main loop."""
    from gi.repository import GLib

    fut = _pool.submit(fn, *args, **kw)

    def done(f: Future):
        try:
            res = f.result()
        except BaseException as e:  # noqa: BLE001 - report everything to the UI
            exc = e
            from .errors import is_offline
            if is_offline(exc):
                GLib.idle_add(lambda: (_set_offline(True), False)[1])
            if error is not None:
                GLib.idle_add(lambda: (error(exc), False)[1])
            else:
                import traceback
                traceback.print_exception(exc)
            return
        if _offline:
            GLib.idle_add(lambda: (_set_offline(False), False)[1])
        if callback is not None:
            GLib.idle_add(lambda: (callback(res), False)[1])

    fut.add_done_callback(done)
    return fut


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **kw):
        return None


def no_redirect_opener():
    """Same cookie jar, but 30x answers come back as they are (to catch Set-Cookie)."""
    handlers = [h for h in _opener.handlers if isinstance(h, urllib.request.HTTPCookieProcessor)]
    return urllib.request.build_opener(*handlers, _NoRedirect())
