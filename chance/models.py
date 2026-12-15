# SPDX-License-Identifier: GPL-3.0-or-later
"""Data model shared by every site engine (mirrors lib/models in Chance)."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum


class AttachmentType(Enum):
    IMAGE = "image"
    WEBM = "webm"
    MP4 = "mp4"
    MP3 = "mp3"
    PDF = "pdf"
    URL = "url"
    SWF = "swf"

    @property
    def is_video(self) -> bool:
        return self in (AttachmentType.WEBM, AttachmentType.MP4)


@dataclass
class Board:
    name: str
    title: str
    is_worksafe: bool = True
    max_image_size_bytes: int | None = None
    files_per_post: int | None = None
    description: str = ""

    @property
    def label(self) -> str:
        return f"/{self.name}/ - {self.title}" if self.title else f"/{self.name}/"


@dataclass
class Attachment:
    board: str
    id: str
    type: AttachmentType
    url: str
    thumbnail_url: str
    filename: str = ""
    ext: str = ""
    md5: str = ""
    width: int | None = None
    height: int | None = None
    size_in_bytes: int | None = None
    spoiler: bool = False
    thread_id: int | None = None

    @property
    def size_label(self) -> str:
        parts = []
        if self.size_in_bytes:
            size = float(self.size_in_bytes)
            for unit in ("B", "KB", "MB", "GB"):
                if size < 1024 or unit == "GB":
                    parts.append(f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}")
                    break
                size /= 1024
        if self.width and self.height:
            parts.append(f"{self.width}×{self.height}")
        return ", ".join(parts)


@dataclass
class Flag:
    name: str
    image_url: str
    width: int = 16
    height: int = 11


@dataclass
class Post:
    board: str
    id: int
    thread_id: int
    time: datetime
    name: str = ""
    text: str = ""            # raw HTML from the site
    attachments: list[Attachment] = field(default_factory=list)
    attachment_deleted: bool = False
    poster_id: str | None = None
    trip: str | None = None
    capcode: str | None = None
    email: str | None = None
    flag: Flag | None = None
    subject: str | None = None
    span_format: str = "lainchan"
    # Filled in by Thread.link_replies()
    replied_by: list[int] = field(default_factory=list)
    quotes: list[int] = field(default_factory=list)

    @property
    def is_op(self) -> bool:
        return self.id == self.thread_id


@dataclass
class Thread:
    board: str
    id: int
    time: datetime
    posts: list[Post]
    title: str | None = None
    reply_count: int = 0
    image_count: int = 0
    is_sticky: bool = False
    is_locked: bool = False
    is_archived: bool = False
    current_page: int | None = None
    attachments: list[Attachment] = field(default_factory=list)
    last_updated: datetime | None = None

    @property
    def op(self) -> Post:
        return self.posts[0]

    def post_by_id(self, post_id: int) -> Post | None:
        for post in self.posts:
            if post.id == post_id:
                return post
        return None

    def link_replies(self, quote_finder) -> None:
        """quote_finder(post) -> iterable of quoted post ids in the same thread."""
        by_id = {p.id: p for p in self.posts}
        for p in self.posts:
            p.replied_by = []
        for p in self.posts:
            p.quotes = [q for q in dict.fromkeys(quote_finder(p))]
            for q in p.quotes:
                target = by_id.get(q)
                if target is not None and p.id not in target.replied_by:
                    target.replied_by.append(p.id)
