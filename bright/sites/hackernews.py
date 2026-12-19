# SPDX-License-Identifier: GPL-3.0-or-later
"""Hacker News (lib/sites/hacker_news.dart).

Lists come from the Firebase API, a whole comment tree from Algolia in one
request. Read only: posting on HN needs an account and is left to the site."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit

from .. import net
from ..models import Attachment, AttachmentType, Board, Post, Thread
from .base import Site, from_epoch
from ..i18n import _

FIREBASE = "https://hacker-news.firebaseio.com/v0"
ALGOLIA = "https://hn.algolia.com/api/v1"

BOARDS = [
    ("top", _("Top")),
    ("new", _("New")),
    ("best", _("Best")),
    ("ask", "Ask HN"),
    ("show", "Show HN"),
    ("job", _("Jobs")),
]


def hn_html(text: str | None) -> str:
    """HN text uses bare <p> separators; turn them into closed paragraphs."""
    if not text:
        return ""
    parts = [p for p in text.split("<p>")]
    return "".join(f"<p>{p.replace('</p>', '')}</p>" for p in parts if p.strip())


class SiteHackerNews(Site):
    type = "hackernews"
    span_format = "hackernews"
    catalog_size = 30

    has_comment_tree = True

    def __init__(self, key, data):
        super().__init__(key, data)
        self.base_url = data.get("baseUrl", "news.ycombinator.com")

    @property
    def icon_url(self):
        return f"https://{self.base_url}/favicon.ico"

    def format_board(self, board):
        return dict(BOARDS).get(board, board)

    def web_url(self, board, thread_id=None, post_id=None):
        if thread_id is None:
            return f"https://{self.base_url}/" + ("" if board == "top" else board.replace("job", "jobs"))
        return f"https://{self.base_url}/item?id={post_id or thread_id}"

    def get_boards(self):
        return [Board(name=n, title=t) for n, t in BOARDS]

    # --- items -----------------------------------------------------------
    def _link(self, board, item_id, url, thread_id) -> list[Attachment]:
        if not url:
            return []
        host = urlsplit(url).netloc.removeprefix("www.")
        return [Attachment(board=board, id=str(item_id), type=AttachmentType.URL, url=url,
                           thumbnail_url="", filename=host, thread_id=thread_id)]

    def _op(self, board, d) -> Post:
        tid = int(d["id"])
        return Post(board=board, thread_id=tid, id=tid, name=d.get("by") or d.get("author") or "",
                    time=from_epoch(d.get("time") or d.get("created_at_i")),
                    text=hn_html(d.get("text")), span_format=self.span_format,
                    attachments=self._link(board, tid, d.get("url"), tid),
                    score=d.get("score", d.get("points")))

    def _thread_from_item(self, board, d) -> Thread:
        op = self._op(board, d)
        return Thread(board=board, id=op.id, time=op.time, posts=[op], title=self.unescape(d.get("title")),
                      reply_count=int(d.get("descendants") or 0), attachments=op.attachments)

    def get_catalog(self, board):
        ids = net.get_json(f"{FIREBASE}/{board}stories.json")[: self.catalog_size]

        def one(i):
            try:
                return net.get_json(f"{FIREBASE}/item/{i}.json")
            except Exception:  # noqa: BLE001
                return None
        with ThreadPoolExecutor(max_workers=8) as pool:
            items = list(pool.map(one, ids))
        return [self._thread_from_item(board, d) for d in items if d and not d.get("deleted") and not d.get("dead")]

    def get_thread(self, board, thread_id):
        # The catalog counts HN's "descendants"; use the same number here, or
        # the counters would show phantom unread posts (Chance a4ba7374).
        with ThreadPoolExecutor(max_workers=1) as pool:
            upstream = pool.submit(net.get_json, f"{FIREBASE}/item/{thread_id}.json")
            root = net.get_json(f"{ALGOLIA}/items/{thread_id}")
            try:
                descendants = (upstream.result() or {}).get("descendants")
            except Exception:  # noqa: BLE001
                descendants = None
        op = self._op(board, root)
        posts = [op]
        stack = [(c, 1, op.id) for c in reversed(root.get("children") or [])]
        while stack:
            c, depth, parent = stack.pop()
            if c.get("text") is None and not c.get("children"):
                continue        # deleted comment without replies
            p = Post(board=board, thread_id=op.id, id=int(c["id"]), name=c.get("author") or _("[deleted]"),
                     time=from_epoch(c.get("created_at_i")), text=hn_html(c.get("text") or "<i>" + _("[deleted]") + "</i>"),
                     span_format=self.span_format, parent_id=parent, depth=depth)
            posts.append(p)
            stack.extend((k, depth + 1, p.id) for k in reversed(c.get("children") or []))
        t = Thread(board=board, id=op.id, time=op.time, posts=posts, title=self.unescape(root.get("title")),
                   reply_count=int(descendants) if descendants is not None else len(posts) - 1,
                   attachments=op.attachments)
        return self.finish_thread(t)
