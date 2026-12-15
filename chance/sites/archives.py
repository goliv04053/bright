# SPDX-License-Identifier: GPL-3.0-or-later
"""Archives (lib/sites/foolfuuka.dart, fuuka.dart, ayase_quart.dart).

A site can list archives in its config ("archives"/"archives3"). They give a
copy of threads that died on the site and a post search."""
from __future__ import annotations

import re
import urllib.parse
from dataclasses import dataclass, field
from datetime import datetime
from html import unescape

from .. import net
from ..models import Attachment, AttachmentType, Board, Flag, Post, Thread
from ..spans import parse_html
from .base import Site, attachment_type, from_epoch


@dataclass
class SearchQuery:
    text: str = ""
    boards: list[str] = field(default_factory=list)
    subject: str = ""
    name: str = ""
    trip: str = ""
    md5: str = ""
    only_ops: bool = False
    with_media: bool | None = None       # True = only with media, False = only text
    oldest_first: bool = False


@dataclass
class SearchPage:
    results: list            # Post (reply) or Thread (OP) objects
    page: int
    max_page: int
    count: int
    archive: "Archive"


def _int(x):
    if isinstance(x, (int, float)):
        return int(x)
    try:
        return int(x)
    except (TypeError, ValueError):
        return None


class Archive(Site):
    """Read-only site that also answers searches."""
    type = "archive"
    is_archive = True

    def __init__(self, data: dict):
        super().__init__(data.get("name", data.get("baseUrl", "")), data)
        self.base_url = data["baseUrl"]
        cfg = data.get("boards")
        self._boards = [Board(name=b["name"], title=b.get("title", ""), is_worksafe=bool(b.get("isWorksafe")))
                        for b in cfg] if cfg else None

    @property
    def icon_url(self):
        return f"https://{self.base_url}/favicon.ico"

    def boards(self) -> list[Board]:
        if self._boards is None:
            self._boards = self.get_boards()
        return self._boards

    def has_board(self, board: str) -> bool:
        try:
            return any(b.name == board for b in self.boards())
        except Exception:  # noqa: BLE001
            return False

    def search(self, query: SearchQuery, page: int = 1) -> SearchPage:
        raise NotImplementedError


