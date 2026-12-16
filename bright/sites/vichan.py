# SPDX-License-Identifier: GPL-3.0-or-later
"""The rest of the vichan family: lainchan_org, wizchan, lainchan2, frenschan,
erischan, soyjak and 8kun (lib/sites/lainchan_org.dart, wizchan.dart,
lainchan2.dart, frenschan.dart, erischan.dart, soyjak.dart, 8kun.dart)."""
from __future__ import annotations

import base64
import json
import random
import re
from html import unescape
from urllib.parse import urljoin

from .. import net
from ..models import Board, Flag
from ..posting import ImageCaptcha, WebPostingRequired
from ..spans import find_all, parse_html
from .lainchan import SiteLainchan
from ..i18n import _


class SiteLainchanOrg(SiteLainchan):
    """Like lainchan, but the board list comes from the page's .boardlist."""
    type = "lainchan_org"

    def __init__(self, key, data):
        super().__init__(key, data)
        self.boards_path = data.get("boardsPath", "/")

    def get_boards(self):
        html = net.get_text(f"https://{self.base_url}{self.base_path}{self.boards_path}", headers=self.extra_headers())
        doc = parse_html(html)
        boards, seen = [], set()
        for a in find_all(doc, lambda n: n.tag == "a" and "title" in n.attrs and "/" in n.attrs.get("href", "")):
            if not any("boardlist" in p.classes for p in a.ancestors()):
                continue
            href = a.attrs["href"].replace(self.base_path, "", 1)
            parts = href.split("/")
            name = parts[1] if len(parts) > 1 else ""
            if not name or name in seen:
                continue
            seen.add(name)
            boards.append(Board(name=name, title=unescape(a.attrs["title"]), is_worksafe=False,
                                max_image_size_bytes=self.max_upload or 25000000,
                                files_per_post=self.files_per_post))
        return boards


class SiteWizchan(SiteLainchanOrg):
    type = "wizchan"
    image_thumbnail_ext = None

    def __init__(self, key, data):
        super().__init__(key, data)
        self.default_username = data.get("defaultUsername", "Anonymage")
        self.files_per_post = 3


class SiteLainchan2(SiteLainchanOrg):
    """Configurable vichan: board list in the config, odd thumbnail paths and
    flags read from the HTML when the JSON is missing them."""
    type = "lainchan2"

    def __init__(self, key, data):
        super().__init__(key, data)
        if "imageThumbnailExtension" in data:
            self.image_thumbnail_ext = data["imageThumbnailExtension"]
        self.res = data.get("res", "res")
        self.config_boards = data.get("boards")
        self.boards_with_html_flags = data.get("boardsWithHtmlOnlyFlags") or []
        self.additional_cookies = data.get("additionalCookies") or {}

    def extra_headers(self, host=None):
        cookie = self.additional_cookies.get(host or self.base_url)
        return {"Cookie": cookie} if cookie else {}

    def get_boards(self):
        if self.config_boards:
            return [Board(name=b["name"], title=b.get("title", ""), is_worksafe=bool(b.get("isWorksafe")),
                          files_per_post=b.get("filesPerPost") or self.files_per_post,
                          max_image_size_bytes=self.max_upload) for b in self.config_boards]
        return super().get_boards()

    @staticmethod
    def _fix_url(base, src):
        return urljoin(base, src) if src else src

    def get_catalog(self, board):
        threads = super().get_catalog(board)
        if self.image_thumbnail_ext != "":
            return threads
        page = f"{self.root}/{board}/catalog.html"
        doc = parse_html(net.get_text(page, headers=self.extra_headers()))
        srcs = [n.attrs.get("src", "") for n in find_all(doc, lambda n: n.tag == "img" and "thread-image" in n.classes)]
        for a in (a for t in threads for a in t.attachments):
            src = next((s for s in srcs if a.id in s), None)
            if src:
                a.thumbnail_url = self._fix_url(page, src)
        return threads

    def get_thread(self, board, thread_id):
        t = super().get_thread(board, thread_id)
        if self.image_thumbnail_ext != "" and board not in self.boards_with_html_flags:
            return t
        page = self.web_url(board, thread_id)
        doc = parse_html(net.get_text(page, headers=self.extra_headers()))
        srcs = [n.attrs.get("src", "") for n in find_all(doc, lambda n: n.tag == "img" and "post-image" in n.classes)]
        for a in (a for p in t.posts for a in p.attachments):
            src = next((s for s in srcs if a.id in s), None)
            if src:
                a.thumbnail_url = self._fix_url(page, src)
        by_id = {p.id: p for p in t.posts}
        for img in find_all(doc, lambda n: n.tag == "img" and "flag" in n.classes):
            post_div = next((p for p in img.ancestors() if p.tag == "div" and "post" in p.classes), None)
            if post_div is None:
                continue
            m = re.search(r"(\d+)$", post_div.attrs.get("id", ""))
            post = by_id.get(int(m.group(1))) if m else None
            if post is not None and post.flag is None:
                post.flag = Flag(img.attrs.get("alt") or "?", self._fix_url(page, img.attrs.get("src")))
        return t


