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
from .i18n import _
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
    parent: "Node | None" = field(default=None, repr=False, compare=False)

    def ancestors(self):
        p = self.parent
        while p is not None:
            yield p
            p = p.parent

    def select(self, selector: str) -> list["Node"]:
        return select(self, selector)

    def select_one(self, selector: str) -> "Node | None":
        r = select(self, selector)
        return r[0] if r else None

    def attr(self, name: str, default: str = "") -> str:
        return self.attrs.get(name, default)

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
        node = Node(tag, {k: (v or "") for k, v in attrs}, parent=self.stack[-1])
        self.stack[-1].children.append(node)
        if tag not in VOID:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        self.stack[-1].children.append(Node(tag, {k: (v or "") for k, v in attrs}, parent=self.stack[-1]))

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i].tag == tag:
                del self.stack[i:]
                return

    def handle_data(self, data):
        self.stack[-1].children.append(Node(None, text=data, parent=self.stack[-1]))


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
_KARA_QUOTE_RE = re.compile(r"/([^/]+)/res/(\d+)\.html(?:#p(\d+))?$")
_JSCHAN_QUOTE_RE = re.compile(r"/([^/]+)/thread/(\d+)\.html(?:#(\d+))?$")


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


_FF_LINK_RE = re.compile(r"https?://[^/]+/([^/]+)/(post|thread)/(\d+)/?(?:#p?(\d+))?")


def make_spans(html: str, board: str, thread_id: int, fmt: str = "lainchan") -> list[Span]:
    if fmt == "foolfuuka":
        html = html.replace("\n", "")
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
            if "display:none" in n.attrs.get("style", "").replace(" ", ""):
                continue
            if t == "br":
                out.append(Span("br"))
            elif t == "a" and n.attrs.get("href") is not None:
                href = n.attrs["href"]
                m = None
                if fmt == "foolfuuka" and "backlink" in cls:
                    m = _FF_LINK_RE.match(href)
                    if m:
                        pid = int(m.group(3))
                        if m.group(2) == "thread":
                            out.append(Span("quotelink", board=m.group(1), thread_id=pid,
                                            post_id=int(m.group(4) or pid)))
                        else:
                            out.append(Span("quotelink", board=m.group(1),
                                            thread_id=thread_id if pid == thread_id else None, post_id=pid))
                        continue
                if fmt == "karachan" and "quotelink" in cls:
                    m = _KARA_QUOTE_RE.search(href)
                    if m:
                        tid = int(m.group(2))
                        out.append(Span("quotelink", board=m.group(1), thread_id=tid,
                                        post_id=int(m.group(3) or tid)))
                        continue
                    m = _DEAD_RE.search(n.inner_text())
                    if m:
                        out.append(Span("deadlink", board=board, post_id=int(m.group(1))))
                        continue
                if fmt == "fuuka":
                    m = re.match(r"^#p(\d+)$", href) or re.search(r"/([a-zA-Z0-9]+)/post/S?(\d+)$", href)
                    if m:
                        pid = int(m.groups()[-1])
                        out.append(Span("quotelink", board=m.group(1) if m.lastindex == 2 else board,
                                        thread_id=thread_id if m.lastindex == 1 else None, post_id=pid))
                        continue
                if fmt == "jschan" and "quote" in cls:
                    m = _JSCHAN_QUOTE_RE.search(href)
                    if m:
                        tid = int(m.group(2))
                        out.append(Span("quotelink", board=m.group(1), thread_id=tid,
                                        post_id=int(m.group(3) or tid)))
                        continue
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
                elif fmt == "reddit" and href.startswith("/"):
                    href = "https://www.reddit.com" + href
                txt = n.inner_text().strip()
                if fmt == "reddit":
                    txt = unescape(txt)     # Reddit escapes link text twice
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
                elif fmt in ("4chan", "karachan") and t == "s":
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
                elif fmt == "foolfuuka" and "greentext" in cls and n.select_one("a.backlink"):
                    out.extend(visit(n.children))
                elif cls & {"quote", "unkfunc", "greentext", "greenText"}:
                    out.append(wrap("quote", n))
                elif cls & {"quote2", "rquote", "pinktext", "redText", "dice"}:
                    out.append(wrap("pink", n))
                elif cls & {"bold"}:
                    out.append(wrap("bold", n))
                elif cls & {"em"}:
                    out.append(wrap("italic", n))
                elif cls & {"underline"}:
                    out.append(wrap("underline", n))
                elif cls & {"strike"}:
                    out.append(wrap("strike", n))
                elif cls & {"title"} and fmt == "jschan":
                    out.append(wrap("heading", n))
                elif cls & {"mono", "code"} and fmt == "jschan":
                    out.append(Span("code", text=n.inner_text().rstrip()))
                elif cls & {"big"}:
                    out.append(wrap("big", n))
                elif cls & {"detected"}:
                    out.extend(visit(n.children))
                elif "quote3" in cls:
                    out.append(wrap("blue", n))
                elif cls & {"spoiler", "md-spoiler-text"}:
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
            elif t == "blockquote":
                inner = visit(n.children)
                while inner and inner[-1].kind == "br":
                    inner.pop()
                out.append(Span("quote", children=inner))
                out.append(Span("br"))
            elif t in ("h1", "h2", "h3", "h4", "h5", "h6"):
                out.append(wrap("heading", n))
                out.append(Span("br"))
            elif t == "hr":
                out.append(Span("text", text="———"))
                out.append(Span("br"))
            elif t == "p":
                kind = "quote" if "quote" in cls else None
                if kind is None and fmt == "hackernews" and n.inner_text().lstrip().startswith(">"):
                    kind = "quote"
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
            elif t == "div" and "backlink" in cls:
                continue
            elif t == "a" and cls & {"u-anchorTarget"}:
                continue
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
                    extra += " " + _("(You)")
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


