# SPDX-License-Identifier: GPL-3.0-or-later
"""Site engine interface (mirrors ImageboardSite in lib/sites/imageboard_site.dart)."""
from __future__ import annotations

from datetime import datetime, timezone
from html import unescape

from ..models import AttachmentType, Board, Post, Thread
from ..spans import make_spans, quoted_ids
from ..i18n import _


def from_epoch(seconds) -> datetime:
    return datetime.fromtimestamp(int(seconds or 0), tz=timezone.utc)


def attachment_type(ext: str) -> AttachmentType:
    ext = (ext or "").lower()
    if ext == ".webm":
        return AttachmentType.WEBM
    if ext in (".mp4", ".mov", ".m4v"):
        return AttachmentType.MP4
    if ext in (".mp3", ".wav", ".ogg", ".flac", ".m4a"):
        return AttachmentType.MP3
    if ext == ".pdf":
        return AttachmentType.PDF
    if ext == ".swf":
        return AttachmentType.SWF
    return AttachmentType.IMAGE


class ArchivesFailed(Exception):
    """No archive could give the thread; `errors` maps each archive's name to
    its error, and `main` is the one worth showing."""

    def __init__(self, errors: dict, main: BaseException):
        super().__init__("\n".join(f"{name}: {type(e).__name__}: {e}" for name, e in errors.items()))
        self.errors = errors
        self.main = main


class Site:
    """One configured imageboard. Methods are blocking; call them through
    net.submit() from the UI."""

    type = "base"
    span_format = "lainchan"

    def __init__(self, key: str, data: dict):
        self.key = key
        self.data = data
        self.name = data.get("name", key)

    # --- identity --------------------------------------------------------
    @property
    def icon_url(self) -> str | None:
        return None

    def format_board(self, board: str) -> str:
        return f"/{board}/"

    def web_url(self, board: str, thread_id: int | None = None, post_id: int | None = None) -> str:
        raise NotImplementedError

    # --- reading ---------------------------------------------------------
    # Sites like Reddit can open any board by name, not only the listed ones.
    allows_any_board = False
    # Reddit and Hacker News: comments carry their parent, so threads are always trees.
    has_comment_tree = False

    def get_boards(self) -> list[Board]:
        raise NotImplementedError

    def search_boards(self, query: str) -> list[Board]:
        """Boards matching query that get_boards() doesn't list (Chance:
        getBoardsForQuery). Most sites list them all, so the default is none."""
        return []

    def get_catalog(self, board: str) -> list[Thread]:
        raise NotImplementedError

    def get_thread(self, board: str, thread_id: int) -> Thread:
        raise NotImplementedError

    # --- archives ------------------------------------------------------------
    is_archive = False

    @property
    def archives(self):
        if not hasattr(self, "_archives"):
            from .archives import make_archive
            out = []
            for d in (self.data.get("archives") or []) + (self.data.get("archives3") or []):
                try:
                    a = make_archive(d)
                except Exception:  # noqa: BLE001
                    a = None
                if a is not None:
                    out.append(a)
            self._archives = out
        return self._archives

    def archives_for(self, board):
        return [a for a in self.archives if a.has_board(board)]

    def get_archived_thread(self, board, thread_id):
        """Copy of a dead thread from the first archive that has it."""
        from .. import net
        errors = {}
        for a in self.archives_for(board):
            try:
                return a.get_thread(board, thread_id)
            except Exception as e:  # noqa: BLE001
                errors[a.name] = e
        if not errors:
            raise net.HTTPError(404, self.web_url(board, thread_id))
        # Every archive just doesn't have it: plain "not found". Otherwise keep
        # all the errors for the Details button (Chance: ImageboardArchiveException).
        real = [e for e in errors.values() if not (isinstance(e, net.HTTPError) and e.status == 404)]
        if not real:
            raise list(errors.values())[-1]
        raise ArchivesFailed(errors, real[0])

    # --- posting -----------------------------------------------------------
    supports_posting = False

    def submit_post(self, draft, answers=None):
        """Post natively. Raises posting.WebPostingRequired when only the site's
        own page can do it, posting.CaptchaNeeded for captchas the app can show."""
        from ..posting import WebPostingRequired
        raise WebPostingRequired(_("Posting on this site is done through the site's page for now"))

    def web_post_url(self, draft) -> str:
        return self.web_url(draft.board, draft.thread_id)

    # Some sites let a person skip long posting waits by checking an e-mail
    # address in the site's own page (4chan's sys.4chan.org/signin; Chance's
    # authPage). That page must open in the app's browser, so the cookie it
    # sets reaches the app's requests too.
    auth_url: str | None = None

    def is_auth_link(self, url: str) -> bool:
        """True for links the e-mail check may open (the site's own pages)."""
        return False

    def auth_cookie_urls(self) -> list[str]:
        """Pages whose cookies the app copies after the e-mail check."""
        return [self.auth_url] if self.auth_url else []

    def web_form_fields(self, draft) -> dict:
        """Form field name -> value to pre-fill on the site's own page."""
        return {"name": draft.name, "email": draft.options, "subject": draft.subject, "body": draft.text}

    def web_post_success(self, url: str, html: str):
        """Return (thread_id, post_id) if this page is the result of a successful post."""
        import re
        m = re.search(r"/(?:res|thread)/(\d+)(?:\.html)?#q?p?(\d+)", url)
        if m:
            return int(m.group(1)), int(m.group(2))
        m = re.search(r'http-equiv="refresh"[^>]*content="[^"]*?/(?:res|thread)/(\d+)[^"#]*#p?(\d+)', html)
        if m:
            return int(m.group(1)), int(m.group(2))
        return None

    # --- helpers ---------------------------------------------------------
    def spans(self, post: Post):
        cache = getattr(post, "_spans", None)
        if cache is None:
            cache = make_spans(post.text, post.board, post.thread_id, self.span_format)
            post._spans = cache  # type: ignore[attr-defined]
        return cache

    def finish_thread(self, thread: Thread) -> Thread:
        thread.link_replies(lambda p: quoted_ids(self.spans(p), thread.id))
        return thread

    @staticmethod
    def unescape(s: str | None) -> str | None:
        return unescape(s) if s else s
