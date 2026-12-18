# SPDX-License-Identifier: GPL-3.0-or-later
"""Reddit (lib/sites/reddit.dart), through the public .json listings.

Subreddits are boards, posts are threads and the comment tree is flattened
in reading order with depth/parent kept for indentation. Read only."""
from __future__ import annotations

from html import unescape
from urllib.parse import urlencode, urlsplit

from .. import net
from ..models import Attachment, AttachmentType, Board, Post, Thread
from .base import Site, from_epoch

_B36 = "0123456789abcdefghijklmnopqrstuvwxyz"


def from_reddit_id(s: str) -> int:
    return int(s.split("_")[-1], 36)


def to_reddit_id(n: int) -> str:
    out = ""
    while True:
        n, r = divmod(n, 36)
        out = _B36[r] + out
        if n == 0:
            return out


def _html(s: str | None) -> str:
    if not s:
        return ""
    if s.lstrip().startswith("&lt;"):
        s = unescape(s)
    return s.replace("<!-- SC_OFF -->", "").replace("<!-- SC_ON -->", "")


class SiteReddit(Site):
    type = "reddit"
    span_format = "reddit"

    has_comment_tree = True

    def __init__(self, key, data):
        super().__init__(key, data)
        self.base_url = data.get("baseUrl", "www.reddit.com")

    @property
    def icon_url(self):
        return f"https://{self.base_url}/favicon.ico"

    def format_board(self, board):
        return f"r/{board}"

    def web_url(self, board, thread_id=None, post_id=None):
        if thread_id is None:
            return f"https://{self.base_url}/r/{board}/"
        url = f"https://{self.base_url}/r/{board}/comments/{to_reddit_id(thread_id)}/"
        if post_id and post_id != thread_id:
            url += f"_/{to_reddit_id(post_id)}/"
        return url

    def _get(self, path):
        sep = "&" if "?" in path else "?"
        return net.get_json(f"https://{self.base_url}{path}{sep}raw_json=1")

    # --- boards ------------------------------------------------------------
    def get_boards(self):
        data = self._get("/subreddits/popular.json?limit=100")
        return [self._board(c["data"]) for c in data["data"]["children"]]

    @staticmethod
    def _board(d):
        return Board(name=d["display_name"], title=d.get("title") or "", is_worksafe=not d.get("over18"),
                     description=d.get("public_description") or "")

    allows_any_board = True

    def search_boards(self, query):
        data = self._get("/subreddits/search.json?" + urlencode({"q": query, "limit": 25,
                                                                 "typeahead_active": "true"}))
        return [self._board(c["data"]) for c in data["data"]["children"]]

    # --- media -------------------------------------------------------------
    def _media(self, board, d, tid) -> list[Attachment]:
        out: list[Attachment] = []
        thumb = ""
        try:
            thumb = unescape(d["preview"]["images"][0]["resolutions"][-1]["url"])
        except (KeyError, IndexError, TypeError):
            t = d.get("thumbnail") or ""
            thumb = t if t.startswith("http") else ""

        def add(kind, url, th, w=None, h=None, aid=None, ext=""):
            out.append(Attachment(board=board, id=aid or d["id"], type=kind, url=unescape(url),
                                  thumbnail_url=unescape(th or ""), width=w, height=h, ext=ext,
                                  filename=(aid or d["id"]) + ext, thread_id=tid))

        meta = d.get("media_metadata") or {}
        if d.get("is_gallery") and d.get("gallery_data"):
            for item in d["gallery_data"].get("items") or []:
                m = meta.get(item.get("media_id")) or {}
                if m.get("status") != "valid":
                    continue
                src = m.get("s") or {}
                url = src.get("u") or src.get("gif") or src.get("mp4")
                if not url:
                    continue
                previews = m.get("p") or []
                th = previews[min(2, len(previews) - 1)]["u"] if previews else url
                kind = AttachmentType.MP4 if src.get("mp4") and not src.get("u") else AttachmentType.IMAGE
                ext = "." + (m.get("m") or "image/jpg").split("/")[-1]
                add(kind, url, th, src.get("x"), src.get("y"), item["media_id"], ext)
            return out
        video = ((d.get("secure_media") or d.get("media") or {}).get("reddit_video")
                 or ((d.get("preview") or {}).get("reddit_video_preview")))
        if video and video.get("fallback_url"):
            add(AttachmentType.MP4, video["fallback_url"].split("?")[0], thumb,
                video.get("width"), video.get("height"), ext=".mp4")
            return out
        url = d.get("url_overridden_by_dest") or ("" if d.get("is_self") else d.get("url") or "")
        if not url:
            return out
        path = urlsplit(url).path.lower()
        if d.get("post_hint") == "image" or path.endswith((".jpg", ".jpeg", ".png", ".gif", ".webp")):
            ext = "." + path.rsplit(".", 1)[-1] if "." in path else ".jpg"
            add(AttachmentType.IMAGE, url, thumb or url, ext=ext)
        elif path.endswith(".gifv"):
            add(AttachmentType.MP4, url[:-5] + ".mp4", thumb, ext=".mp4")
        else:
            add(AttachmentType.URL, url, thumb)
            out[-1].filename = urlsplit(url).netloc.removeprefix("www.")
        return out

    # --- threads -------------------------------------------------------------
    def _make_thread(self, board, d) -> Thread:
        tid = from_reddit_id(d["id"])
        board = d.get("subreddit") or board
        atts = self._media(board, d, tid)
        op = Post(board=board, thread_id=tid, id=tid, name=d.get("author") or "",
                  time=from_epoch(d.get("created_utc")), text=_html(d.get("selftext_html")),
                  span_format=self.span_format, attachments=atts, score=d.get("score"))
        return Thread(board=board, id=tid, time=op.time, posts=[op], title=d.get("title"),
                      reply_count=int(d.get("num_comments") or 0), image_count=len(atts),
                      is_sticky=bool(d.get("stickied")), is_locked=bool(d.get("locked")),
                      attachments=atts)

    def get_catalog(self, board):
        data = self._get(f"/r/{board}/hot.json?limit=100")
        children = data["data"]["children"]
        return [self._make_thread(board, c["data"]) for c in children if c.get("kind") == "t3"]

    def get_thread(self, board, thread_id):
        data = self._get(f"/r/{board}/comments/{to_reddit_id(thread_id)}.json")
        t = self._make_thread(board, data[0]["data"]["children"][0]["data"])
        stack = [(c, 1) for c in reversed(data[1]["data"]["children"])]
        while stack:
            c, depth = stack.pop()
            if c.get("kind") != "t1":
                continue        # "more" stubs need /api/morechildren
            d = c["data"]
            pid = from_reddit_id(d["id"])
            t.posts.append(Post(board=t.board, thread_id=t.id, id=pid, name=d.get("author") or "",
                                time=from_epoch(d.get("created_utc")), text=_html(d.get("body_html")),
                                span_format=self.span_format, score=d.get("score"),
                                parent_id=from_reddit_id(d["parent_id"]) if d.get("parent_id") else t.id,
                                depth=depth))
            replies = d.get("replies")
            if isinstance(replies, dict):
                stack.extend((k, depth + 1) for k in reversed(replies["data"]["children"]))
        return self.finish_thread(t)
