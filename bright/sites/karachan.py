# SPDX-License-Identifier: GPL-3.0-or-later
"""Karachan (lib/sites/karachan.dart): HTML pages. Posting needs reCAPTCHA v3,
so it is done on the site's own page."""
from __future__ import annotations

import re
from urllib.parse import urljoin

from .. import net
from ..models import Attachment, AttachmentType, Board, Post, Thread
from ..spans import inner_html, parse_html
from .base import Site, attachment_type, from_epoch

# "(352.45K, 1024x731, name.jpg)" before 2026; now "Plik: <a download=name.jpg>…</a> (352.45K, 1024x731)"
_FILE_RE = re.compile(r"\((\d+(?:\.\d+)?)([KMB]), (\d+)x(\d+)(?: [^ ,)]+)?(?:, (.+?))?(?: \[i] \[g\])?\)")
_MULT = {"K": 1024, "M": 1024 * 1024, "B": 1}


def _link_name(info):
    a = info.select_one("a") if info is not None else None
    return (a.attr("download") or a.inner_text().strip()) if a is not None else None


class SiteKarachan(Site):
    type = "karachan"
    span_format = "karachan"
    supports_posting = True          # through the site's page (reCAPTCHA v3)

    def web_form_fields(self, draft):
        return {"email": draft.options, "sub": draft.subject, "com": draft.text}

    def __init__(self, key, data):
        super().__init__(key, data)
        self.base_url = data["baseUrl"]
        # the site shows its rules until they are accepted (Chance sends the same cookie)
        net.add_site_cookie(self.base_url, "regulamin", "accepted")

    def extra_headers(self):
        return {}

    def _get(self, url):
        return net.get_text(url, headers=self.extra_headers())

    @property
    def icon_url(self):
        return f"https://{self.base_url}/favicon.ico"

    def web_url(self, board, thread_id=None, post_id=None):
        if thread_id is None:
            return f"https://{self.base_url}/{board}/"
        url = f"https://{self.base_url}/{board}/res/{thread_id}.html"
        return url + (f"#p{post_id}" if post_id else "")

    def get_boards(self):
        # The board menu used to be on /search.php (Chance still reads it there); since
        # late 2026 that page is gone and the menu is on the home page, with
        # data-linktype="2". "*" is the all-boards page, not a board.
        try:
            html = self._get(f"https://{self.base_url}/")
        except net.HTTPError:
            html = ""
        boards = self._menu_boards(html)
        if not boards:
            boards = self._menu_boards(self._get(f"https://{self.base_url}/search.php"))
        return boards

    @staticmethod
    def _menu_boards(html):
        doc = parse_html(html)
        out, seen = [], set()
        for a in doc.select("#menu a"):
            short = a.attr("data-short")
            if not short or short == "*" or short in seen:
                continue
            if a.attr("data-linktype") not in ("imageboard", "2"):
                continue
            seen.add(short)
            out.append(Board(name=short, title=a.attr("title"), is_worksafe=False,
                             max_image_size_bytes=6_000_000, files_per_post=1))
        return out

    def _thread(self, board, page_url, el, page=None) -> Thread:
        tid = int(el.attr("id").lstrip("t").split("-")[-1])
        posts = []
        for e in el.select(".post"):
            atts, deleted = [], False
            for f in e.select(".file"):
                thumb_a = f.select_one("a.fileThumb")
                img = thumb_a.select_one("img") if thumb_a else None
                info = f.select_one(".fileText")
                m = _FILE_RE.search(info.inner_text().strip()) if info else None
                if img is not None and m:
                    url = urljoin(page_url, thumb_a.attr("href"))
                    ext = "." + url.rsplit(".", 1)[-1]
                    atts.append(Attachment(board=board, id=img.attr("src"), type=attachment_type(ext), url=url,
                                           thumbnail_url=urljoin(page_url, img.attr("src")), ext=ext,
                                           width=int(m.group(3)), height=int(m.group(4)),
                                           size_in_bytes=round(float(m.group(1)) * _MULT[m.group(2)]),
                                           filename=m.group(5) or _link_name(info), thread_id=tid))
                else:
                    iframe = f.select_one("iframe")
                    if iframe is not None and iframe.attr("src"):
                        atts.append(Attachment(board=board, id=iframe.attr("src"), type=AttachmentType.URL,
                                               url=iframe.attr("src"), thumbnail_url="", thread_id=tid))
                    else:
                        deleted = True
            uid = e.select_one(".postInfo .posteruid")
            poster_id = uid.inner_text().strip() if uid else None
            if poster_id and poster_id.startswith("(ID:") and poster_id.endswith(")"):
                poster_id = poster_id[4:-1].strip()
            msg = e.select_one(".postMessage")
            name = e.select_one(".postInfo .name")
            dt = e.select_one(".postInfo .dateTime")
            text = inner_html(msg) if msg else ""
            text = text.replace(' src="/', f' src="https://{self.base_url}/')
            posts.append(Post(board=board, thread_id=tid, id=int(e.attr("id").lstrip("p")),
                              time=from_epoch(dt.attr("data-raw") if dt else 0),
                              name=name.inner_text().strip() if name else "", poster_id=poster_id,
                              text=text, span_format=self.span_format, attachments=atts,
                              attachment_deleted=deleted))
        summary = el.select_one("span.summary")
        omitted = 0
        if summary:
            m = re.match(r"\s*(\d+)", summary.inner_text())
            omitted = int(m.group(1)) if m else 0
        subj = el.select_one(".postInfo .subject")
        return Thread(board=board, id=tid, time=posts[0].time, posts=posts,
                      title=(subj.inner_text().strip() or None) if subj else None,
                      reply_count=len(posts) - 1 + omitted, attachments=posts[0].attachments,
                      current_page=page, is_sticky="sticky" in el.classes)

    def get_catalog(self, board):
        url = f"https://{self.base_url}/{board}/"
        doc = parse_html(self._get(url))
        return [self._thread(board, url, e, page=1) for e in doc.select(".thread")]

    def get_thread(self, board, thread_id):
        url = self.web_url(board, thread_id)
        el = parse_html(self._get(url)).select_one(".thread")
        if el is None:
            raise net.HTTPError(404, url)
        return self.finish_thread(self._thread(board, url, el))
