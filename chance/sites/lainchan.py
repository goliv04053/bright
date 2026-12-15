# SPDX-License-Identifier: GPL-3.0-or-later
"""vichan / lainchan JSON API (lib/sites/lainchan.dart)."""
from __future__ import annotations

from html import unescape

from .. import net
from ..models import Attachment, AttachmentType, Board, Flag, Post, Thread
from .base import Site, attachment_type, from_epoch


class SiteLainchan(Site):
    type = "lainchan"
    span_format = "lainchan"
    res = "res"
    image_thumbnail_ext: str | None = ".png"

    def __init__(self, key: str, data: dict):
        super().__init__(key, data)
        self.base_url = data["baseUrl"]
        self.base_path = data.get("basePath", "")
        self.image_url = data.get("imageUrl") or self.base_url
        self.default_username = data.get("defaultUsername", "Anonymous")
        self.files_per_post = data.get("filesPerPost")
        self.max_upload = data.get("maxUploadSizeBytes")
        self.favicon_path = data.get("faviconPath", "/favicon.ico")

    @property
    def root(self) -> str:
        return f"https://{self.base_url}{self.base_path}"

    @property
    def icon_url(self) -> str | None:
        if self.favicon_path.startswith("/"):
            return f"https://{self.base_url}{self.favicon_path}"
        return self.favicon_path

    def web_url(self, board, thread_id=None, post_id=None):
        if thread_id is None:
            return f"{self.root}/{board}/"
        url = f"{self.root}/{board}/{self.res}/{thread_id}.html"
        return url + (f"#{post_id}" if post_id else "")

    # --- parsing ---------------------------------------------------------
    def attachment_url(self, board, filename):
        return f"https://{self.image_url}{self.base_path}/{board}/src/{filename}"

    def thumbnail_url(self, board, filename):
        return f"https://{self.image_url}{self.base_path}/{board}/thumb/{filename}"

    def _attachment(self, board, thread_id, data) -> Attachment | None:
        ext = data.get("ext") or ""
        tim = str(data.get("tim") or "")
        if ext == "deleted" or not tim:
            return None
        kind = attachment_type(ext)
        thumb = data.get("thumb_path")
        if thumb:
            thumb_url = f"https://{self.base_url}{thumb}"
        else:
            t = data.get("thumb")
            if t == "spoiler":
                thumb_url = ""
            elif t and t != "file":
                thumb_url = self.thumbnail_url(board, t)
            elif kind == AttachmentType.MP3 or ext == ".mov":
                thumb_url = ""
            else:
                tex = (self.image_thumbnail_ext or ext) if kind == AttachmentType.IMAGE else ".jpg"
                thumb_url = self.thumbnail_url(board, tim + tex)
        return Attachment(
            board=board, id=tim, type=kind, ext=ext,
            filename=unescape(data.get("filename") or "") + ext,
            url=self.attachment_url(board, tim + ext),
            thumbnail_url=thumb_url,
            md5=data.get("md5") or "",
            width=data.get("w"), height=data.get("h"),
            size_in_bytes=data.get("fsize"),
            spoiler=data.get("spoiler") == 1,
            thread_id=thread_id,
        )

    def _attachments(self, board, thread_id, data) -> list[Attachment]:
        out = []
        if data.get("tim"):
            a = self._attachment(board, thread_id, data)
            if a:
                out.append(a)
            for extra in data.get("extra_files") or []:
                a = self._attachment(board, thread_id, extra)
                if a:
                    out.append(a)
        for f in data.get("files") or []:
            a = self._attachment(board, thread_id, f)
            if a:
                out.append(a)
        return out

    def _flag(self, data) -> Flag | None:
        if data.get("country") and data.get("country_name"):
            return Flag(data["country_name"],
                        f"https://{self.base_url}{self.base_path}/static/flags/{data['country'].lower()}.png")
        return None

    def make_post(self, board, thread_id, data) -> Post:
        return Post(
            board=board, id=int(data["no"]), thread_id=thread_id,
            time=from_epoch(data.get("time")),
            name=unescape(data.get("name") or ""),
            trip=data.get("trip"),
            text=data.get("com") or "",
            subject=unescape(data["sub"]) if data.get("sub") else None,
            attachments=self._attachments(board, thread_id, data),
            attachment_deleted=data.get("filedeleted") == 1 or data.get("ext") == "deleted",
            poster_id=data.get("id"),
            capcode=data.get("capcode"),
            email=data.get("email"),
            flag=self._flag(data),
            span_format=self.span_format,
        )

    # --- API -------------------------------------------------------------
    def get_boards(self):
        data = net.get_json(f"{self.root}/boards.json")
        boards = data["boards"] if isinstance(data, dict) else data
        return [Board(name=b["board"], title=unescape(b.get("title") or ""),
                      is_worksafe=b.get("ws_board", 1) == 1,
                      max_image_size_bytes=self.max_upload,
                      files_per_post=self.files_per_post) for b in boards]

    def get_catalog(self, board):
        pages = net.get_json(f"{self.root}/{board}/catalog.json")
        threads = []
        for page in pages:
            for td in page.get("threads") or []:
                op = self.make_post(board, int(td["no"]), td)
                p = page.get("page")
                threads.append(Thread(
                    board=board, id=op.id, time=op.time, posts=[op],
                    title=op.subject, attachments=op.attachments,
                    reply_count=td.get("replies") or 0,
                    image_count=(td.get("images") or 0) + (td.get("omitted_images") or 0),
                    is_sticky=td.get("sticky") == 1, is_locked=td.get("locked") == 1,
                    current_page=None if p is None else p + 1,
                ))
        return threads

    def get_thread(self, board, thread_id):
        data = net.get_json(f"{self.root}/{board}/{self.res}/{thread_id}.json")
        posts = [self.make_post(board, thread_id, p) for p in data.get("posts") or []]
        if not posts:
            raise net.HTTPError(404, self.web_url(board, thread_id))
        first = data["posts"][0]
        t = Thread(
            board=board, id=thread_id, time=posts[0].time, posts=posts,
            title=posts[0].subject, attachments=posts[0].attachments,
            reply_count=len(posts) - 1,
            image_count=sum(len(p.attachments) for p in posts[1:]),
            is_sticky=first.get("sticky") == 1, is_locked=first.get("locked") == 1,
        )
        return self.finish_thread(t)
