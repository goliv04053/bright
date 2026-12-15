# SPDX-License-Identifier: GPL-3.0-or-later
"""vichan / lainchan JSON API (lib/sites/lainchan.dart)."""
from __future__ import annotations

from html import unescape

import json
import re
import time
from difflib import SequenceMatcher

from .. import net
from ..models import Attachment, AttachmentType, Board, Flag, Post, Thread
from ..posting import (CaptchaNeeded, DraftPost, PostFailed, PostReceipt, TextQuestion, WebPostingRequired,
                       post_form, random_password)
from ..spans import find_all, parse_html, plain_text
from .base import Site, attachment_type, from_epoch
from ..i18n import _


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
        self.sys_url = data.get("sysUrl") or self.base_url
        self.turnstile_key = data.get("turnstileSiteKey")

    def extra_headers(self, host=None) -> dict:
        return {}

    def captcha_request(self, board, thread_id):
        """A captcha the app can show itself (posting.ImageCaptcha…), or None."""
        return None

    def posting_fields(self, draft, fields):
        """Last chance for a variant to add its own form fields."""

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
        data = net.get_json(f"{self.root}/boards.json", headers=self.extra_headers())
        boards = data["boards"] if isinstance(data, dict) else data
        return [Board(name=b["board"], title=unescape(b.get("title") or ""),
                      is_worksafe=b.get("ws_board", 1) == 1,
                      max_image_size_bytes=self.max_upload,
                      files_per_post=self.files_per_post) for b in boards]

    def get_catalog(self, board):
        pages = net.get_json(f"{self.root}/{board}/catalog.json", headers=self.extra_headers())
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
        data = net.get_json(f"{self.root}/{board}/{self.res}/{thread_id}.json", headers=self.extra_headers())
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

    # --- posting (submitPost in lainchan.dart) -------------------------------
    supports_posting = True

    def post_url(self) -> str:
        return f"https://{self.sys_url}{self.base_path}/post.php"

    def submit_post(self, draft: DraftPost, answers: dict | None = None) -> PostReceipt:
        answers = answers or {}
        if self.turnstile_key:
            raise WebPostingRequired(_("This site uses Cloudflare Turnstile"))
        referer = self.web_url(draft.board, draft.thread_id) if draft.thread_id else \
            f"{self.root}/{draft.board}/index.html"
        page = net.get_text(referer, headers=self.extra_headers())
        doc = parse_html(page)
        forms = find_all(doc, lambda n: n.tag == "form" and n.attrs.get("name") == "post")
        form = forms[0] if forms else doc
        fields = {}
        for n in find_all(form, lambda n: (n.tag == "input" and n.attrs.get("type", "text") in
                                           ("text", "submit", "hidden")) or n.tag == "textarea"):
            name = n.attrs.get("name")
            if name:
                fields[name] = n.attrs.get("value", "") if n.tag == "input" else n.inner_text()
        if find_all(form, lambda n: "data-sitekey" in n.attrs or
                    any(c in n.classes for c in ("g-recaptcha", "h-captcha", "cf-turnstile"))):
            raise WebPostingRequired(_("The site asks for a captcha that only works in a browser"))
        spam = find_all(form, lambda n: n.tag == "input" and n.attrs.get("name") == "simple_spam")
        if spam:
            if "simple_spam" not in answers:
                question = self._simple_spam_question(form) or _("Answer the anti-spam question")
                raise CaptchaNeeded(TextQuestion(question, "simple_spam"))
            fields["simple_spam"] = answers["simple_spam"]
        last_known = None
        if draft.thread_id:
            ids = [int(m) for m in re.findall(r'id="(?:reply|op)_(\d+)"', page)]
            last_known = max(ids) if ids else None
        password = random_password()
        fields.update(body=draft.text, password=password)
        if draft.thread_id:
            fields["thread"] = str(draft.thread_id)
        if draft.subject:
            fields["subject"] = draft.subject
        if draft.name:
            fields["name"] = draft.name
        if draft.options:
            fields["email"] = draft.options
        files = {}
        if len(draft.files) == 1:
            files["file"] = draft.files[0]
            if draft.files[0].spoiler:
                fields["spoiler"] = "on"
        else:
            for i, f in enumerate(draft.files):
                key = "file" if i == 0 else f"file{i + 1}"
                files[key] = f
                if f.spoiler:
                    fields[f"{key}-spoilered"] = "true"
        if "doPost" in (form.attrs.get("onsubmit") or ""):
            fields["json_response"] = "1"
        captcha = self.captcha_request(draft.board, draft.thread_id)
        if captcha is not None:
            if captcha.field not in answers:
                raise CaptchaNeeded(captcha)
        fields.update({k: v for k, v in answers.items() if k != "simple_spam"})
        self.posting_fields(draft, fields)
        started = time.time() - 5
        resp = post_form(self.post_url(), fields, files, headers={
            "Origin": f"https://{self.base_url}", "Referer": referer, **self.extra_headers()})
        return self._parse_post_response(draft, resp, password, started, last_known)

    @staticmethod
    def _simple_spam_question(form) -> str | None:
        for n in find_all(form, lambda n: n.tag == "tr"):
            if find_all(n, lambda m: m.tag == "input" and m.attrs.get("name") == "simple_spam"):
                th = find_all(n, lambda m: m.tag == "th")
                if th:
                    return th[0].inner_text().strip()
        return None

    def _parse_post_response(self, draft, resp, password, started, last_known) -> PostReceipt:
        if resp.redirected:
            digits = re.findall(r"\d+", re.sub(r"^https?://[^/]+", "", resp.url))
            if digits:
                pid = int(digits[-1])
                if draft.thread_id is None or pid > draft.thread_id:
                    return PostReceipt(draft.board, draft.thread_id or pid, pid, password)
        try:
            data = json.loads(resp.body)
        except ValueError:
            data = None
        if isinstance(data, dict):
            if data.get("error"):
                raise PostFailed(str(data["error"]))
            if data.get("id") is not None:
                pid = int(data["id"])
                return PostReceipt(draft.board, draft.thread_id or pid, pid, password)
        doc = parse_html(resp.body)
        ban = find_all(doc, lambda n: "ban" in n.classes)
        if ban:
            raise PostFailed(_("Banned: {reason}").format(reason=ban[0].inner_text().strip()))
        h2 = find_all(doc, lambda n: n.tag == "h2")
        title = find_all(doc, lambda n: n.tag == "title")
        if resp.status >= 400 or (title and title[0].inner_text().strip() == "Error" and h2):
            raise PostFailed(h2[0].inner_text().strip() if h2 else _("HTTP error {status}").format(status=resp.status))
        if find_all(doc, lambda n: "data-sitekey" in n.attrs):
            raise WebPostingRequired(_("The site asked for an extra captcha"))
        pid = self._find_new_post_id(draft, started, last_known)
        return PostReceipt(draft.board, draft.thread_id or pid, pid, password)

    def _find_new_post_id(self, draft, started, last_known, tries=20, delay=2.0) -> int:
        def similar(a, b):
            return SequenceMatcher(None, a.strip(), b.strip()).ratio() > 0.9

        time.sleep(0.5)
        for _attempt in range(tries):
            if draft.thread_id is None:
                for t in self.get_catalog(draft.board):
                    if (t.title or "") == (draft.subject or "") and t.time.timestamp() >= started and \
                            similar(plain_text(self.spans(t.op)), draft.text):
                        return t.id
            else:
                for p in self.get_thread(draft.board, draft.thread_id).posts:
                    newer = p.id > last_known if last_known else p.time.timestamp() >= started
                    if newer and similar(plain_text(self.spans(p)), draft.text):
                        return p.id
            time.sleep(delay)
        raise PostFailed(_("The post was sent, but its number was not found in the thread"))

    def delete_post(self, board, thread_id, post_id, password, file_only=False):
        """vichan's delete form (the "Apagar" box at the bottom of every page)."""
        fields = {"board": board, f"delete_{post_id}": "on", "password": password, "delete": "Delete",
                  "reason": ""}
        if file_only:
            fields["file"] = "on"
        resp = post_form(self.post_url(), fields, {}, headers={
            "Origin": f"https://{self.base_url}", "Referer": self.web_url(board, thread_id)})
        doc = parse_html(resp.body)
        title = find_all(doc, lambda n: n.tag == "title")
        h2 = find_all(doc, lambda n: n.tag == "h2")
        if resp.status >= 400 or (title and title[0].inner_text().strip() == "Error" and h2):
            raise PostFailed(h2[0].inner_text().strip() if h2 else _("HTTP error {status}").format(status=resp.status))
        return True
