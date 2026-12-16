# SPDX-License-Identifier: GPL-3.0-or-later
"""Web forums: XenForo (lib/sites/xenforo.dart) and JForum (lib/sites/jforum.dart).

Forum threads can run to thousands of pages. A thread opens with its first
page and its last page; the pages in between are shown as one marker post
with a link to the site. Read only."""
from __future__ import annotations

import re
from datetime import datetime
from html import escape

from .. import net
from ..models import Attachment, AttachmentType, Board, Post, Thread
from ..spans import inner_html, parse_html
from .base import Site, from_epoch
from ..i18n import _


def _elements(node):
    return [c for c in node.children if c.tag]


def _int(s, default=None):
    try:
        return int(str(s).replace(",", "").strip())
    except (TypeError, ValueError):
        return default


class ForumSite(Site):
    span_format = "forum"
    supports_posting = False

    def __init__(self, key, data):
        super().__init__(key, data)
        self.base_url = data["baseUrl"]
        self.base_path = (data.get("basePath") or "").rstrip("/")
        self.favicon_path = data.get("faviconPath") or "/favicon.ico"

    @property
    def icon_url(self):
        return f"https://{self.base_url}{self.favicon_path}"

    def _abs(self, url):
        if url.startswith("//"):
            return "https:" + url
        if url.startswith("/"):
            return f"https://{self.base_url}{url}"
        return url

    def _fix_html(self, html):
        html = html.replace(' src="//', ' src="https://').replace(' src="/', f' src="https://{self.base_url}/')
        html = html.replace(' href="/', f' href="https://{self.base_url}/')
        return re.sub(r' data-result-token="[^"]+"', "", html)

    def page_url(self, board, thread_id, page) -> str:
        raise NotImplementedError

    def _page(self, board, thread_id, page):
        """-> (posts, current_page, last_page, doc)"""
        raise NotImplementedError

    def _gap(self, board, thread_id, first, last) -> Post:
        url = self.page_url(board, thread_id, first)
        href = escape(url)
        text = (_('<i>Pages {first} to {last} not loaded.</i> <a href="{href}">Open page {first} in the browser</a>')
                .format(first=first, last=last, href=href)
                if last > first else
                _('<i>Page {first} not loaded.</i> <a href="{href}">Open in the browser</a>').format(first=first, href=href))
        return Post(board=board, thread_id=thread_id, id=-first, time=from_epoch(0), name="",
                    text=text, span_format=self.span_format)

    def get_thread(self, board, thread_id):
        posts, current, last, doc = self._page(board, thread_id, 1)
        title, flair = self._thread_title(doc)
        if last > 1:
            tail, _, _, _ = self._page(board, thread_id, last)
            if last > 2:
                posts.append(self._gap(board, thread_id, 2, last - 1))
            seen = {p.id for p in posts}
            posts.extend(p for p in tail if p.id not in seen)
        t = Thread(board=board, id=thread_id, time=posts[0].time if posts else from_epoch(0), posts=posts,
                   title=title, reply_count=self._reply_count(posts, last), attachments=[])
        return self.finish_thread(t)

    def _reply_count(self, posts, last):
        return len([p for p in posts if p.id > 0]) - 1

    def _thread_title(self, doc):
        return None, None


