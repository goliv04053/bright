# SPDX-License-Identifier: GPL-3.0-or-later
"""Post body parsing.

Chance turns each site's comment HTML into a tree of "PostSpan"s
(lib/models/post.dart + makeSpan() in each site). Here we do the same with a
tiny DOM built on html.parser, and render the result to Pango markup for a
Gtk.Label. Quote links become ``quote:BOARD/THREAD/POST`` URIs so the UI can
intercept them.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from html import escape, unescape
from html.parser import HTMLParser

VOID = {"br", "wbr", "img", "hr", "input", "meta", "link"}


@dataclass
class Node:
    tag: str | None                 # None = text node
    attrs: dict = field(default_factory=dict)
    children: list["Node"] = field(default_factory=list)
    text: str = ""

    @property
    def classes(self) -> set[str]:
        return set((self.attrs.get("class") or "").split())

    def inner_text(self) -> str:
        if self.tag is None:
            return self.text
        if self.tag == "br":
            return "\n"
        return "".join(c.inner_text() for c in self.children)


class _Builder(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Node("root")
        self.stack = [self.root]

    def handle_starttag(self, tag, attrs):
        node = Node(tag, {k: (v or "") for k, v in attrs})
        self.stack[-1].children.append(node)
        if tag not in VOID:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        self.stack[-1].children.append(Node(tag, {k: (v or "") for k, v in attrs}))

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i].tag == tag:
                del self.stack[i:]
                return

    def handle_data(self, data):
        self.stack[-1].children.append(Node(None, text=data))


def parse_html(html: str) -> Node:
    b = _Builder()
    b.feed(html or "")
    b.close()
    return b.root


# --- Span tree -------------------------------------------------------------

@dataclass
class Span:
    kind: str                       # text, br, quote, quotelink, deadlink, link, bold, italic,
                                    # underline, strike, spoiler, code, mono, color, small, big,
                                    # sup, sub, pink, blue, heading
    children: list["Span"] = field(default_factory=list)
    text: str = ""
    board: str = ""
    thread_id: int | None = None
    post_id: int | None = None
    href: str = ""
    color: str = ""


_URL_RE = re.compile(r"(?:https?://|www\.)[^\s<>\"']+[^\s<>\"'.,;:!?)\]]", re.I)
_LAIN_QUOTE_RE = re.compile(r"/([^/]+)//?(?:res|thread)/(\d+)(?:\.html)?#q?(\d+)")
_4CHAN_QUOTE_RE = re.compile(r"(?:(?://boards\.4chan(?:nel)?\.org)?/([^/]+)/thread/(\d+)[^#]*)?#p(\d+)")
_DEAD_RE = re.compile(r">>(\d+)")


def _plain(text: str) -> list[Span]:
    out: list[Span] = []
    pos = 0
    for m in _URL_RE.finditer(text):
        if m.start() > pos:
            out.extend(_with_breaks(text[pos:m.start()]))
        url = m.group(0)
        out.append(Span("link", href=url if "://" in url else "https://" + url, text=url))
        pos = m.end()
    if pos < len(text):
        out.extend(_with_breaks(text[pos:]))
    return out


def _with_breaks(text: str) -> list[Span]:
    out = []
    for i, part in enumerate(text.split("\n")):
        if i:
            out.append(Span("br"))
        if part:
            out.append(Span("text", text=part))
    return out


def make_spans(html: str, board: str, thread_id: int, fmt: str = "lainchan") -> list[Span]:
    root = parse_html(html.replace("<wbr>", "").replace("</a> <small>(OP)</small>", "</a>"))

    def wrap(kind: str, node: Node, **kw) -> Span:
        return Span(kind, children=visit(node.children), **kw)

    def visit(nodes: list[Node]) -> list[Span]:
        out: list[Span] = []
        for n in nodes:
            if n.tag is None:
                out.extend(_plain(n.text))
                continue
            t, cls = n.tag, n.classes
            if t == "br":
                out.append(Span("br"))
            elif t == "a" and n.attrs.get("href") is not None:
                href = n.attrs["href"]
                m = None
                if fmt == "4chan" and ("quotelink" in cls or href.startswith("#p")):
                    m = _4CHAN_QUOTE_RE.search(href)
                    if m:
                        out.append(Span("quotelink", board=m.group(1) or board,
                                        thread_id=int(m.group(2)) if m.group(2) else thread_id,
                                        post_id=int(m.group(3))))
                        continue
                if not href.startswith(("http://", "https://")) or fmt != "4chan":
                    m = _LAIN_QUOTE_RE.search(href)
                    if m and "://" not in href:
                        out.append(Span("quotelink", board=m.group(1), thread_id=int(m.group(2)),
                                        post_id=int(m.group(3))))
                        continue
                if href.startswith("//"):
                    href = "https:" + href
                txt = n.inner_text().strip()
                if fmt == "4chan" and href.startswith("/") and txt.startswith(">>>"):
                    out.append(Span("link", href=href, text=txt))
                    continue
                out.append(Span("link", href=href, text=txt or href))
            elif t in ("b", "strong"):
                out.append(wrap("bold", n))
            elif t in ("i", "em"):
                out.append(wrap("italic", n))
            elif t == "u":
                out.append(wrap("underline", n))
            elif t in ("s", "del", "strike"):
                text = n.inner_text()
                if "dead-cite" in cls and _DEAD_RE.match(text):
                    out.append(Span("deadlink", board=board, post_id=int(_DEAD_RE.match(text).group(1))))
                elif fmt == "4chan" and t == "s":
                    out.append(wrap("spoiler", n))
                else:
                    out.append(wrap("strike", n))
            elif t == "span":
                if "deadlink" in cls:
                    text = n.inner_text()
                    m = _DEAD_RE.search(text)
                    if m:
                        out.append(Span("deadlink", board=board, post_id=int(m.group(1))))
                    else:
                        out.append(Span("text", text=text))
                elif cls & {"quote", "unkfunc"}:
                    out.append(wrap("quote", n))
                elif cls & {"quote2", "rquote"}:
                    out.append(wrap("pink", n))
                elif "quote3" in cls:
                    out.append(wrap("blue", n))
                elif "spoiler" in cls:
                    out.append(wrap("spoiler", n))
                elif "heading" in cls:
                    out.append(wrap("heading", n))
                elif "u" in cls:
                    out.append(wrap("underline", n))
                elif "s" in cls:
                    out.append(wrap("strike", n))
                elif "fortune" in cls:
                    color = ""
                    m = re.search(r"color:\s*(#[0-9a-fA-F]{3,6})", n.attrs.get("style", ""))
                    if m:
                        color = m.group(1)
                    out.append(Span("color", children=[wrap("bold", n)], color=color))
                elif "sjis" in cls:
                    out.append(Span("mono", children=_with_breaks(n.inner_text())))
                else:
                    m = re.search(r"color:\s*([#\w]+)", n.attrs.get("style", ""))
                    if m:
                        out.append(wrap("color", n, color=m.group(1)))
                    else:
                        out.extend(visit(n.children))
            elif t == "font" and "color" in n.attrs:
                out.append(wrap("color", n, color=n.attrs["color"]))
            elif t == "p":
                kind = "quote" if "quote" in cls else None
                inner = visit(n.children)
                out.append(Span(kind, children=inner) if kind else Span("group", children=inner))
                out.append(Span("br"))
            elif t == "pre":
                out.append(Span("code", text=n.inner_text().strip("\n")))
                out.append(Span("br"))
            elif t == "code":
                out.append(Span("mono", children=visit(n.children)))
            elif t in ("small", "big", "sup", "sub"):
                out.append(wrap(t, n))
            elif t in ("ol", "ul"):
                i = 1
                for li in n.children:
                    if li.tag == "li":
                        prefix = f"{i}. " if t == "ol" else "• "
                        out.append(Span("text", text=prefix + li.inner_text().strip()))
                        out.append(Span("br"))
                        i += 1
            elif t in ("script", "style", "wbr", "img"):
                continue
            else:
                out.extend(visit(n.children))
        return out

    spans = visit(root.children)
    while spans and spans[-1].kind == "br":
        spans.pop()
    return spans


def iter_spans(spans):
    for s in spans:
        yield s
        yield from iter_spans(s.children)


def quoted_ids(spans, thread_id: int) -> list[int]:
    return [s.post_id for s in iter_spans(spans)
            if s.kind == "quotelink" and (s.thread_id in (None, thread_id))]


def plain_text(spans) -> str:
    parts = []
    for s in spans:
        if s.kind == "br":
            parts.append("\n")
        elif s.kind in ("quotelink", "deadlink"):
            parts.append(f">>{s.post_id}")
        elif s.kind == "link":
            parts.append(s.text or s.href)
        elif s.kind == "code":
            parts.append(s.text)
        elif s.text:
            parts.append(s.text)
        parts.append(plain_text(s.children))
    return "".join(parts)


# --- Pango rendering -------------------------------------------------------

@dataclass
class Palette:
    quote: str = "#789922"
    pink: str = "#e0727f"
    blue: str = "#6b7fd4"
    link: str = "#3584e4"
    quotelink: str = "#e01b24"
    dim: str = "#888888"
    spoiler_bg: str = "#3d3846"


def to_markup(spans, palette: Palette | None = None, *, op_id: int | None = None,
              you_ids: set[int] | None = None, thread_id: int | None = None) -> str:
    p = palette or Palette()
    you_ids = you_ids or set()

    def r(items) -> str:
        out = []
        for s in items:
            k = s.kind
            if k == "text":
                out.append(escape(s.text, quote=False))
            elif k == "br":
                out.append("\n")
            elif k == "group":
                out.append(r(s.children))
            elif k == "quotelink":
                label = f"&gt;&gt;{s.post_id}"
                if s.thread_id is not None and thread_id is not None and s.thread_id != thread_id:
                    label = f"&gt;&gt;&gt;/{escape(s.board)}/{s.post_id}"
                extra = ""
                if op_id is not None and s.post_id == op_id:
                    extra += " (OP)"
                if s.post_id in you_ids:
                    extra += " (Você)"
                href = f"quote:{s.board}/{s.thread_id or 0}/{s.post_id}"
                out.append(f'<a href="{escape(href)}"><span foreground="{p.quotelink}" '
                           f'underline="none">{label}{extra}</span></a>')
            elif k == "deadlink":
                out.append(f'<s><span foreground="{p.dim}">&gt;&gt;{s.post_id}</span></s>')
            elif k == "link":
                out.append(f'<a href="{escape(s.href)}">{escape(s.text or s.href, quote=False)}</a>')
            elif k == "quote":
                out.append(f'<span foreground="{p.quote}">{r(s.children)}</span>')
            elif k == "pink":
                out.append(f'<span foreground="{p.pink}">{r(s.children)}</span>')
            elif k == "blue":
                out.append(f'<span foreground="{p.blue}">{r(s.children)}</span>')
            elif k == "bold":
                out.append(f"<b>{r(s.children)}</b>")
            elif k == "italic":
                out.append(f"<i>{r(s.children)}</i>")
            elif k == "underline":
                out.append(f"<u>{r(s.children)}</u>")
            elif k == "strike":
                out.append(f"<s>{r(s.children)}</s>")
            elif k == "heading":
                out.append(f'<b><span foreground="{p.pink}" size="large">{r(s.children)}</span></b>')
            elif k == "spoiler":
                out.append(f'<span background="{p.spoiler_bg}" foreground="{p.spoiler_bg}">'
                           f'{r(s.children)}</span>')
            elif k == "code":
                out.append(f"<tt>{escape(s.text, quote=False)}</tt>")
            elif k == "mono":
                out.append(f"<tt>{r(s.children)}</tt>")
            elif k == "color":
                c = s.color if re.fullmatch(r"#?[0-9A-Za-z]+", s.color or "") else ""
                out.append(f'<span foreground="{escape(c)}">{r(s.children)}</span>' if c else r(s.children))
            elif k in ("small", "big", "sup", "sub"):
                out.append(f"<{k}>{r(s.children)}</{k}>")
            else:
                out.append(r(s.children))
        return "".join(out)

    return r(spans)


def strip_html(text: str | None) -> str:
    if not text:
        return ""
    return unescape(re.sub(r"<[^>]+>", "", text))


def find_all(node: Node, pred) -> list[Node]:
    """Depth-first search of a parsed HTML tree."""
    out = []
    stack = [node]
    while stack:
        n = stack.pop()
        if n.tag is not None and n.tag != "root" and pred(n):
            out.append(n)
        stack.extend(reversed(n.children))
    return out
