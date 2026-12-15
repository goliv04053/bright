# SPDX-License-Identifier: GPL-3.0-or-later
"""LynxChan and 8chan.moe (lib/sites/lynxchan.dart, 8chan.dart)."""
from __future__ import annotations

import hashlib
import json
import mimetypes
import re
import time
from datetime import datetime
from pathlib import Path

from .. import net
from ..models import Attachment, Board, Flag, Post, Thread
from ..posting import ImageCaptcha, CaptchaNeeded, PostFailed, PostReceipt, WebPostingRequired, post_form, random_password
from ..spans import parse_html
from .base import Site, attachment_type
from ..i18n import _

_LINK_RE = re.compile(r"^/([^/]+)/ - (.*)$")


def _int(v):
    if isinstance(v, int):
        return v
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def _time(s) -> datetime:
    return datetime.fromisoformat(str(s).replace("Z", "+00:00"))


class SiteLynxchan(Site):
    type = "lynxchan"
    span_format = "lynxchan"
    res = "res"

    def __init__(self, key, data):
        super().__init__(key, data)
        self.base_url = data["baseUrl"]
        self.image_url = self.base_url
        self.default_username = data.get("defaultUsername", "Anonymous")
        self.config_boards = data.get("boards")
        self.has_paged_catalog = data.get("hasPagedCatalog", True)
        self.files_per_post = data.get("filesPerPost") or 5
        self.max_upload = data.get("maxUploadSizeBytes")
        self.board_info: dict[str, dict] = {}

    @property
    def icon_url(self):
        return f"https://{self.base_url}/favicon.ico"

    def web_url(self, board, thread_id=None, post_id=None):
        url = f"https://{self.base_url}/{board}/"
        if thread_id is not None:
            url += f"res/{thread_id}.html" + (f"#{post_id}" if post_id else "")
        return url

    def _headers(self, referer=None):
        return {"Referer": referer or f"https://{self.base_url}/"}

    # --- boards --------------------------------------------------------------
    def get_boards(self):
        if self.config_boards:
            return [Board(name=b["name"], title=b.get("title", ""), is_worksafe=bool(b.get("isWorksafe")),
                          files_per_post=b.get("filesPerPost") or self.files_per_post,
                          max_image_size_bytes=self.max_upload) for b in self.config_boards]
        doc = parse_html(net.get_text(f"https://{self.base_url}/boards.js", headers=self._headers()))
        out = []
        cells = doc.select("#divBoards .boardsCell") or doc.select("#divBoards tr")
        for cell in cells:
            col = cell.select_one("span") or cell.select_one("td")
            link = col.select_one(".linkBoard") if col else None
            m = _LINK_RE.match(link.inner_text().strip()) if link else None
            if not m:
                continue
            out.append(Board(name=m.group(1), title=m.group(2), is_worksafe=col.select_one(".indicatorSfw") is not None,
                             max_image_size_bytes=self.max_upload or 32000000, files_per_post=self.files_per_post))
        return out

    def _update_board_info(self, board, data):
        info = {"captchaMode": data.get("captchaMode") or 0, "maxFileCount": data.get("maxFileCount"),
                "pageCount": data.get("pageCount")}
        size = str(data.get("maxFileSize") or "")
        m = re.match(r"([\d.]+)\s*([kKmM])", size)
        if m:
            info["maxFileSize"] = round(float(m.group(1)) * (1024 * 1024 if m.group(2).lower() == "m" else 1024))
        self.board_info[board] = info

    def board_details(self, board) -> dict:
        if board not in self.board_info:
            try:
                self._update_board_info(board, net.get_json(f"https://{self.base_url}/{board}/1.json",
                                                            headers=self._headers()))
            except Exception:  # noqa: BLE001
                self.board_info[board] = {"captchaMode": 0}
        return self.board_info[board]

    # --- parsing ---------------------------------------------------------------
    def _flag(self, d):
        if d.get("flag") and d.get("flagName"):
            return Flag(d["flagName"], f"https://{self.base_url}{d['flag']}")
        code = d.get("flagCode")
        if isinstance(code, str) and code.startswith("-"):
            return Flag("", f"https://{self.base_url}/.static/flags/{code.split('-')[1]}.png")
        return None

    def _attachment(self, board, thread_id, f, override_id=None):
        path = f["path"]
        thumb = f.get("thumb") or path
        spoiler = thumb.startswith("/spoiler.") or thumb == f"/{board}/custom.spoiler"
        thumb_url = f"https://{self.image_url}{thumb}"
        if spoiler:
            m = re.match(r"^/\.media/([0-9a-f]+)\.[^.]+$", path)
            if m:
                thumb_url = f"https://{self.image_url}/.media/t_{m.group(1)}"
        ext = "." + path.rsplit(".", 1)[-1] if "." in path.rsplit("/", 1)[-1] else ""
        if not ext and f.get("mime"):
            ext = mimetypes.guess_extension(f["mime"]) or ""
        return Attachment(board=board, id=override_id or path, type=attachment_type(ext), ext=ext,
                          filename=f.get("originalName") or path.rsplit("/", 1)[-1],
                          url=f"https://{self.image_url}{path}", thumbnail_url=thumb_url, md5="",
                          width=_int(f.get("width")), height=_int(f.get("height")),
                          size_in_bytes=f.get("size"), spoiler=spoiler, thread_id=thread_id)

    def _post(self, board, thread_id, pid, d) -> Post:
        return Post(
            board=board, id=pid, thread_id=thread_id, time=_time(d["creation"]),
            name=d.get("name") or self.default_username, trip=None,
            text=d.get("markdown") or "", subject=d.get("subject") or None,
            attachments=[self._attachment(board, thread_id, f, f"{pid}-{i}-{f['path']}")
                         for i, f in enumerate(d.get("files") or [])],
            poster_id=d.get("id"), capcode=d.get("signedRole"), email=d.get("email"),
            flag=self._flag(d), span_format=self.span_format)

    def _catalog_thread(self, board, d) -> Thread:
        tid = int(d["threadId"])
        op = self._post(board, tid, tid, d)
        op.attachments = [self._attachment(board, tid, f) for f in d.get("files") or []]
        replies = [self._post(board, tid, int(p["postId"]), p) for p in d.get("posts") or []]
        omitted = d.get("omittedPosts") or d.get("ommitedPosts") or 0
        rc = d.get("postCount") if d.get("postCount") is not None else omitted + len(replies)
        ic = d.get("fileCount") if d.get("fileCount") is not None else \
            (d.get("omittedFiles") or 0) + sum(len(p.attachments) for p in replies)
        return Thread(board=board, id=tid, time=op.time, posts=[op, *replies], title=d.get("subject") or None,
                      attachments=op.attachments, reply_count=rc, image_count=ic, is_sticky=bool(d.get("pinned")),
                      is_locked=bool(d.get("locked")), current_page=d.get("page"))

    # --- reading -------------------------------------------------------------------
    def get_catalog(self, board):
        if self.has_paged_catalog:
            threads, page = [], 1
            while True:
                try:
                    data = net.get_json(f"https://{self.base_url}/{board}/{page}.json", headers=self._headers())
                except net.HTTPError as e:
                    if e.status == 404 and page > 1:
                        break
                    raise
                self._update_board_info(board, data)
                for d in data.get("threads") or []:
                    t = self._catalog_thread(board, d)
                    t.current_page = page
                    threads.append(t)
                if page >= (data.get("pageCount") or 1) or page >= 10:
                    break
                page += 1
            return threads
        data = net.get_json(f"https://{self.base_url}/{board}/catalog.json",
                            headers=self._headers(f"https://{self.base_url}/{board}/catalog.html"))
        return [self._catalog_thread(board, d) for d in data]

    def get_thread(self, board, thread_id):
        d = net.get_json(f"https://{self.base_url}/{board}/res/{thread_id}.json", headers=self._headers())
        op = self._post(board, thread_id, thread_id, d)
        posts = [op] + [self._post(board, thread_id, int(p["postId"]), p) for p in d.get("posts") or []]
        t = Thread(board=board, id=thread_id, time=op.time, posts=posts, title=d.get("subject") or None,
                   attachments=op.attachments, reply_count=len(posts) - 1,
                   image_count=sum(len(p.attachments) for p in posts[1:]),
                   is_sticky=bool(d.get("pinned")), is_locked=bool(d.get("locked")),
                   is_archived=bool(d.get("archived")))
        return self.finish_thread(t)

    # --- posting -------------------------------------------------------------------
    supports_posting = True

    def web_form_fields(self, draft):
        return {"name": draft.name, "email": draft.options, "subject": draft.subject, "message": draft.text,
                "fieldName": draft.name, "fieldEmail": draft.options, "fieldSubject": draft.subject,
                "fieldMessage": draft.text}

    def captcha_request(self, board, thread_id):
        mode = self.board_details(board).get("captchaMode") or 0
        if mode == 0 or (mode == 1 and thread_id is not None):
            return None

        def fetch():
            url = f"https://{self.base_url}/captcha.js?boardUri={board}&d={int(time.time())}"
            data, final = net.fetch(url, headers=self._headers(self.web_url(board, thread_id)))
            cid = net.cookie_value(self.base_url, "captchaid")
            if not cid:
                cid = final.rstrip("/").split("/")[-1].split(".")[0]
            if data[:1] in (b"{", b"[") :
                info = json.loads(data)
                if isinstance(info.get("error"), dict):
                    raise RuntimeError(info["error"].get("message"))
            return data, {"captchaId": cid}
        return ImageCaptcha(fetch=fetch, field="captcha", question=_("Type the text in the image"))

    def submit_post(self, draft, answers=None):
        answers = answers or {}
        req = self.captcha_request(draft.board, draft.thread_id)
        if req is not None and "captcha" not in answers:
            raise CaptchaNeeded(req)
        password = random_password(8)
        referer = self.web_url(draft.board, draft.thread_id)
        hashes = [hashlib.sha256(Path(f.path).read_bytes()).hexdigest() for f in draft.files]
        present = []
        for h in hashes:
            try:
                r = net.get_json(f"https://{self.base_url}/checkFileIdentifier.js?json=1&identifier={h}",
                                 headers=self._headers(referer))
                present.append(r if isinstance(r, bool) else bool(r.get("data")))
            except Exception:  # noqa: BLE001
                present.append(False)
        fields = {
            "name": draft.name or None, "email": draft.options or None, "message": draft.text,
            "subject": draft.subject or None, "password": password, "boardUri": draft.board,
            "threadId": str(draft.thread_id) if draft.thread_id else None,
        }
        if "captcha" in answers:
            fields["captchaId"] = answers.get("captchaId")
            fields["captcha"] = answers["captcha"]
        if draft.files:
            fields["fileSha256"] = hashes
            fields["fileMime"] = [mimetypes.guess_type(f.send_name)[0] or "application/octet-stream"
                                  for f in draft.files]
            fields["fileSpoiler"] = ["spoiler" if f.spoiler else "" for f in draft.files]
            fields["fileName"] = [f.send_name for f in draft.files]
        upload = [f for f, p in zip(draft.files, present) if not p]
        path = "/replyThread.js" if draft.thread_id else "/newThread.js"
        resp = post_form(f"https://{self.base_url}{path}?json=1", fields, {"files": upload} if upload else {},
                         headers={"Referer": referer})
        try:
            data = json.loads(resp.body)
        except ValueError:
            doc = parse_html(resp.body)
            if resp.status != 200:
                err = doc.select_one("#errorLabel")
                raise PostFailed(err.inner_text().strip() if err else _("HTTP error {status}").format(status=resp.status)) from None
            link = doc.select_one("#linkRedirect")
            m = re.search(r"(\d+)\.html(?:#(\d+))?", link.attr("href") if link else "")
            if m:
                pid = int(m.group(2) or m.group(1))
                return PostReceipt(draft.board, draft.thread_id or pid, pid, password)
            t = doc.select_one("title")
            raise PostFailed(t.inner_text().strip() if t else _("Unknown error")) from None
        if data.get("status") != "ok":
            if data.get("status") == "bypassable":
                raise WebPostingRequired(_("The site asks for a verification block (block bypass)"))
            raise PostFailed(str(data.get("error") or data.get("data") or data))
        pid = int(data["data"])
        return PostReceipt(draft.board, draft.thread_id or pid, pid, password)

    def delete_post(self, board, thread_id, post_id, password, file_only=False):
        key = f"{board}-{post_id}" if post_id == thread_id else f"{board}-{thread_id}-{post_id}"
        fields = {"action": "delete", "password": password, "confirmation": "true", key: "true"}
        if file_only:
            fields["deleteUploads"] = "true"
        resp = post_form(f"https://{self.base_url}/contentActions.js?json=1", fields, {},
                         headers={"Referer": self.web_url(board, thread_id)}, urlencoded=True)
        try:
            data = json.loads(resp.body)
        except ValueError:
            raise PostFailed(_("Unexpected answer (HTTP {status})").format(status=resp.status)) from None
        d = data.get("data") if isinstance(data.get("data"), dict) else {}
        if data.get("status") == "ok" and (d.get("removedThreads", 0) + d.get("removedPosts", 0)) > 0:
            return True
        raise PostFailed(str(data.get("data") or data))


class Site8Chan(SiteLynxchan):
    """8chan.moe: LynxChan behind a proof-of-work firewall and a disclaimer page.
    Both are passed in the in-app browser (net.GatewayRequired)."""
    type = "8chan"
    gateway_markers = ("POWBlock", "Checking…", "disclaimer")