def inner_html(node) -> str:
    """Serialise a parsed node's children back to HTML (for post bodies)."""
    from html import escape
    out = []

    def walk(n):
        if n.tag is None:
            out.append(escape(n.text, quote=False))
            return
        attrs = "".join(f' {k}="{escape(v)}"' for k, v in n.attrs.items())
        out.append(f"<{n.tag}{attrs}>")
        for c in n.children:
            walk(c)
        if n.tag not in ("br", "img", "wbr", "hr", "input"):
            out.append(f"</{n.tag}>")
    for c in node.children:
        walk(c)
    return "".join(out)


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


# --- tiny CSS selector engine (enough for the HTML scrapers in sites/) -------

def _parse_compound(text: str):
    """'div.post#p1[data-x="y"]' -> (tag, [classes], id, [(attr, op, val)])"""
    tag, classes, ident, attrs = None, [], None, []
    pos = 0
    m = re.match(r"[a-zA-Z0-9*-]+", text)
    if m:
        tag = m.group(0).lower()
        pos = m.end()
    for m in re.finditer(r"\.([\w-]+)|#([\w-]+)|\[([\w:-]+)(?:([\^$*~]?=)[\"']?([^\"'\]]*)[\"']?)?\]", text[pos:]):
        if m.group(1):
            classes.append(m.group(1))
        elif m.group(2):
            ident = m.group(2)
        else:
            attrs.append((m.group(3), m.group(4), m.group(5)))
    return tag, classes, ident, attrs


def _matches(n: Node, comp) -> bool:
    tag, classes, ident, attrs = comp
    if n.tag is None or n.tag == "root":
        return False
    if tag and tag != "*" and n.tag != tag:
        return False
    if classes and not set(classes) <= n.classes:
        return False
    if ident and n.attrs.get("id") != ident:
        return False
    for name, op, val in attrs:
        if name not in n.attrs:
            return False
        have = n.attrs[name]
        if op == "=" and have != val:
            return False
        if op == "^=" and not have.startswith(val):
            return False
        if op == "$=" and not have.endswith(val):
            return False
        if op == "*=" and val not in have:
            return False
        if op == "~=" and val not in have.split():
            return False
    return True


def select(root: Node, selector: str) -> list[Node]:
    """Supports compounds (tag.class#id[attr op val]), descendant ' ' and
    child '>' combinators, and comma-separated groups. Document order."""
    out: list[Node] = []
    seen = set()
    for group in selector.split(","):
        tokens = re.findall(r">|[^\s>]+", group.strip())
        steps = []      # [(combinator, compound)]
        comb = " "
        for t in tokens:
            if t == ">":
                comb = ">"
                continue
            steps.append((comb, _parse_compound(t)))
            comb = " "
        if not steps:
            continue
        for n in find_all(root, lambda n: _matches(n, steps[-1][1])):
            if _match_chain(n, steps, len(steps) - 1, root) and id(n) not in seen:
                seen.add(id(n))
                out.append(n)
    if "," in selector:
        order = {id(n): i for i, n in enumerate(find_all(root, lambda n: id(n) in seen))}
        out.sort(key=lambda n: order[id(n)])
    return out


def _match_chain(n: Node, steps, i, root) -> bool:
    if i == 0:
        return True
    comb = steps[i][0]
    comp = steps[i - 1][1]
    p = n.parent
    if comb == ">":
        return p is not None and p is not root.parent and _matches(p, comp) and _match_chain(p, steps, i - 1, root)
    while p is not None:
        if _matches(p, comp) and _match_chain(p, steps, i - 1, root):
            return True
        if p is root:
            break
        p = p.parent
    return False
