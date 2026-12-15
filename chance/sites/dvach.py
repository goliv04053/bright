# SPDX-License-Identifier: GPL-3.0-or-later
"""2ch / dvach (lib/sites/dvach.dart). Reading is native; posting needs the
site's emoji captcha, so it goes through the site's own page."""
from __future__ import annotations

import re

from .. import net
from ..models import Attachment, Board, Flag, Post, Thread
from ..spans import parse_html
from .base import Site, attachment_type, from_epoch

_ICON_FLAG_RE = re.compile(r'<img.*src="(.*/([^.]+)\.[^."]+)"')


class SiteDvach(Site):
    type = "dvach"
    span_format = "lainchan"
    supports_posting = True          # through the site's page (emoji captcha)

    def web_form_fields(self, draft):
        return {"name": draft.name, "email": draft.options, "subject": draft.subject, "comment": draft.text}

    def __init__(self, key, data):
        super().__init__(key, data)
        self.base_url = data["baseUrl"]

    @property
    def icon_url(self):
        return f"https://{self.base_url}/favicon.ico"

    def web_url(self, board, thread_id=None, post_id=None):
        url = f"https://{self.base_url}/{board}/"
        if thread_id is not None:
            url += f"res/{thread_id}.html"
            if post_id:
                url += f"#q{post_id}"
        return url

    def get_boards(self):
        data = net.get_json(f"https://{self.base_url}/index.json")
        out = []
        for b in data["boards"]:
            kb = b.get("max_files_size")
            out.append(Board(name=b["id"], title=b.get("name") or "", is_worksafe=b.get("category") != "Взрослым",
                             max_image_size_bytes=kb * 1024 if isinstance(kb, int) else None, files_per_post=4))
        return out

    def _attachments(self, board, tid, d):
        out = []
        for f in d.get("files") or []:
            path = f["path"]
            last = path.rsplit("/", 1)[-1]
            ext = "." + last.rsplit(".", 1)[-1] if "." in last else ""
            out.append(Attachment(board=board, id=last.split(".")[0], type=attachment_type(ext),
                                  url=f"https://{self.base_url}{path}",
                                  thumbnail_url=f"https://{self.base_url}{f.get('thumbnail') or path}",
                                  filename=f.get("fullname") or f.get("name") or last, ext=ext,
                                  md5=f.get("md5") or "", width=f.get("width"), height=f.get("height"),
                                  size_in_bytes=(f.get("size") or 0) * 1024, thread_id=tid))
        return out

    def _post(self, board, tid, d) -> Post:
        poster_id = "OP" if d.get("op") == 1 else None
        name = []
        for n in parse_html(d.get("name") or "").children:
            if n.tag == "span" and n.attr("id").startswith("id_tag_"):
                poster_id = n.inner_text()
            else:
                name.append(n.inner_text() if n.tag else n.text)
        flag = None
        m = _ICON_FLAG_RE.search(d.get("icon") or "")
        if m:
            flag = Flag(name=m.group(2) or "?", image_url=f"https://{self.base_url}{m.group(1)}",
                        width=18, height=12)
        return Post(board=board, thread_id=tid, id=int(d["num"]), time=from_epoch(d.get("timestamp")),
                    name="".join(name).strip(), text=d.get("comment") or "", poster_id=poster_id,
                    subject=self.unescape(d.get("subject")) or None, span_format=self.span_format,
                    attachments=self._attachments(board, tid, d), flag=flag)

    def get_catalog(self, board):
        data = net.get_json(f"https://{self.base_url}/{board}/catalog.json")
        per_page = (data.get("board") or {}).get("threads_per_page")
        out = []
        for i, d in enumerate(data["threads"]):
            op = self._post(board, int(d["num"]), d)
            out.append(Thread(board=board, id=op.id, time=op.time, posts=[op], title=op.subject,
                              is_sticky=bool(d.get("sticky")), attachments=op.attachments,
                              reply_count=int(d.get("posts_count") or 1) - 1,
                              image_count=max(0, int(d.get("files_count") or 0) - len(op.attachments)),
                              current_page=(i // per_page + 1) if per_page else None,
                              last_updated=from_epoch(d["lasthit"]) if d.get("lasthit") else None))
        return out

    def get_thread(self, board, thread_id):
        data = net.get_json(f"https://{self.base_url}/{board}/res/{thread_id}.json")
        raw = data["threads"][0]["posts"]
        posts = [self._post(board, thread_id, d) for d in raw]
        t = Thread(board=board, id=thread_id, time=posts[0].time, posts=posts, title=posts[0].subject,
                   is_sticky=bool(raw[0].get("sticky")), attachments=posts[0].attachments,
                   reply_count=int(data.get("posts_count") or len(posts)) - 1,
                   image_count=max(0, int(data.get("files_count") or 0) - len(posts[0].attachments)))
        return self.finish_thread(t)
