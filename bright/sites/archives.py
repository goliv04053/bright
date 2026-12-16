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


from ..spans import inner_html as _inner_html  # noqa: E402


_SIZE_MULT = {"B": 1, "KB": 1024, "MB": 1024 ** 2, "GB": 1024 ** 3}


class AyaseQuartArchive(Archive):
    """Ayase Quart (lib/sites/ayase_quart.dart): HTML pages in 4chan markup."""
    type = "ayase_quart"
    span_format = "4chan"
    _FILE = re.compile(r"\(([\d.]+) ([KMG]?B), (\d+)x(\d+)\)")

    def web_url(self, board, thread_id=None, post_id=None):
        if thread_id is None:
            return f"https://{self.base_url}/{board}/catalog"
        return f"https://{self.base_url}/{board}/thread/{thread_id}" + (f"#p{post_id}" if post_id else "")

    def get_boards(self):
        doc = parse_html(net.get_text(f"https://{self.base_url}/"))
        out = []
        ul = doc.select_one("ul.ul3col") or doc
        for a in ul.select("a"):
            m = re.search(r"/([^/]+)/ - (.*)", a.inner_text())
            if m:
                out.append(Board(name=m.group(1), title=m.group(2).strip(), is_worksafe=False))
        return out

    def _post(self, el) -> Post:
        holder = el.parent if el.parent is not None and el.parent.attr("data-num") else el
        board = holder.attr("data-board")
        tid = int(holder.attr("data-thread-num") or holder.attr("data-num"))
        pid = int(holder.attr("data-num"))
        atts = []
        for f in el.select(".file"):
            img = f.select_one(".fileThumb img")
            info = f.select_one(".fileText span")
            name = f.select_one(".fileText a")
            if img is None or not img.attr("data-full_media_src"):
                continue
            url = f"https://{self.base_url}{img.attr('data-full_media_src')}"
            m = self._FILE.search(info.inner_text()) if info else None
            ext = "." + url.rsplit(".", 1)[-1]
            atts.append(Attachment(board=board, id=img.attr("id") or url, type=attachment_type(ext), url=url,
                                   thumbnail_url=f"https://{self.base_url}{img.attr('data-thumb_src')}",
                                   filename=name.inner_text().strip() if name else url.rsplit("/", 1)[-1],
                                   ext=ext, md5=f.attr("data-media-hash"),
                                   width=int(m.group(3)) if m else None, height=int(m.group(4)) if m else None,
                                   size_in_bytes=round(float(m.group(1)) * _SIZE_MULT.get(m.group(2), 1)) if m else None,
                                   thread_id=tid))
        msg = el.select_one(".postMessage")
        name = el.select_one(".name")
        cap = el.select_one(".capcode")
        dt = el.select_one(".dateTime")
        subj = el.select_one(".subject")
        n = name.inner_text().strip() if name else ""
        return Post(board=board, thread_id=tid, id=pid, time=from_epoch(dt.attr("data-utc") if dt else 0),
                    name="Anonymous" if n in ("", "Anon") else n,
                    capcode=cap.inner_text().replace("## ", "").strip() if cap else None,
                    subject=(subj.inner_text().strip() or None) if subj else None,
                    text=_inner_html(msg) if msg else "", span_format=self.span_format, attachments=atts)

    def get_thread(self, board, thread_id):
        doc = parse_html(net.get_text(self.web_url(board, thread_id)))
        posts = [self._post(e) for e in doc.select(".post.reply")]
        if not posts:
            raise net.HTTPError(404, self.web_url(board, thread_id))
        t = Thread(board=board, id=thread_id, time=posts[0].time, posts=posts, title=posts[0].subject,
                   reply_count=len(posts) - 1, image_count=sum(len(p.attachments) for p in posts[1:]),
                   attachments=posts[0].attachments, is_archived=True,
                   is_sticky=doc.select_one(".stickyIcon") is not None,
                   is_locked=doc.select_one(".closedIcon") is not None)
        return self.finish_thread(t)

    def search(self, query, page=1):
        args = {"page": str(page), "hits_per_page": "50", "boards": ",".join(query.boards),
                "comment": query.text}
        if query.with_media is True:
            args["has_file"] = "y"
        elif query.with_media is False:
            args["has_no_file"] = "y"
        if query.only_ops:
            args["is_op"] = "y"
        if query.md5:
            args["media_hash"] = query.md5
        if query.trip:
            args["trip"] = query.trip
        if query.subject:
            args["title"] = query.subject
        if query.oldest_first:
            args["order_by"] = "asc"
        doc = parse_html(net.get_text(f"https://{self.base_url}/fts?" + urllib.parse.urlencode(args)))
        top = doc.select_one("#resulttop")
        m = re.search(r"search hits: ([\d,]+)", top.inner_text() if top else "")
        count = int(m.group(1).replace(",", "")) if m else 0
        results = []
        for el in doc.select(".post.reply"):
            p = self._post(el)
            if p.id == p.thread_id:
                results.append(Thread(board=p.board, id=p.id, time=p.time, posts=[p], title=p.subject,
                                      attachments=p.attachments))
            else:
                results.append(p)
        return SearchPage(results, page, max(1, -(-count // 50)), count, self)


class FuukaArchive(Archive):
    """Fuuka (lib/sites/fuuka.dart): old Perl archiver, HTML pages."""
    type = "fuuka"
    span_format = "fuuka"
    _THREAD_LINK = re.compile(r"/([a-zA-Z0-9]+)/thread/S?(\d+)(#p(\d+))?$")
    _ATT_URL = re.compile(r"/data/([A-Za-z0-9]+)/img/\d+/\d+/(\d+)(\..+)$")
    _ATT_INFO = re.compile(r"File: ([^ ]+) ([KMG]?B), (\d+)x(\d+), (.+)")

    def web_url(self, board, thread_id=None, post_id=None):
        if thread_id is None:
            return f"https://{self.base_url}/{board}/"
        return f"https://{self.base_url}/{board}/thread/{thread_id}" + (f"#p{post_id}" if post_id else "")

    def get_boards(self):
        return self._boards or []

    def _attachment(self, a, tid):
        if a is None:
            return None
        m = self._ATT_URL.search(a.attr("href"))
        if not m:
            return None
        info = None
        holder = a.parent or a
        for sp in holder.select("span"):
            info = self._ATT_INFO.search(sp.inner_text())
            if info:
                break
        md5 = ""
        for link in holder.select("a"):
            if link.inner_text().strip() == "View same":
                md5 = link.attr("href").rstrip("/").rsplit("/", 1)[-1]
        thumb = a.select_one(".thumb")
        fix = (lambda u: "https:" + u if u.startswith("//") else u)
        ext = m.group(3)
        return Attachment(board=m.group(1), id=m.group(2), type=attachment_type(ext), ext=ext,
                          filename=info.group(5) if info else m.group(2) + ext, url=fix(a.attr("href")),
                          thumbnail_url=fix(thumb.attr("src")) if thumb else "", md5=md5,
                          width=int(info.group(3)) if info else None, height=int(info.group(4)) if info else None,
                          size_in_bytes=round(float(info.group(1)) * _SIZE_MULT.get(info.group(2), 1)) if info else None,
                          thread_id=tid)

    def _post(self, el) -> Post:
        js = el.select_one(".js")
        m = self._THREAD_LINK.search(js.attr("href") if js else "")
        board, tid = m.group(1), int(m.group(2))
        pid = int(m.group(4)) if m.group(4) else tid
        text = el.select_one("p")
        thumb = el.select_one(".thumb")
        att = self._attachment(thumb.parent if thumb is not None else None, tid)
        name = el.select_one('span[itemprop="name"]') or el.select_one("span.postername")
        pt = el.select_one(".posttime")
        try:
            time = datetime.fromtimestamp(int(pt.attr("title")) / 1000).astimezone() if pt else from_epoch(0)
        except ValueError:
            time = from_epoch(0)
        return Post(board=board, thread_id=tid, id=pid, time=time,
                    name=(name.inner_text().strip() if name else "") or "Anonymous",
                    text=_inner_html(text) if text else "", span_format=self.span_format,
                    attachments=[att] if att else [])

    def _replies(self, doc):
        return [e for e in doc.select(".reply") if "subreply" not in e.classes]

    def get_thread(self, board, thread_id):
        url = f"https://{self.base_url}/{board}/thread/{thread_id}?" + urllib.parse.urlencode(
            {"board": board, "num": thread_id})
        doc = parse_html(net.get_text(url))
        op = doc.select_one(f"#p{thread_id}")
        if op is None:
            raise net.HTTPError(404, url)
        posts = [self._post(op)] + [self._post(e) for e in self._replies(doc)]
        title = doc.select_one(".filetitle")
        title = title.inner_text().strip() if title else None
        t = Thread(board=board, id=thread_id, time=posts[0].time, posts=posts,
                   title=None if title == "post" else title, reply_count=len(posts) - 1,
                   image_count=sum(len(p.attachments) for p in posts[1:]), attachments=posts[0].attachments,
                   is_archived=True)
        return self.finish_thread(t)

    def search(self, query, page=1):
        board = query.boards[0] if query.boards else (self.boards()[0].name if self.boards() else "a")
        args = {"task": "search2", "ghost": "yes", "search_text": query.text, "offset": str((page - 1) * 24)}
        if query.only_ops:
            args["search_op"] = "op"
        for k, v in (("search_subject", query.subject), ("search_username", query.name),
                     ("search_tripcode", query.trip), ("search_media_hash", query.md5)):
            if v:
                args[k] = v
        if query.oldest_first:
            args["search_ord"] = "old"
        doc = parse_html(net.get_text(f"https://{self.base_url}/{board}/?" + urllib.parse.urlencode(args)))
        results = []
        for el in self._replies(doc):
            p = self._post(el)
            if p.id == p.thread_id:
                t = el.select_one(".filetitle")
                results.append(Thread(board=p.board, id=p.id, time=p.time, posts=[p],
                                      title=t.inner_text().strip() if t else None, attachments=p.attachments))
            else:
                results.append(p)
        more = len(results) >= 24
        return SearchPage(results, page, page + 1 if more else page, -1, self)


ARCHIVE_TYPES = {"foolfuuka": FoolFuukaArchive, "ayase_quart": AyaseQuartArchive, "fuuka": FuukaArchive}


def make_archive(data: dict) -> Archive | None:
    cls = ARCHIVE_TYPES.get(data.get("type", ""))
    return cls(data) if cls else None
