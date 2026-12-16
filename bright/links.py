# SPDX-License-Identifier: GPL-3.0-or-later
"""Turn a pasted web address into a board or thread of a configured site
(Ctrl+L). The patterns come from each site's own web_url(), so every site
type is covered without a separate URL parser per engine."""
from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import urlsplit

_BOARD = "chanceboardx"
_THREAD = 987654321
_POST = 987654777


@dataclass
class Target:
    site: object
    board: str | None
    thread_id: int | None = None
    post_id: int | None = None


def _norm(url: str) -> str:
    url = url.strip()
    if "://" not in url:
        url = "https://" + url
    parts = urlsplit(url)
    host = parts.netloc.lower()
    return f"{host}{parts.path}" + (f"?{parts.query}" if parts.query else "") + \
        (f"#{parts.fragment}" if parts.fragment else "")


def _host_variants(host: str) -> set[str]:
    h = host.lower()
    out = {h}
    for pre in ("www.", "old.", "new.", "boards."):
        if h.startswith(pre):
            out.add(h[len(pre):])
        else:
            out.add(pre + h)
    return out


def _codec(site):
    """(encode, decode, digits-pattern) for thread ids in this site's URLs."""
    if site.type == "reddit":
        from .sites.reddit import from_reddit_id, to_reddit_id
        return to_reddit_id, from_reddit_id, r"[0-9a-z]+"
    return str, int, r"\d+"


def _pattern(site, template: str, has_board: bool, has_thread: bool, has_post: bool):
    enc, _dec, digits = _codec(site)
    t = _norm(template)
    host, _, rest = t.partition("/")
    rest = "/" + rest
    rx = re.escape(rest)
    if has_board:
        rx = rx.replace(re.escape(_BOARD), r"(?P<board>[^/?#]+)", 1)
    if has_thread:
        rx = rx.replace(re.escape(enc(_THREAD)), rf"(?P<thread>{digits})", 1)
    if has_post:
        rx = rx.replace(re.escape(enc(_POST)), rf"(?P<post>{digits})", 1)
    # a trailing slash, an extra path piece (Reddit's title slug, a catalog
    # page), a query or an anchor that the template doesn't have are all fine
    rx = rx[:-1] if rx.endswith("/") else rx
    rx = "^" + rx + r"(?:/[^?#]*)?(?:[?#].*)?$"
    return host, re.compile(rx, re.IGNORECASE)


def _templates(site):
    out = []
    for args, flags in (((_BOARD, _THREAD, _POST), (True, True, True)),
                        ((_BOARD, _THREAD), (True, True, False)),
                        ((_BOARD,), (True, False, False))):
        try:
            url = site.web_url(*args)
        except Exception:
            continue
        enc = _codec(site)[0]
        has_board = _BOARD in url
        has_thread = flags[1] and enc(_THREAD) in url
        has_post = flags[2] and enc(_POST) in url
        if flags[1] and not has_thread:
            # the address names only the post (forums, Hacker News): no way to know the thread
            if not (flags[2] and has_post):
                continue
        out.append((url, has_board, has_thread, has_post))
    return out


def resolve(url: str, sites) -> Target | None:
    """Find the site, board and thread that `url` points to, or None."""
    n = _norm(url)
    host, _, path = n.partition("/")
    path = "/" + path
    for site in sites:
        for template, has_board, has_thread, has_post in _templates(site):
            t_host, rx = _pattern(site, template, has_board, has_thread, has_post)
            if host not in _host_variants(t_host):
                continue
            m = rx.match(path)
            if not m:
                continue
            _enc, dec, _d = _codec(site)
            g = m.groupdict()
            board = g.get("board")
            thread = dec(g["thread"]) if g.get("thread") else None
            post = dec(g["post"]) if g.get("post") else None
            if thread is None and post is not None:
                if site.type == "hackernews":
                    thread = post          # an item: open it as its own thread
                    post = None
                else:
                    continue
            if board is None and thread is not None:
                board = "top" if site.type == "hackernews" else None
                if board is None:
                    continue
            if board is None:
                continue
            return Target(site, board, thread, post)
    return None
