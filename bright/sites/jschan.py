# SPDX-License-Identifier: GPL-3.0-or-later
"""jschan (lib/sites/jschan.dart)."""
from __future__ import annotations

import hashlib
import json
import time
from datetime import datetime, timezone
from pathlib import Path

from .. import net
from ..models import Attachment, AttachmentType, Board, Flag, Post, Thread
from ..posting import (CaptchaNeeded, GridCaptcha, ImageCaptcha, PostFailed, PostReceipt, WebPostingRequired,
                       post_form, random_password)
from ..spans import parse_html
from .base import Site
from ..i18n import _


class SiteJsChan(Site):
    type = "jschan"
    span_format = "jschan"
    res = "thread"

    def __init__(self, key, data):
        super().__init__(key, data)
        self.base_url = data["baseUrl"]
        self.image_url = data.get("imageUrl") or self.base_url
        self.default_username = data.get("defaultUsername", "Anonymous")
        self.favicon_path = data.get("faviconPath", "/favicon.ico")
        self.posting_captcha = data.get("postingCaptcha", "grid")
        self.deleting_captcha = data.get("deletingCaptcha", "grid")
        self.bypass_captcha = data.get("bypassCaptcha", "grid")
        self.grid_question = data.get("gridCaptchaQuestion") or _("Select the filled-in icons")
        self.text_question = data.get("textCaptchaQuestion") or _("Type the text in the image")
        self.files_per_post = 5
        self.max_upload = 40000000

    # --- identity ------------------------------------------------------------
    @property
    def icon_url(self):
        return f"https://{self.base_url}{self.favicon_path}"

    def format_board(self, board):
        return _("All") if board == "" else f"/{board}/"

    def web_url(self, board, thread_id=None, post_id=None):
        if thread_id is None:
            return f"https://{self.base_url}/{board}/"
        return f"https://{self.base_url}/{board}/thread/{thread_id}.html" + (f"#{post_id}" if post_id else "")

    # --- reading -------------------------------------------------------------
    def get_boards(self):
        out, page, max_page, total = [], 1, 1, 0
        while page <= max_page:
            data = net.get_json(f"https://{self.base_url}/boards.json?page={page}",
                                headers={"Cache-Control": "no-cache", "Pragma": "no-cache"})
            max_page = data.get("maxPage") or 1
            for b in data.get("boards") or []:
                if b.get("webring"):
                    continue
                total += b.get("sequence_value") or 0
                st = b.get("settings") or {}
                out.append(Board(name=b["_id"], title=st.get("name") or "", is_worksafe=bool(st.get("sfw")),
                                 max_image_size_bytes=self.max_upload, files_per_post=5))
            page += 1
            if page <= max_page and net._fixture_path("https://x/") is None:
                time.sleep(2)       # the server caches pages badly; Chance waits too
        out.insert(0, Board(name="", title=_("Everything on {site}").format(site=self.name), is_worksafe=False,
                            max_image_size_bytes=self.max_upload, files_per_post=5))
        return out

    def _post(self, p) -> Post:
        board = p["board"]
        pid = int(p["postId"])
        tid = int(p.get("thread") or pid)
        atts = []
        for f in p.get("files") or []:
            geo = (f.get("geometryString") or "").split("x")
            w = int(geo[0]) if len(geo) == 2 and geo[0].isdigit() else None
            h = int(geo[1]) if len(geo) == 2 and geo[1].isdigit() else None
            ext = f.get("extension") or ""
            kind = {".webm": AttachmentType.WEBM, ".mp4": AttachmentType.MP4,
                    ".mp3": AttachmentType.MP3}.get(ext, AttachmentType.IMAGE)
            atts.append(Attachment(
                board=board, id=f.get("filename") or f["hash"], type=kind, ext=ext,
                filename=f.get("originalFilename") or "",
                url=f"https://{self.image_url}/file/{f['hash']}{ext}",
                thumbnail_url=f"https://{self.image_url}/file/thumb/{f['hash']}{f.get('thumbextension') or '.jpg'}",
                md5=f.get("hash") or "", width=w, height=h, size_in_bytes=f.get("size"),
                spoiler=bool(f.get("spoiler") if f.get("spoiler") is not None else p.get("spoiler")),
                thread_id=tid))
        country = p.get("country") or {}
        flag = None
        if country.get("code") and country.get("name"):
            flag = Flag(country["name"], f"https://{self.base_url}/file/flags/{country['code'].lower()}.png")
        return Post(
            board=board, id=pid, thread_id=tid,
            time=datetime.fromtimestamp((p.get("u") or 0) / 1000, tz=timezone.utc),
            name=p.get("name") or self.default_username,
            trip=p.get("tripcode"),
            text=p.get("message") or "",
            subject=p.get("subject") or None,
            attachments=atts,
            poster_id=p.get("userId"),
            capcode=(p.get("capcode") or "").replace("## ", "") or None,
            email=p.get("email"),
            flag=flag,
            span_format=self.span_format,
        )

    def _thread(self, d) -> Thread:
        op = self._post(d)
        posts = [op] + [self._post(r) for r in d.get("replies") or []]
        return Thread(board=op.board, id=op.thread_id, time=op.time, posts=posts,
                      title=d.get("subject") or None, attachments=op.attachments,
                      reply_count=d.get("replyposts") or 0, image_count=d.get("replyfiles") or 0,
                      is_sticky=bool(d.get("sticky")), is_locked=bool(d.get("locked")))

    def get_catalog(self, board):
        if board == "":
            data = net.get_json(f"https://{self.base_url}/catalog.json")
            items = data.get("threads") or []
        else:
            items = net.get_json(f"https://{self.base_url}/{board}/catalog.json")
        return [self._thread(t) for t in items]

    def get_thread(self, board, thread_id):
        t = self._thread(net.get_json(f"https://{self.base_url}/{board}/thread/{thread_id}.json"))
        t.reply_count = len(t.posts) - 1
        t.image_count = sum(len(p.attachments) for p in t.posts[1:])
        return self.finish_thread(t)

    # --- captchas --------------------------------------------------------------
    def _captcha(self, kind):
        if kind == "none":
            return None
        if kind.startswith("hcaptcha:"):
            raise WebPostingRequired(_("This site uses hCaptcha"))

        def fetch():
            data, final = net.fetch(f"https://{self.base_url}/captcha")
            name = final.rstrip("/").split("/")[-1]
            cid = name.split(".")[0] if "." in name else name
            return data, {"captchaid": cid}
        if kind == "text":
            return ImageCaptcha(fetch=fetch, field="captcha", question=self.text_question)
        return GridCaptcha(fetch=fetch, field="captcha", question=self.grid_question)

    @staticmethod
    def _captcha_value(answers):
        v = answers.get("captcha")
        return sorted(v) if isinstance(v, (list, set, tuple)) else v

    @staticmethod
    def _error(data) -> str:
        parts = [data.get("error"), *(data.get("errors") or []), data.get("message"), *(data.get("messages") or [])]
        msg = ", ".join(str(p) for p in parts if p)
        title = data.get("title") or _("Error")
        return f"{title}: {msg}" if msg else title

    # --- posting ---------------------------------------------------------------
    supports_posting = True

    def web_form_fields(self, draft):
        return {"name": draft.name, "email": draft.options, "subject": draft.subject, "message": draft.text}

    def submit_post(self, draft, answers=None):
        answers = dict(answers or {})
        req = self._captcha(self.posting_captcha)
        if answers.get("bypass_done") is None and req is not None and "captcha" not in answers:
            raise CaptchaNeeded(req)
        password = random_password(28)
        fields = {
            "thread": str(draft.thread_id) if draft.thread_id else None,
            "name": draft.name, "email": draft.options,
            "subject": draft.subject or None,
            "message": draft.text, "postpassword": password,
        }
        if draft.files:
            fields["spoiler"] = [hashlib.sha256(Path(f.path).read_bytes()).hexdigest()
                                 for f in draft.files if f.spoiler] or None
        if "captcha" in answers:
            fields["captcha"] = self._captcha_value(answers)
        headers = {"Accept": "*/*", "Referer": self.web_url(draft.board, draft.thread_id), "X-Using-XHR": "true"}
        if answers.get("captchaid"):
            headers["Cookie"] = f"captchaid={answers['captchaid']}"
        resp = post_form(f"https://{self.base_url}/forms/board/{draft.board}/post", fields,
                         {"file": list(draft.files)} if draft.files else {}, headers=headers)
        try:
            data = json.loads(resp.body)
        except ValueError:
            raise PostFailed(_("Unexpected answer from the site (HTTP {status})").format(status=resp.status)) from None
        if data.get("postId") is not None:
            pid = int(data["postId"])
            return PostReceipt(draft.board, draft.thread_id or pid, pid, password)
        link = (data.get("link") or {}).get("href")
        if link and "bypass" in (data.get("message") or ""):
            breq = self._captcha(self.bypass_captcha)
            if breq is None:
                raise PostFailed(self._error(data))
            if "bypass_captcha" not in answers:
                breq.field = "bypass_captcha"
                raise CaptchaNeeded(breq)
            h = {"Origin": f"https://{self.base_url}", "Referer": self.web_url(draft.board, draft.thread_id)}
            if answers.get("captchaid"):
                h["Cookie"] = f"captchaid={answers['captchaid']}"
            post_form(f"https://{self.base_url}/forms/blockbypass",
                      {"captcha": self._captcha_value({"captcha": answers["bypass_captcha"]})}, {},
                      headers=h, urlencoded=True, follow=False)
            answers.pop("bypass_captcha")
            answers["bypass_done"] = True
            return self.submit_post(draft, answers)
        raise PostFailed(self._error(data))

    def delete_post(self, board, thread_id, post_id, password, file_only=False):
        if self.deleting_captcha != "none":
            raise PostFailed(_("Deleting on this site needs a captcha; use the site's page"))
        fields = {"checkedposts": str(post_id), "hide_name": "1", "report_reason": "", "postpassword": password}
        fields["unlink_file" if file_only else "delete"] = "1"
        resp = post_form(f"https://{self.base_url}/forms/board/{board}/actions", fields, {},
                         headers={"Accept": "*/*", "Referer": self.web_url(board, thread_id)}, urlencoded=True)
        try:
            data = json.loads(resp.body)
            title = data.get("title")
        except ValueError:
            data = None
            t = parse_html(resp.body).select_one("title")
            title = t.inner_text().strip() if t else None
        if title not in ("Success", "Sucesso"):
            raise PostFailed(self._error(data) if data else (title or f"HTTP {resp.status}"))
        return True
