# SPDX-License-Identifier: GPL-3.0-or-later
"""Site engine interface (mirrors ImageboardSite in lib/sites/imageboard_site.dart)."""
from __future__ import annotations

from datetime import datetime, timezone
from html import unescape

from ..models import Attachment, AttachmentType, Board, Post, Thread
from ..spans import make_spans, quoted_ids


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
    def get_boards(self) -> list[Board]:
        raise NotImplementedError

    def get_catalog(self, board: str) -> list[Thread]:
        raise NotImplementedError

    def get_thread(self, board: str, thread_id: int) -> Thread:
        raise NotImplementedError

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
