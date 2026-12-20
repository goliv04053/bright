# SPDX-License-Identifier: GPL-3.0-or-later
"""4chan: the JSON API for reading and native posting (lib/sites/4chan.dart)."""
from __future__ import annotations

import re
import urllib.parse
from html import unescape

from .. import captcha4chan, net
from ..i18n import _
from ..posting import Chan4Captcha, CaptchaNeeded, PostFailed, PostReceipt, WebPostingRequired, post_form, random_password
from ..models import Attachment, AttachmentType, Board, Flag, Post, Thread
from .base import Site, attachment_type, from_epoch

DEFAULTS = {
    "name": "4chan",
    "baseUrl": "boards.4chan.org",
    "apiUrl": "a.4cdn.org",
    "imageUrl": "i.4cdn.org",
    "staticUrl": "s.4cdn.org",
    "sysUrl": "sys.4chan.org",
    # From Chance's site list (bright/data/sites.json); saved sites may lack them
    "captchaLetters": list("0123456789ADGHJKMNPRSTVWXY"),
    "captchaLettersRemap": {"B": "8", "F": "P", "U": "V", "Z": "2", "O": "0"},
    "possibleCaptchaLetterCounts": [3, 4, 5, 6, 7, 8],
    "postingHeaders": {"accept": "*/*", "accept-language": "en-US,en;q=0.9", "cache-control": "no-cache",
                       "pragma": "no-cache", "sec-fetch-dest": "empty", "sec-fetch-mode": "cors",
                       "sec-fetch-site": "same-site"},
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
        self.sys_url = data["sysUrl"]
        self.captcha_letters = data.get("captchaLetters") or []
        self.captcha_remap = data.get("captchaLettersRemap") or {}
        self.captcha_letter_counts = data.get("possibleCaptchaLetterCounts") or []
        self.posting_headers = {k: v for k, v in (data.get("postingHeaders") or {}).items()
                                if k.lower() != "accept-encoding"}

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
    # Posting is native: the person solves 4chan's own captcha in the app
    # (bright/captcha4chan.py, as in Chance). When 4chan wants more than that
    # (hCaptcha, a browser check, e-mail verification) the reply goes through
    # 4chan's page inside the app, already filled in.
    supports_posting = True

    def captcha_url(self, board, thread_id=None, ticket=None) -> str:
        q = {"board": board}
        if thread_id:
            q["thread_id"] = str(thread_id)
        if ticket:
            q["ticket"] = ticket
        return f"https://{self.sys_url}/captcha?" + urllib.parse.urlencode(q)

    def captcha_request(self, draft) -> Chan4Captcha:
        def fetch(ticket=None):
            url = self.captcha_url(draft.board, draft.thread_id, ticket)
            referer = self.web_url(draft.board, draft.thread_id)
            body, _final = net.fetch(url, headers={"Referer": referer, "Accept": "*/*"})
            if captcha4chan.wants_scripts(body) and net.can_run_pages():
                # the captcha comes only after 4chan's page ran its scripts
                try:
                    msg = net.page_message(url, "twister", referer=referer)
                except TimeoutError:
                    raise captcha4chan.NeedsBrowser(_("4chan's captcha needs its own page")) from None
                data = msg.get("twister") if isinstance(msg, dict) else None
                if not isinstance(data, dict):
                    raise captcha4chan.NeedsBrowser(_("4chan changed its captcha page"))
            else:
                data = captcha4chan.parse_twister(body)
            update = captcha4chan.ticket_update(data)
            try:
                return captcha4chan.read_challenge(data), update
            except captcha4chan.ChallengeError as exc:
                exc.ticket = update      # a wait comes with a ticket too: keep it
                raise
        return Chan4Captcha(fetch=fetch, letters=list(self.captcha_letters), remap=dict(self.captcha_remap),
                            letter_counts=list(self.captcha_letter_counts))

    def submit_post(self, draft, answers=None):
        answers = dict(answers or {})
        if "t-challenge" not in answers:
            raise CaptchaNeeded(self.captcha_request(draft))
        password = random_password(32)
        fields = {
            "mode": "regist",
            "resto": str(draft.thread_id) if draft.thread_id else None,
            "pwd": password,
            "name": draft.name, "email": draft.options,
            "sub": None if draft.thread_id else draft.subject,
            "com": draft.text,
            "t-challenge": answers["t-challenge"], "t-response": answers.get("t-response", ""),
        }
        f = draft.files[0] if draft.files else None
        if f is not None and f.spoiler:
            fields["spoiler"] = "on"
        headers = {**self.posting_headers,
                   "Referer": self.web_url(draft.board, draft.thread_id),
                   "Origin": f"https://{self.base_url}"}
        resp = post_form(f"https://{self.sys_url}/{draft.board}/post", fields, {"upfile": f}, headers=headers)
        return self._post_result(draft, resp, password)

    def _post_result(self, draft, resp, password):
        body = resp.body
        if resp.status in (403, 429, 503) and net.looks_like_gateway(body.encode("utf-8", "replace")):
            raise WebPostingRequired(_("4chan asked for a browser check"))
        m = re.search(r"<!-- thread:(\d+),no:(\d+) -->", body)
        if m:
            t, p = int(m.group(1)), int(m.group(2))
            return PostReceipt(draft.board, t or p, p, password)
        m = re.search(r'<meta[^>]+http-equiv="refresh"[^>]+content="([^"]*)"', body, re.I)
        if m:
            last = re.split(r"/|#p", m.group(1))[-1]
            if last.isdigit():
                pid = int(last)
                return PostReceipt(draft.board, draft.thread_id or pid, pid, password)
            raise PostFailed(_("4chan rejected your post. It may have been caught by the spam filter."))
        m = re.search(r'<span id="errmsg"[^>]*>(.*?)</span>', body, re.S | re.I)
        if m:
            msg = re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", "", m.group(1)))).strip()
            if "verify your e-mail" in msg.lower():
                raise WebPostingRequired(msg)
            raise PostFailed(msg)
        raise PostFailed(_("Unexpected answer from the site (HTTP {status})").format(status=resp.status))

    @property
    def auth_url(self):
        return f"https://{self.sys_url}/signin"

    def is_auth_link(self, url):
        u = urllib.parse.urlparse(url)
        host = (u.hostname or "").lower()
        roots = {".".join(h.lower().split(".")[-2:]) for h in (self.sys_url, self.base_url)}
        return u.scheme == "https" and any(host == r or host.endswith("." + r) for r in roots)

    def auth_cookie_urls(self):
        return [self.auth_url, f"https://{self.base_url}/"]

    def web_post_url(self, draft):
        if draft.thread_id:
            return self.web_url(draft.board, draft.thread_id)
        return f"https://{self.base_url}/{draft.board}/"

    def web_form_fields(self, draft):
        return {"name": draft.name, "email": draft.options, "sub": draft.subject, "com": draft.text}

    def web_post_success(self, url, html):
        # after posting, 4chan shows "Post successful!" with <!-- thread:NNN,no:MMM -->
        m = re.search(r"<!-- thread:(\d+),no:(\d+) -->", html)
        if m:
            t, p = int(m.group(1)), int(m.group(2))
            return (t or p), p
        return super().web_post_success(url, html)