class FoolFuukaArchive(Archive):
    type = "foolfuuka"
    span_format = "foolfuuka"

    def __init__(self, data):
        super().__init__(data)
        self.static_url = data.get("staticUrl") or self.base_url

    def web_url(self, board, thread_id=None, post_id=None):
        url = f"https://{self.base_url}/{board}/"
        if thread_id is not None:
            url += f"thread/{thread_id}/" + (f"#{post_id}" if post_id else "")
        return url

    def get_boards(self):
        data = net.get_json(f"https://{self.base_url}/_/api/chan/archives")
        return [Board(name=a["shortname"], title=a.get("name") or "", is_worksafe=not a.get("is_nsfw"))
                for a in (data.get("archives") or {}).values()]

    def _flag(self, d):
        code = d.get("poster_country")
        if code:
            name = d.get("poster_country_name") or {"XE": "England", "XS": "Scotland", "XW": "Wales"}.get(code, "?")
            return Flag(name, f"https://{self.static_url}/image/country/{code.lower()}.gif")
        if d.get("troll_country_name"):
            board = (d.get("board") or {}).get("shortname", "")
            return Flag(d["troll_country_name"],
                        f"https://{self.static_url}/image/flags/{board}/{d['troll_country_code'].lower()}.gif")
        return None

    def _attachment(self, d):
        m = d.get("media")
        if not isinstance(m, dict) or not m.get("media_orig"):
            return None
        link = m.get("media_link") or m.get("remote_media_link")
        if not link:
            return None
        if link.startswith("/"):
            link = f"https://{self.base_url}{link}"
        thumb = m.get("thumb_link") or ""
        if thumb.startswith("/"):
            thumb = f"https://{self.base_url}{thumb}"
        stem, _, ext = m["media_orig"].rpartition(".")
        kind = {"webm": AttachmentType.WEBM, "web": AttachmentType.WEBM, "mp4": AttachmentType.MP4}.get(
            ext, AttachmentType.IMAGE)
        return Attachment(board=(d.get("board") or {}).get("shortname", ""), id=stem, type=kind, ext="." + ext,
                          filename=unescape(m.get("media_filename") or ""), url=link, thumbnail_url=thumb,
                          md5=m.get("safe_media_hash") or "", width=_int(m.get("media_w")),
                          height=_int(m.get("media_h")), size_in_bytes=_int(m.get("media_size")),
                          spoiler=str(m.get("spoiler")) == "1", thread_id=_int(d.get("thread_num")))

    def _post(self, d) -> Post:
        a = self._attachment(d)
        return Post(
            board=(d.get("board") or {}).get("shortname", ""), id=_int(d["num"]), thread_id=_int(d["thread_num"]),
            time=from_epoch(d.get("timestamp")), name=d.get("name") or "", trip=d.get("trip"),
            text=d.get("comment_processed") or "", subject=unescape(d["title"]) if d.get("title") else None,
            attachments=[a] if a else [], poster_id=d.get("poster_hash"), capcode=None,
            email=d.get("email"), flag=self._flag(d), span_format=self.span_format)

    def _thread(self, tid, data) -> Thread:
        td = data[str(tid)]
        op = td["op"]
        rep = td.get("posts") or []
        if isinstance(rep, dict):
            rep = [v for k, v in rep.items() if str(k).isdigit()]
        posts = [self._post(op)] + [self._post(p) for p in rep]
        return Thread(board=posts[0].board, id=tid, time=posts[0].time, posts=posts,
                      title=unescape(op["title"]) if op.get("title") else None,
                      attachments=posts[0].attachments,
                      reply_count=_int(op.get("nreplies")) or len(posts) - 1,
                      image_count=sum(len(p.attachments) for p in posts[1:]),
                      is_sticky=op.get("sticky") == 1, is_locked=op.get("locked") == 1)

    def get_thread(self, board, thread_id):
        q = urllib.parse.urlencode({"board": board, "num": thread_id})
        data = net.get_json(f"https://{self.base_url}/_/api/chan/thread/?{q}")
        if isinstance(data, dict) and data.get("error"):
            raise net.HTTPError(404, self.web_url(board, thread_id), str(data["error"]).encode())
        t = self._thread(thread_id, data)
        t.archive_name = self.name
        return self.finish_thread(t)

    def get_catalog(self, board):
        q = urllib.parse.urlencode({"board": board, "page": 1})
        data = net.get_json(f"https://{self.base_url}/_/api/chan/index/?{q}")
        return [self._thread(int(k), data) for k, v in data.items() if isinstance(v, dict) and v.get("op")]

    _META = re.compile(r"(\d+(?:\.\d+)?)(B|KiB|MiB), (\d+)x(\d+)")

    def search(self, query, page=1):
        parts = {}
        if query.text:
            parts["text"] = query.text
        parts["page"] = str(page)
        if query.boards:
            parts["boards"] = ".".join(query.boards)
        if query.with_media is True:
            parts["filter"] = "text"
        elif query.with_media is False:
            parts["filter"] = "image"
        if query.only_ops:
            parts["type"] = "op"
        if query.md5:
            parts["image"] = query.md5
        if query.subject:
            parts["subject"] = query.subject
        if query.name:
            parts["username"] = query.name
        if query.trip:
            parts["tripcode"] = query.trip
        if query.oldest_first:
            parts["order"] = "asc"
        path = "/".join(f"{k}/{urllib.parse.quote(v, safe='')}" for k, v in parts.items())
        doc = parse_html(net.get_text(f"https://{self.base_url}/_/search/{path}/"))
        alert = doc.select_one(".alert")
        if alert is not None:
            raise RuntimeError(alert.inner_text().strip())
        small = doc.select_one("small")
        m = re.search(r"(\d+) results? found", small.inner_text() if small else "")
        count = int(m.group(1)) if m else 0
        results = []
        for el in doc.select(".post, article.post"):
            if "stub" in el.classes or not (el.attr("id") or "").isdigit():
                continue
            try:
                results.append(self._search_result(el))
            except Exception:  # noqa: BLE001 - skip odd posts
                continue
        return SearchPage(results, page, max(1, -(-count // 25)), count, self)

    def _search_result(self, el):
        board = el.attr("data-board")
        pid = int(el.attr("id"))
        parent = el.select_one(".post_controls a.parent")
        m = re.search(r"/thread/(\d+)", parent.attr("href") if parent else "")
        tid = int(m.group(1)) if m else pid
        atts = []
        img = el.select_one("img.post_image")
        fname = el.select_one(".post_file_filename")
        meta = el.select_one(".post_file_metadata")
        if img is not None and fname is not None and meta is not None:
            href = img.parent.attr("href")
            mm = self._META.search(meta.inner_text())
            server = href.rstrip("/").rsplit("/", 1)[-1]
            mult = {"b": 1, "kib": 1024, "mib": 1024 * 1024}.get(mm.group(2).lower(), 1) if mm else 1
            atts.append(Attachment(board=board, id=server.split(".")[0], type=attachment_type("." + server.rsplit(".", 1)[-1]),
                                   ext="." + server.rsplit(".", 1)[-1], filename=fname.inner_text().strip(),
                                   url=href, thumbnail_url=img.attr("src") or img.attr("data-src"),
                                   md5=img.attr("data-md5"), width=int(mm.group(3)) if mm else None,
                                   height=int(mm.group(4)) if mm else None,
                                   size_in_bytes=round(float(mm.group(1)) * mult) if mm else None,
                                   spoiler="is_spoiler_image" in img.classes, thread_id=tid))
        text_el = el.select_one(".text")
        author = el.select_one(".post_author")
        t = el.select_one("time")
        trip = el.select_one(".post_tripcode")
        post = Post(board=board, id=pid, thread_id=tid,
                    time=datetime.fromisoformat(t.attr("datetime").replace("Z", "+00:00")) if t else from_epoch(0),
                    name=author.inner_text().strip() if author else "", trip=trip.inner_text().strip() if trip else None,
                    text=_inner_html(text_el) if text_el else "", subject=None, attachments=atts,
                    span_format=self.span_format)
        if "post_is_op" in el.classes:
            title = el.select_one(".post_title")
            return Thread(board=board, id=pid, time=post.time, posts=[post],
                          title=title.inner_text().strip() if title else None, attachments=atts)
        return post


def _inner_html(node) -> str:
    """Serialise a parsed node's children back to HTML (for post bodies)."""
    from html import escape
    out = []

    def walk(n):
        if n.tag is None:
            out.append(escape(n.text, quote=False))
            return
        attrs = "".join(f' {k}="{escape(v)}"' for k, v in n.attrs.items())
        out.append(f"<{n.tag}{attrs}>")
        for c in n.children:
            walk(c)
        if n.tag not in ("br", "img", "wbr", "hr", "input"):
            out.append(f"</{n.tag}>")
    for c in node.children:
        walk(c)
    return "".join(out)


ARCHIVE_TYPES = {"foolfuuka": FoolFuukaArchive}


def make_archive(data: dict) -> Archive | None:
    cls = ARCHIVE_TYPES.get(data.get("type", ""))
    return cls(data) if cls else None
