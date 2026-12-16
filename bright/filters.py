# SPDX-License-Identifier: GPL-3.0-or-later
"""Regex filters with the same line syntax as Chance (lib/services/filtering.dart),
which itself follows 4chan X:

    label/pattern/flags;qualifier;qualifier...

Examples:
    /spoiler/i                       hide posts/threads containing "spoiler"
    Linux/\\blinux\\b/i;highlight     highlight instead of hiding
    /^$/;type:text;file:only         posts with an image and no text
    Fotos/gato/i;boards:g,v;top      pin matching threads to the top of /g/ and /v/
    #/desligado/                     a line starting with # is disabled

Qualifiers: highlight[:cor], top, show, save, watch, notify, collapse,
hideThumbnails, hideReplies, type:campo,campo, boards:a,b (or site/board),
exclude:a,b, site:x, excludeSite:x, file:only, file:no, thread (op:only),
reply (op:no), minReplyCount:n, maxReplyCount:n, minReplied:n, maxReplied:n,
repliesToOP:only, repliesToOP:no, deleted:only, deleted:no.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .i18n import _

DEFAULT_FIELDS = ["subject", "name", "filename", "text"]
_LINE = re.compile(r"^#?([^/]*)/(.*)/([is]*)((?:;[^;\n]+)*);?$")
_SEP = re.compile(r"[:,]")

NAMED_COLORS = {
    "red": "#e01b24", "vermelho": "#e01b24", "green": "#2ec27e", "verde": "#2ec27e",
    "blue": "#3584e4", "azul": "#3584e4", "yellow": "#f6d32d", "amarelo": "#f6d32d",
    "orange": "#ff7800", "laranja": "#ff7800", "purple": "#9141ac", "roxo": "#9141ac",
    "pink": "#dc8add", "rosa": "#dc8add",
}


class FilterError(ValueError):
    pass


@dataclass
class FilterResult:
    hide: bool = False
    highlight: str | None = None      # colour ("" = default accent)
    top: bool = False
    save: bool = False
    watch: bool = False
    notify: bool = False
    collapse: bool = False
    hide_thumbnails: bool = False
    hide_replies: bool = False
    reason: str = ""


@dataclass
class Filter:
    line: str
    label: str
    pattern: re.Pattern
    disabled: bool = False
    fields: list[str] = field(default_factory=lambda: list(DEFAULT_FIELDS))
    boards: set[str] = field(default_factory=set)
    boards_by_site: dict[str, set[str]] = field(default_factory=dict)
    exclude: set[str] = field(default_factory=set)
    exclude_by_site: dict[str, set[str]] = field(default_factory=dict)
    sites: set[str] = field(default_factory=set)
    exclude_sites: set[str] = field(default_factory=set)
    has_file: bool | None = None
    threads_only: bool | None = None
    deleted_only: bool | None = None
    min_reply_count: int | None = None
    max_reply_count: int | None = None
    min_replied: int | None = None
    max_replied: int | None = None
    replies_to_op: bool | None = None
    result: FilterResult = field(default_factory=FilterResult)

    def applies_to(self, site: str, board: str) -> bool:
        if self.sites and site not in self.sites:
            return False
        if site in self.exclude_sites:
            return False
        if self.boards or self.boards_by_site:
            if board not in self.boards and board not in self.boards_by_site.get(site, set()):
                return False
        if board in self.exclude or board in self.exclude_by_site.get(site, set()):
            return False
        return True


def parse_line(line: str) -> Filter:
    m = _LINE.match(line.strip())
    if not m:
        raise FilterError(_('Invalid syntax: "{line}"').format(line=line))
    label, pat, flags, rest = m.groups()
    re_flags = 0 if "s" in flags else re.MULTILINE
    if "i" in flags:
        re_flags |= re.IGNORECASE
    try:
        pattern = re.compile(pat, re_flags)
    except re.error as e:
        raise FilterError(_('Invalid expression in "{line}": {error}').format(line=line, error=e)) from None
    f = Filter(line=line, label=label.replace("%2F", "/"), pattern=pattern, disabled=line.startswith("#"))
    r = FilterResult(hide=True)
    for q in [x for x in (rest or "").split(";") if x]:
        parts = _SEP.split(q)
        head = parts[0]
        if head == "highlight":
            color = parts[-1] if len(parts) > 1 else ""
            if color:
                color = NAMED_COLORS.get(color.lower(), color)
                if not re.fullmatch(r"#?[0-9a-fA-F]{3,8}", color):
                    raise FilterError(_("Unknown color: {color}").format(color=parts[-1]))
                if not color.startswith("#"):
                    color = "#" + color
            r.highlight = color
            r.hide = False
        elif q == "top":
            r.top, r.hide = True, False
        elif q == "save":
            r.save, r.hide = True, False
        elif head == "watch":
            r.watch, r.hide = True, False
        elif q == "notify":
            r.notify, r.hide = True, False
        elif q == "collapse":
            r.collapse, r.hide = True, False
        elif q == "show":
            r.hide = False
        elif q == "hideReplies" or q == "hideReplyChains":
            r.hide_replies = True
        elif q == "hideThumbnails":
            r.hide_thumbnails, r.hide = True, False
        elif head == "type":
            f.fields = [x for x in parts[1:] if x]
            if "thread" in f.fields:
                f.fields.remove("thread")
                f.threads_only = True
        elif head in ("boards", "board", "exclude"):
            for b in parts[1:]:
                if not b:
                    continue
                target_set, target_map = (f.boards, f.boards_by_site) if head != "exclude" else \
                    (f.exclude, f.exclude_by_site)
                if "/" in b:
                    s, bb = b.split("/", 1)
                    target_map.setdefault(s, set()).add(bb)
                else:
                    target_set.add(b)
        elif head in ("site", "sites"):
            f.sites.update(x for x in parts[1:] if x)
        elif head in ("excludeSite", "excludeSites"):
            f.exclude_sites.update(x for x in parts[1:] if x)
        elif q == "file:only":
            f.has_file = True
        elif q == "file:no":
            f.has_file = False
        elif q in ("thread", "op:only"):
            f.threads_only = True
        elif q in ("reply", "op:no"):
            f.threads_only = False
        elif q == "deleted:only":
            f.deleted_only = True
        elif q == "deleted:no":
            f.deleted_only = False
        elif q == "repliesToOP:only":
            f.replies_to_op = True
        elif q == "repliesToOP:no":
            f.replies_to_op = False
        elif head in ("minReplyCount", "maxReplyCount", "minReplied", "maxReplied"):
            try:
                n = int(parts[1])
            except (IndexError, ValueError):
                raise FilterError(_('Invalid number in "{part}"').format(part=q)) from None
            setattr(f, {"minReplyCount": "min_reply_count", "maxReplyCount": "max_reply_count",
                        "minReplied": "min_replied", "maxReplied": "max_replied"}[head], n)
        else:
            raise FilterError(_('Unknown qualifier "{part}"').format(part=q))
    r.reason = (_("filter {name}").format(name=f.label) if f.label
                else _('filter "{line}"').format(line=line))
    f.result = r
    return f


def parse(text: str) -> tuple[list[Filter], list[str]]:
    """Returns (filters, errors). Blank lines and comments starting with '//' are skipped."""
    filters, errors = [], []
    for line in (text or "").splitlines():
        s = line.strip()
        if not s or s.startswith("//"):
            continue
        try:
            f = parse_line(s)
        except FilterError as e:
            errors.append(str(e))
            continue
        if not f.disabled:
            filters.append(f)
    return filters, errors


class Filterable:
    """Adapter giving the fields a filter can look at for a post or a thread."""

    def __init__(self, site, post, *, is_thread: bool, reply_count: int = 0, replied_to: int = 0,
                 replies_to_op: bool = False):
        self.site = site
        self.post = post
        self.is_thread = is_thread
        self.reply_count = reply_count
        self.replied_to = replied_to
        self.replies_to_op = replies_to_op

    def text(self, name: str) -> str | None:
        p = self.post
        if name == "subject":
            return p.subject
        if name == "name":
            return p.name
        if name == "filename":
            return "\n".join(a.filename for a in p.attachments) or None
        if name == "dimensions":
            return "\n".join(f"{a.width}x{a.height}" for a in p.attachments if a.width) or None
        if name == "text":
            from .spans import plain_text
            return plain_text(self.site.spans(p)) if self.site else p.text
        if name == "postID":
            return str(p.id)
        if name == "posterID":
            return p.poster_id
        if name == "flag":
            return p.flag.name if p.flag else None
        if name == "md5":
            return "\n".join(a.md5 for a in p.attachments) or None
        if name == "capcode":
            return p.capcode
        if name == "trip":
            return p.trip
        if name == "email":
            return p.email
        return None


def match(filters: list[Filter], item: Filterable, site_key: str, board: str) -> FilterResult | None:
    """First matching filter wins, like Chance."""
    for f in filters:
        if not f.applies_to(site_key, board):
            continue
        if f.threads_only is True and not item.is_thread:
            continue
        if f.threads_only is False and item.is_thread:
            continue
        if f.has_file is not None and bool(item.post.attachments) != f.has_file:
            continue
        if f.deleted_only is not None and item.post.attachment_deleted != f.deleted_only:
            continue
        if f.min_reply_count is not None and item.reply_count < f.min_reply_count:
            continue
        if f.max_reply_count is not None and item.reply_count > f.max_reply_count:
            continue
        if f.min_replied is not None and item.replied_to < f.min_replied:
            continue
        if f.max_replied is not None and item.replied_to > f.max_replied:
            continue
        if f.replies_to_op is not None and item.replies_to_op != f.replies_to_op:
            continue
        if f.pattern.pattern:
            if not any(f.pattern.search(item.text(name) or "") for name in f.fields):
                continue
        return f.result
    return None


def match_post(filters, site, post, thread_id) -> FilterResult | None:
    if not filters:
        return None
    item = Filterable(site, post, is_thread=post.id == thread_id, reply_count=len(post.replied_by),
                      replied_to=len(post.quotes), replies_to_op=thread_id in post.quotes)
    return match(filters, item, site.key, post.board)


def match_thread(filters, site, thread) -> FilterResult | None:
    if not filters:
        return None
    op = thread.op
    if thread.title and not op.subject:
        op.subject = thread.title
    item = Filterable(site, op, is_thread=True, reply_count=thread.reply_count)
    return match(filters, item, site.key, thread.board)