class SiteXenforo(ForumSite):
    type = "xenforo"

    def __init__(self, key, data):
        super().__init__(key, data)
        self.posts_per_page = int(data.get("postsPerPage") or 20)

    def format_board(self, board):
        name = re.sub(r"\.\d+$", "", board)
        return name.replace("-", " ").capitalize()

    def web_url(self, board, thread_id=None, post_id=None):
        if thread_id is None:
            return f"https://{self.base_url}{self.base_path}/forums/{board}/"
        if post_id and post_id > 0:
            return f"https://{self.base_url}{self.base_path}/posts/{post_id}/"
        return f"https://{self.base_url}{self.base_path}/threads/{thread_id}/"

    def page_url(self, board, thread_id, page):
        return f"https://{self.base_url}{self.base_path}/threads/{thread_id}/page-{page}"

    def get_boards(self):
        doc = parse_html(net.get_text(f"https://{self.base_url}{self.base_path}/forums/-/list"))
        out = []
        for forum in doc.select(".node--forum"):
            a = forum.select_one(".node-title a")
            parts = [p for p in (a.attr("href") if a else "").split("/") if p]
            if a is None or not parts:
                continue
            out.append(Board(name=parts[-1], title=a.inner_text().strip(), files_per_post=0))
        return out

    @staticmethod
    def _time(el):
        if el is None:
            return from_epoch(0)
        return from_epoch(el.attr("data-timestamp") or el.attr("data-time") or 0)

    @staticmethod
    def _username(e):
        if e is None:
            return "?"
        return e.inner_text().strip() or "?"

    def get_catalog(self, board):
        doc = parse_html(net.get_text(f"https://{self.base_url}{self.base_path}/forums/{board}/page-1"))
        out = []
        for e in doc.select(".structItem--thread"):
            cls = next((c for c in e.classes if c.startswith("js-threadListItem-")), None)
            if cls is None:
                continue
            tid = int(cls.split("-")[2])
            replies = 0
            for dl in e.select(".structItem-cell--meta dl"):
                dt, dd = dl.select_one("dt"), dl.select_one("dd")
                if dt and dd and dt.inner_text().strip() in ("Replies", "Respostas"):
                    m = re.match(r"(\d+(?:\.\d+)?)([KM]?)", dd.inner_text().strip())
                    if m:
                        replies = round(float(m.group(1)) * {"K": 1000, "M": 1_000_000}.get(m.group(2), 1))
            time = self._time(e.select_one("time"))
            title_a = e.select_one('.structItem-title a[data-tp-primary="on"]') or e.select_one(".structItem-title a")
            op = Post(board=board, thread_id=tid, id=tid, time=time, name=self._username(e.select_one(".username")),
                      span_format=self.span_format)
            label = e.select_one(".label--primary")
            last = e.select_one(".structItem-cell--latest time")
            out.append(Thread(board=board, id=tid, time=time, posts=[op],
                              title=((f"[{label.inner_text().strip()}] " if label else "")
                                     + (title_a.inner_text().strip() if title_a else "")),
                              reply_count=replies, is_sticky=e.select_one(".structItem-status--sticky") is not None,
                              is_locked=e.select_one(".structItem-status--locked") is not None,
                              last_updated=self._time(last) if last else None, current_page=1))
        return out

    def _thread_title(self, doc):
        el = doc.select_one(".p-title-value")
        if el is None:
            return None, None
        parts = []
        for c in el.children:
            if c.tag and c.classes & {"label", "label-append"}:
                continue
            parts.append(c.inner_text() if c.tag else c.text)
        label = el.select_one(".label")
        title = "".join(parts).strip()
        if label is not None:
            title = f"[{label.inner_text().strip()}] {title}"
        return title, None

    def _page(self, board, thread_id, page):
        doc = parse_html(net.get_text(self.page_url(board, thread_id, page)))
        pages = doc.select(".pageNav-main .pageNav-page")
        current = next((_int(p.inner_text()) for p in pages if "pageNav-page--current" in p.classes), page) or page
        last = _int(pages[-1].inner_text(), current) if pages else current
        posts = []
        for e in doc.select("article.message--post"):
            pid = _int((e.attr("id") or e.attr("data-content")).replace("js-post-", "").replace("post-", ""))
            if pid is None:
                continue
            body = e.select_one(".message-body .bbWrapper")
            atts = []
            imgs = (e.select(".message-attachments .file-preview img")
                    + (body.select(".bbImageWrapper img") if body else []))
            for img in imgs:
                src = next((v for v in (img.attr("src"), img.attr("data-url"), img.attr("data-src"))
                            if v and not v.startswith("data:")), "")
                if not src:
                    continue
                src = self._abs(src)
                parent_href = img.parent.attr("href") if img.parent is not None and img.parent.tag == "a" else ""
                full = self._abs(parent_href) if parent_href else src
                alt = img.attr("alt") or src.rsplit("/", 1)[-1]
                atts.append(Attachment(board=board, id=src, type=AttachmentType.IMAGE, url=full,
                                       thumbnail_url=src, filename=alt, ext="." + alt.rsplit(".", 1)[-1][:5],
                                       width=_int(img.attr("width")), height=_int(img.attr("height")),
                                       thread_id=thread_id))
            name_el = e.select_one(".message-name a") or e.select_one(".message-name .username")
            posts.append(Post(board=board, thread_id=thread_id, id=pid,
                              time=self._time(e.select_one(".message-attribution-main time")),
                              name=self._username(name_el),
                              text=self._fix_html(inner_html(body)) if body else "",
                              span_format=self.span_format, attachments=atts))
        if page == 1 and posts:
            posts[0].id = thread_id
        return posts, current, last, doc

    def _reply_count(self, posts, last):
        return max(len(posts) - 1, (last - 1) * self.posts_per_page)