class SiteFrenschan(SiteLainchan2):
    type = "frenschan"

    def __init__(self, key, data):
        data = {"imageThumbnailExtension": "", "faviconPath": "/favicon.ico", **data}
        super().__init__(key, data)
        self.default_username = "Fren"
        self.files_per_post = 1

    def captcha_request(self, board, thread_id):
        url = f"https://{self.base_url}/securimage.php?mode=get&extra=abcdefghijklmnopqrstuvwxyz"

        def fetch():
            data = json.loads(net.get_text(url, headers=self.extra_headers()))
            if data.get("error"):
                raise RuntimeError(data["error"])
            m = re.search(r"base64,([^\"]+)", data.get("captchahtml") or "")
            if not m:
                raise RuntimeError(_("The site did not send the captcha image"))
            return base64.b64decode(m.group(1)), {"captcha_cookie": data["cookie"]}

        return ImageCaptcha(fetch=fetch, field="captcha_text", question=_("Type the text in the image"))


class SiteErischan(SiteLainchan2):
    type = "erischan"

    def __init__(self, key, data):
        data = {"imageThumbnailExtension": "", "maxUploadSizeBytes": 10000000, **data}
        super().__init__(key, data)
        self.default_username = ""
        self.files_per_post = 5

    def captcha_request(self, board, thread_id):
        def fetch():
            url = f"https://{self.base_url}/captcha.php?{random.random()}="
            return net.get_bytes(url, headers=self.extra_headers()), {}
        return ImageCaptcha(fetch=fetch, field="captcha", question=_("Type the text in the image"))


class SiteSoyjak(SiteLainchan2):
    type = "soyjak"
    span_format = "lainchan"

    def __init__(self, key, data):
        data = {"res": "thread", "faviconPath": "/favicon.ico", **data}
        data.pop("imageThumbnailExtension", None)
        super().__init__(key, data)
        self.image_thumbnail_ext = None
        self.default_username = "Chud"
        self.files_per_post = 4

    def submit_post(self, draft, answers=None):
        # McCaptcha plus a WebAssembly integrity check: only the site's page can do it
        raise WebPostingRequired(_("This site uses a captcha and a check that only run on its own page"))


class Site8Kun(SiteLainchan2):
    type = "8kun"

    def __init__(self, key, data):
        super().__init__(key, data)
        self.sys_url = data.get("sysUrl") or self.base_url
        self.max_upload = data.get("maxUploadSizeBytes") or 16000000
        self.files_per_post = 5

    def attachment_url(self, board, filename):
        return f"https://{self.image_url}/file_store/{filename}"

    def thumbnail_url(self, board, filename):
        return f"https://{self.image_url}/file_store/thumb/{filename}"

    def _flag(self, data):
        if data.get("country") and data.get("country_name"):
            return Flag(data["country_name"],
                        f"https://{self.image_url}{self.base_path}/static/flags/{data['country'].lower()}.png")
        return None

    def get_boards(self):
        data = net.get_json(f"https://{self.sys_url}/board-search.php")
        out = []
        for name, b in (data.get("boards") or {}).items():
            out.append(Board(name=name, title=b.get("title") or "", is_worksafe=b.get("sfw") == 1,
                             files_per_post=self.files_per_post, max_image_size_bytes=self.max_upload))
        return out

    def posting_fields(self, draft, fields):
        fields["domain_name_post"] = self.base_url
        fields["tor"] = "null"
