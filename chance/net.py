# SPDX-License-Identifier: GPL-3.0-or-later
"""HTTP for the app: blocking helpers run on a thread pool, results delivered
on the GTK main loop.

Only the standard library is used so the AppImage can rely on the system
Python. Set CHANCE_FIXTURES=/some/dir to answer requests from files instead of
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

USER_AGENT = (f"Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
              f"Chrome/131.0 Safari/537.36 ChanceGTK/{VERSION}")

_pool = ThreadPoolExecutor(max_workers=8, thread_name_prefix="net")
_cookies = http.cookiejar.CookieJar()
_opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(_cookies))
_lock = threading.Lock()


class HTTPError(Exception):
    def __init__(self, status: int, url: str, body: bytes = b""):
        super().__init__(f"HTTP {status} em {url}")
        self.status = status
        self.url = url
        self.body = body


def cache_dir() -> Path:
    base = os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache")
    d = Path(base) / "chance-gtk"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _fixture_path(url: str) -> Path | None:
    root = os.environ.get("CHANCE_FIXTURES")
    if not root:
        return None
    u = urllib.parse.urlsplit(url)
    path = u.path.lstrip("/") or "index"
    if u.query:
        path += "?" + u.query
    return Path(root) / u.netloc / path


def get_bytes(url: str, headers: dict | None = None, timeout: float = 30) -> bytes:
    fx = _fixture_path(url)
    if fx is not None:
        if fx.is_file():
            return fx.read_bytes()
        raise HTTPError(404, url)
    req = urllib.request.Request(url, headers={
        "User-Agent": USER_AGENT,
        "Accept-Encoding": "gzip, deflate",
        **(headers or {}),
    })
    try:
        with _opener.open(req, timeout=timeout) as resp:
            data = resp.read()
            enc = resp.headers.get("Content-Encoding", "")
    except urllib.error.HTTPError as e:
        raise HTTPError(e.code, url, e.read() if e.fp else b"") from None
    if enc == "gzip":
        data = gzip.decompress(data)
    elif enc == "deflate":
        data = zlib.decompress(data)
    return data


def get_json(url: str, **kw):
    return json.loads(get_bytes(url, **kw).decode("utf-8", "replace"))


def get_text(url: str, **kw) -> str:
    return get_bytes(url, **kw).decode("utf-8", "replace")


def download(url: str, dest: Path, headers: dict | None = None, progress=None,
             chunk: int = 256 * 1024) -> Path:
    """Stream url into dest (atomically). progress(done, total_or_0) is called
    from the worker thread."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(dest.name + f".{threading.get_ident()}.part")
    fx = _fixture_path(url)
    if fx is not None:
        if not fx.is_file():
            raise HTTPError(404, url)
        data = fx.read_bytes()
        tmp.write_bytes(data)
        if progress:
            progress(len(data), len(data))
        tmp.replace(dest)
        return dest
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, **(headers or {})})
    try:
        with _opener.open(req, timeout=60) as resp, open(tmp, "wb") as out:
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
            if error is not None:
                GLib.idle_add(lambda: (error(exc), False)[1])
            else:
                import traceback
                traceback.print_exception(exc)
            return
        if callback is not None:
            GLib.idle_add(lambda: (callback(res), False)[1])

    fut.add_done_callback(done)
    return fut