_JF_TIME_RE = re.compile(r"(\d\d)/(\d\d)/(\d+) (\d\d):(\d\d)")


def _jf_time(text):
    m = _JF_TIME_RE.search(text or "")
    if not m:
        return from_epoch(0)
    mo, d, y, h, mi = (int(x) for x in m.groups())
    return datetime(y, mo, d, h, mi).astimezone()


class SiteJForum(ForumSite):
    type = "jforum"

    def __init__(self, key, data):
        super().__init__(key, data)
        self.threads_per_page = int(data.get("threadsPerPage") or 25)
        self.posts_per_page = int(data.get("postsPerPage") or 15)

    def format_board(self, board):
        return board.split(".", 1)[1] if "." in board else board

    @staticmethod
    def _code(board):
        return board.split(".", 1)[0]

    def web_url(self, board, thread_id=None, post_id=None):
        root = f"https://{self.base_url}{self.base_path}"
        if thread_id is None:
            return f"{root}/forums/show/{self._code(board)}.page"
        if post_id and post_id > 0 and post_id != thread_id:
            return f"{root}/posts/preList/{thread_id}/{post_id}.page"
        return f"{root}/posts/list/{thread_id}.page"

    def page_url(self, board, thread_id, page):
        root = f"https://{self.base_url}{self.base_path}"
        if page <= 1:
            return f"{root}/posts/list/{thread_id}.page"
        return f"{root}/posts/list/{self.posts_per_page * (page - 1)}/{thread_id}.page"

    def get_boards(self):
        doc = parse_html(net.get_text(f"https://{self.base_url}{self.base_path}/forums/list.page"))
        out = []
        for forum in doc.select(".forum-list"):
            a = forum.select_one(".forumlink a")
            if a is None:
                continue
            code = a.attr("href").rsplit("/", 1)[-1].split(".")[0]
            desc = forum.select_one(".genmed")
            out.append(Board(name=f"{code}.{a.inner_text().strip()}",
                             title=desc.inner_text().strip() if desc else "", files_per_post=0))
        return out

    def get_catalog(self, board):
        doc = parse_html(net.get_text(self.web_url(board)))
        out = []
        for e in doc.select(".topic-list"):
            subj = e.select_one("span.subject-line a")
            first = e.select_one(".first-post")
            if subj is None or first is None:
                continue
            tid = int(subj.attr("href").rsplit("/", 1)[-1].split(".")[0])
            time = _jf_time(first.inner_text())
            ans = e.select_one(".answers")
            m = re.search(r"(\d+)", ans.inner_text()) if ans else None
            author = first.select_one("a")
            op = Post(board=board, thread_id=tid, id=tid, time=time,
                      name=author.inner_text().strip() if author else "", span_format=self.span_format)
            out.append(Thread(board=board, id=tid, time=time, posts=[op], title=subj.inner_text().strip(),
                              reply_count=int(m.group(1)) if m else 0, is_sticky="row1announce" in e.classes,
                              is_locked=e.select_one(".icon_folder_lock") is not None, current_page=1))
        return out

    def _thread_title(self, doc):
        el = doc.select_one(".category-heading-topic")
        return (el.inner_text().strip() or None) if el else None, None

    def _page(self, board, thread_id, page):
        doc = parse_html(net.get_text(self.page_url(board, thread_id, page)))
        current, last = page, page
        pag = doc.select_one(".pagination")
        if pag is not None:
            for e in _elements(pag):
                n = _int(e.inner_text())
                if n is not None:
                    last = max(last, n)
                    if "current" in e.classes:
                        current = n
        infos, rows = doc.select(".postinfo"), doc.select(".postrow")
        posts = []
        for info, row in zip(infos, rows):
            date = info.select_one(".date")
            kids = _elements(date) if date else []
            link = kids[1] if len(kids) > 1 else (kids[0] if kids else None)
            body = row.select_one(".postbody td")
            if link is None or body is None:
                continue
            body.children = [c for c in body.children if c.tag != "input"]
            name = row.select_one(".postShowUserDiv .genmed")
            posts.append(Post(board=board, thread_id=thread_id, id=_int(link.attr("name"), 0),
                              time=_jf_time(link.inner_text()), name=name.inner_text().strip() if name else "",
                              text=self._fix_html(inner_html(body).strip()), span_format=self.span_format))
        if page == 1 and posts:
            posts[0].id = thread_id
        return posts, current, last, doc

    def _reply_count(self, posts, last):
        return max(len(posts) - 1, (last - 1) * self.posts_per_page)
