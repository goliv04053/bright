# SPDX-License-Identifier: GPL-3.0-or-later
"""Futaba Channel / 2chan.net (lib/sites/futaba.dart).

Pages are Shift_JIS HTML; quotes are green ">text" lines that point at
an earlier post by quoting its text, which is resolved back to a post
number here. Read only, like in Chance."""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from html import unescape

from .. import net
from ..models import Attachment, Board, Post, Thread
from ..spans import inner_html, parse_html
from .base import Site, attachment_type

JST = timezone(timedelta(hours=9))
_TIME_RE = re.compile(r"(\d+)/(\d+)/(\d+)\([^)]+\)(\d+):(\d+):(\d+)")
_ID_RE = re.compile(r"No\.(\d+)")
_SIZE_RE = re.compile(r"-\((\d+) B\)")
_OMITTED_RE = re.compile(r"レス(\d+)件省略")
_GREEN_RE = re.compile(r'<font color="#789922">(.*?)</font>(<br>)?', re.S)
_FONT_RE = re.compile(r"<font[^>]*>(.*?)</font>", re.S)


def decode_sjis(data: bytes) -> str:
    return data.decode("cp932", "replace")


class SiteFutaba(Site):
    type = "futaba"
    span_format = "lainchan"

    def __init__(self, key, data):
        super().__init__(key, data)
        self.base_url = data["baseUrl"]
        self.max_upload = data.get("maxUploadSizeBytes")
        self._domains: dict[str, str] = dict(data.get("boardDomains") or {})

    @property
    def icon_url(self):
        return f"https://{self.base_url}/favicon.ico"

    def board_domain(self, board):
        if board not in self._domains and not getattr(self, "_boards_loaded", False):
            try:
                self.get_boards()
            except Exception:  # noqa: BLE001
                self._boards_loaded = True
        return self._domains.get(board, self.base_url)

    def web_url(self, board, thread_id=None, post_id=None):
        url = f"https://{self.board_domain(board)}/{board}/"
        if thread_id is not None:
            url += f"res/{thread_id}.htm"
            if post_id:
                url += f"#sd{post_id}"
        return url

    def get_boards(self):
        doc = parse_html(decode_sjis(net.get_bytes(f"https://{self.base_url}/index2.html")))
        out, seen = [], set()
        for a in doc.select("td a"):
            href = a.attr("href")
            if not href.endswith("futaba.htm"):
                continue
            parts = href.split("/")
            if len(parts) < 3:
                continue
            name, domain = parts[-2], parts[-3] or self.base_url
            if (domain, name) in seen:
                continue
            seen.add((domain, name))
            self._domains.setdefault(name, domain)
            out.append(Board(name=name, title=a.inner_text().strip(), is_worksafe=False,
                             max_image_size_bytes=self.max_upload, files_per_post=1))
        self._boards_loaded = True
        return out

    # --- parsing -----------------------------------------------------------
    def _text(self, board, tid, html, previous):
        """Rewrite green quotes as lainchan-style quote links."""
        res = f"/{board}/res/{tid}.html#"

        def green(m):
            inner, br = m.group(1), m.group(2) or ""
            target = None
            rest = unescape(inner)
            while rest.startswith(">") and target is None:
                rest = rest[1:].strip()
                idm = _ID_RE.fullmatch(rest)
                if idm:
                    target = int(idm.group(1))
                    return f'<a href="{res}{target}">&gt;&gt;{target}</a>{br}'
                for p in previous:
                    if rest and (rest in unescape(re.sub(r"<[^>]+>", "", p.text))
                                 or any(a.filename == rest for a in p.attachments)):
                        target = p.id
                        break
            link = f'<a href="{res}{target}">&gt;&gt;{target}</a><br>' if target else ""
            return f'{link}<span class="quote">{inner}</span>{br}'
        html = _GREEN_RE.sub(green, html)
        html = _FONT_RE.sub(lambda m: f'<span style="color:#ff0000"><b>{m.group(1)}</b></span>', html)
        return html.replace("/bin/jump.php?", "")

    def _post(self, el, board, tid, previous) -> Post:
        bq = el.select_one("blockquote")
        tm = _TIME_RE.search((el.select_one(".cnw") or el).inner_text())
        if tm:
            y, mo, d, h, mi, s = (int(x) for x in tm.groups())
            time = datetime(2000 + y, mo, d, h, mi, s, tzinfo=JST)
        else:
            time = datetime.now(JST)
        filename = size = url = thumb = None
        for c in el.children:
            if c.tag is None:
                m = _SIZE_RE.search(c.text)
                if m:
                    size = int(m.group(1))
            elif c.tag == "a" and c.attr("href").startswith(f"/{board}/"):
                img = next((k for k in c.children if k.tag == "img"), None)
                if img is not None:
                    url, thumb = c.attr("href"), img.attr("src")
                elif c.inner_text().strip():
                    filename = c.inner_text().strip()
        atts = []
        if url:
            domain = self.board_domain(board)
            last = url.rsplit("/", 1)[-1]
            ext = "." + last.rsplit(".", 1)[-1]
            atts.append(Attachment(board=board, id=last.split(".")[0], type=attachment_type(ext),
                                   url=f"https://{domain}{url}", thumbnail_url=f"https://{domain}{thumb}",
                                   filename=filename or last, ext=ext, size_in_bytes=size, thread_id=tid))
        cno = el.select_one(".cno")
        pid = int(_ID_RE.search(cno.inner_text()).group(1)) if cno else tid
        cnm = el.select_one(".cnm")
        csb = el.select_one(".csb")
        sod = el.select_one(".sod")
        score = None
        if sod:
            m = re.search(r"x(\d+)", sod.inner_text())
            score = int(m.group(1)) if m else None
        return Post(board=board, thread_id=tid, id=pid, time=time,
                    name=cnm.inner_text().strip() if cnm else "",
                    subject=(csb.inner_text().strip() or None) if csb else None,
                    text=self._text(board, tid, inner_html(bq), previous) if bq else "",
                    span_format=self.span_format, attachments=atts, score=score or None)

    def _thread(self, el, board) -> Thread:
        tid = int(el.attr("data-res") or _ID_RE.search(el.select_one(".cno").inner_text()).group(1))
        posts = [self._post(el, board, tid, [])]
        for r in el.select(".rtd"):
            posts.append(self._post(r, board, tid, posts))
        omitted = 0
        for f in el.select("font"):
            m = _OMITTED_RE.search(f.inner_text())
            if m:
                omitted = int(m.group(1))
        return Thread(board=board, id=tid, time=posts[0].time, posts=posts, title=posts[0].subject,
                      reply_count=len(posts) - 1 + omitted,
                      image_count=sum(len(p.attachments) for p in posts[1:]),
                      attachments=posts[0].attachments)

    def get_catalog(self, board):
        html = decode_sjis(net.get_bytes(f"https://{self.board_domain(board)}/{board}/futaba.htm"))
        threads = [self._thread(e, board) for e in parse_html(html).select(".thre")]
        for t in threads:
            t.current_page = 1
        return threads

    def get_thread(self, board, thread_id):
        html = decode_sjis(net.get_bytes(self.web_url(board, thread_id)))
        el = parse_html(html).select_one(".thre")
        if el is None:
            raise net.HTTPError(404, self.web_url(board, thread_id))
        return self.finish_thread(self._thread(el, board))
