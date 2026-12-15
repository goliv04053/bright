# SPDX-License-Identifier: GPL-3.0-or-later
"""4chan read-only JSON API (lib/sites/4chan.dart)."""
from __future__ import annotations

from html import unescape

from .. import net
from ..models import Attachment, AttachmentType, Board, Flag, Post, Thread
from .base import Site, attachment_type, from_epoch

DEFAULTS = {
    "name": "4chan",
    "baseUrl": "boards.4chan.org",
    "apiUrl": "a.4cdn.org",
    "imageUrl": "i.4cdn.org",
    "staticUrl": "s.4cdn.org",
    "sysUrl": "sys.4chan.org",
}


class Site4Chan(Site):
    type = "4chan"
    span_format = "4chan"

    def __init__(self, key, data):
        data = {**DEFAULTS, **data}
        super().__init__(key, data)
        self.base_url = data["baseUrl"]
        self.api_url = data["apiUrl"]
        self.image_url = data["imageUrl"]
        self.static_url = data["staticUrl"]

    @property
    def icon_url(self):
        return f"https://{self.base_url}/favicon.ico"

    def web_url(self, board, thread_id=None, post_id=None):
        if thread_id is None:
            return f"https://{self.base_url}/{board}/"
        url = f"https://{self.base_url}/{board}/thread/{thread_id}"
        return url + (f"#p{post_id}" if post_id else "")

    def _attachment(self, board, thread_id, d) -> Attachment | None:
        if not d.get("tim") or d.get("filedeleted") == 1:
            return None
        ext = d.get("ext") or ""
        tim = str(d["tim"])
        kind = attachment_type(ext)
        return Attachment(
            board=board, id=tim, type=kind, ext=ext,
            filename=unescape(d.get("filename") or "") + ext,
            url=f"https://{self.image_url}/{board}/{tim}{ext}",
            thumbnail_url=("" if kind == AttachmentType.SWF else f"https://{self.image_url}/{board}/{tim}s.jpg"),
            md5=d.get("md5") or "", width=d.get("w"), height=d.get("h"),
            size_in_bytes=d.get("fsize"), spoiler=d.get("spoiler") == 1,
            thread_id=thread_id,
        )

    def _flag(self, board, d) -> Flag | None:
        if d.get("country") and d.get("country_name"):
            return Flag(d["country_name"],
                        f"https://{self.static_url}/image/country/{d['country'].lower()}.gif")
        if d.get("troll_country"):
            return Flag(d.get("country_name") or d["troll_country"],
                        f"https://{self.static_url}/image/country/troll/{d['troll_country'].lower()}.gif")
        if d.get("board_flag"):
            return Flag(d.get("flag_name") or d["board_flag"],
                        f"https://{self.static_url}/image/flags/{board}/{d['board_flag'].lower()}.gif")
        return None

    def make_post(self, board, thread_id, d) -> Post:
        a = self._attachment(board, thread_id, d)
        return Post(
            board=board, id=int(d["no"]), thread_id=thread_id,
            time=from_epoch(d.get("time")),
            name=unescape(d.get("name") or ""), trip=d.get("trip"),
            text=d.get("com") or "",
            subject=unescape(d["sub"]) if d.get("sub") else None,
            attachments=[a] if a else [],
            attachment_deleted=d.get("filedeleted") == 1,
            poster_id=d.get("id"), capcode=d.get("capcode"),
            flag=self._flag(board, d), span_format="4chan",
        )

    def get_boards(self):
        data = net.get_json(f"https://{self.api_url}/boards.json")
        return [Board(name=b["board"], title=unescape(b.get("title") or ""),
                      is_worksafe=b.get("ws_board") == 1,
                      max_image_size_bytes=b.get("max_filesize"),
                      description=unescape(b.get("meta_description") or ""))
                for b in data["boards"]]

    def get_catalog(self, board):
        pages = net.get_json(f"https://{self.api_url}/{board}/catalog.json")
        out = []
        for page in pages:
            for td in page.get("threads") or []:
                op = self.make_post(board, int(td["no"]), td)
                out.append(Thread(
                    board=board, id=op.id, time=op.time, posts=[op], title=op.subject,
                    attachments=op.attachments,
                    reply_count=td.get("replies") or 0, image_count=td.get("images") or 0,
                    is_sticky=td.get("sticky") == 1, is_locked=td.get("closed") == 1,
                    current_page=page.get("page"),
                ))
        return out

    def get_thread(self, board, thread_id):
        data = net.get_json(f"https://{self.api_url}/{board}/thread/{thread_id}.json")
        raw = data.get("posts") or []
        posts = [self.make_post(board, thread_id, p) for p in raw]
        if not posts:
            raise net.HTTPError(404, self.web_url(board, thread_id))
        first = raw[0]
        t = Thread(
            board=board, id=thread_id, time=posts[0].time, posts=posts,
            title=posts[0].subject, attachments=posts[0].attachments,
            reply_count=len(posts) - 1,
            image_count=sum(len(p.attachments) for p in posts[1:]),
            is_sticky=first.get("sticky") == 1, is_locked=first.get("closed") == 1,
            is_archived=first.get("archived") == 1,
        )
        return self.finish_thread(t)

    # --- posting -------------------------------------------------------------
    # 4chan's own captcha (with its hCaptcha/Cloudflare checks and e-mail
    # verification) changes often, so posting happens on 4chan's page inside
    # the app, with the reply already filled in.
    supports_posting = True

    def web_post_url(self, draft):
        if draft.thread_id:
            return self.web_url(draft.board, draft.thread_id)
        return f"https://{self.base_url}/{draft.board}/"

    def web_form_fields(self, draft):
        return {"name": draft.name, "email": draft.options, "sub": draft.subject, "com": draft.text}

    def web_post_success(self, url, html):
        import re
        # after posting, 4chan shows "Post successful!" with <!-- thread:NNN,no:MMM -->
        m = re.search(r"<!-- thread:(\d+),no:(\d+) -->", html)
        if m:
            t, p = int(m.group(1)), int(m.group(2))
            return (t or p), p
        return super().web_post_success(url, html)
