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
    # Tree sites (Reddit, Hacker News, forums)
    parent_id: int | None = None
    depth: int = 0
    score: int | None = None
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
    archive_name: str | None = None      # set when the copy came from an archive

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
            found = list(quote_finder(p))
            if p.parent_id is not None and p.parent_id != p.id:
                found.insert(0, p.parent_id)
            p.quotes = [q for q in dict.fromkeys(found)]
            for q in p.quotes:
                target = by_id.get(q)
                if target is not None and p.id not in target.replied_by:
                    target.replied_by.append(p.id)


# --- (de)serialisation for the local database -------------------------------

def _dt(s):
    return datetime.fromisoformat(s) if s else None


def attachment_to_dict(a: Attachment) -> dict:
    d = dict(a.__dict__)
    d["type"] = a.type.value
    return d


def attachment_from_dict(d: dict) -> Attachment:
    d = dict(d)
    d["type"] = AttachmentType(d["type"])
    return Attachment(**d)


def post_to_dict(p: Post) -> dict:
    return {
        "board": p.board, "id": p.id, "thread_id": p.thread_id, "time": p.time.isoformat(),
        "name": p.name, "text": p.text, "attachments": [attachment_to_dict(a) for a in p.attachments],
        "attachment_deleted": p.attachment_deleted, "poster_id": p.poster_id, "trip": p.trip,
        "capcode": p.capcode, "email": p.email, "subject": p.subject, "span_format": p.span_format,
        "flag": p.flag.__dict__ if p.flag else None,
        "parent_id": p.parent_id, "depth": p.depth, "score": p.score,
    }


def post_from_dict(d: dict) -> Post:
    d = dict(d)
    d["time"] = _dt(d["time"])
    d["attachments"] = [attachment_from_dict(a) for a in d.get("attachments") or []]
    d["flag"] = Flag(**d["flag"]) if d.get("flag") else None
    return Post(**d)


def thread_to_dict(t: Thread) -> dict:
    return {
        "board": t.board, "id": t.id, "time": t.time.isoformat(), "title": t.title,
        "posts": [post_to_dict(p) for p in t.posts], "reply_count": t.reply_count,
        "image_count": t.image_count, "is_sticky": t.is_sticky, "is_locked": t.is_locked,
        "is_archived": t.is_archived,
    }


def thread_from_dict(d: dict) -> Thread:
    posts = [post_from_dict(p) for p in d["posts"]]
    return Thread(board=d["board"], id=d["id"], time=_dt(d["time"]), posts=posts, title=d.get("title"),
                  reply_count=d.get("reply_count", len(posts) - 1), image_count=d.get("image_count", 0),
                  is_sticky=d.get("is_sticky", False), is_locked=d.get("is_locked", False),
                  is_archived=d.get("is_archived", False),
                  attachments=posts[0].attachments if posts else [])
