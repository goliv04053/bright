# SPDX-License-Identifier: GPL-3.0-or-later
"""4chan's own captcha ("twister"), solved by the person in the app.

Ported from Chance (lib/widgets/captcha_4chan.dart): reading the challenge,
the letter clean-up and the local slider alignment (_alignImage). Chance's
cloud solver is closed source and is not used: nothing here guesses the
answer, it only lines the two pictures up so the text is easy to read.

Nothing in this module imports GTK, so the tests run without a display.
"""
from __future__ import annotations

import base64
import json
import re
import time
from bisect import bisect_right
from dataclasses import dataclass, field
from html.parser import HTMLParser

from .i18n import _


class ChallengeError(Exception):
    """4chan refused to give a captcha (its message, in English).

    ticket is what to do with the stored ticket (see ticket_update): 4chan
    sends a new one with its waits too, and the next request must carry it,
    or the wait starts over (as in 4chan's own page and in Chance)."""

    ticket = None


class Cooldown(ChallengeError):
    """Wait before asking again (new connections, too many tries…)."""

    def __init__(self, message: str, seconds: float):
        super().__init__(message)
        self.seconds = seconds
        self.until = time.monotonic() + seconds


class NeedsBrowser(ChallengeError):
    """4chan wants an hCaptcha check first, or changed its captcha page.
    Posting then goes through 4chan's own page inside the app."""


@dataclass
class Task:
    """One question of the "pick the right picture" captcha."""
    choices: list[bytes]             # PNG images
    question: str = ""               # plain text, hidden decoys removed
    question_image: bytes | None = None


@dataclass
class Challenge:
    challenge: str
    ttl: float                       # seconds it stays valid
    acquired: float = field(default_factory=time.monotonic)
    try_again: float | None = None   # monotonic time when "get another" works again
    fg: bytes | None = None          # PNG with the letters (transparent around them)
    bg: bytes | None = None          # PNG that slides behind it
    bg_width: int | None = None
    tasks: list[Task] = field(default_factory=list)

    @property
    def kind(self) -> str:
        if self.tasks:
            return "tasks"
        if self.fg is None:
            return "noop"
        return "slider" if self.bg else "text"

    @property
    def expires(self) -> float:
        return self.acquired + self.ttl

    def remaining(self, now: float | None = None) -> float:
        return max(0.0, self.expires - (time.monotonic() if now is None else now))

    @property
    def instant(self) -> bool:
        """4chan let this one through without a puzzle."""
        return self.challenge == "noop" and self.kind == "noop"


_POST_MESSAGE = re.compile(r"window\.parent\.postMessage\((\{.*\}),", re.S)


def _falsy(v) -> bool:
    return v is None or v is False or v == 0 or v == ""


def parse_twister(body: str | bytes) -> dict:
    """The challenge data: plain JSON, or the HTML page that hands it to its
    parent frame with postMessage({"twister": {...}}, ...)."""
    if isinstance(body, bytes):
        body = body.decode("utf-8", "replace")
    text = body.strip()
    if text.startswith("{"):
        try:
            data = json.loads(text)
        except ValueError:
            data = None
        if isinstance(data, dict):
            return data.get("twister", data)
    m = _POST_MESSAGE.search(body)
    if not m:
        raise NeedsBrowser(_("4chan changed its captcha page"))
    try:
        outer = json.loads(m.group(1))
    except ValueError:
        raise NeedsBrowser(_("4chan changed its captcha page")) from None
    data = outer.get("twister") if isinstance(outer, dict) else None
    if not isinstance(data, dict):
        raise NeedsBrowser(_("4chan changed its captcha page"))
    return data


# Detection only, never a check of where a link goes: the page loaded is
# always 4chan's own captcha address.
_MONOCLE_SCRIPT = re.compile(r"https://mcl\.spur\.us/d/mcl\.js", re.I)   # as Chance looks for it
_UNBLOCK = re.compile(r"\bunblock\b.*\bspur\b.*\bmcl\b", re.I | re.S)


def wants_scripts(body: str | bytes) -> bool:
    """4chan's captcha page that only gives the captcha after Spur's Monocle
    script (mcl.spur.us) ran in a browser; without it 4chan answers "Please
    unblock spur.us and mcl.io" (seen 2026-12-20). Chance treats that page as
    a "4chan firewall" gateway and loads it in its hidden browser."""
    if isinstance(body, bytes):
        body = body.decode("utf-8", "replace")
    return bool(_MONOCLE_SCRIPT.search(body) or _UNBLOCK.search(body))


def ticket_update(data: dict):
    """What to do with the stored ticket: a new value, "" to forget it, or
    None to leave it alone."""
    if "ticket" not in data:
        return None
    t = data["ticket"]
    return "" if _falsy(t) else str(t)


def _b64(s) -> bytes | None:
    if not s:
        return None
    if isinstance(s, str) and s.startswith("data:"):
        s = s.split(",", 1)[1]
    return base64.b64decode(s)


def read_challenge(data: dict, now: float | None = None) -> Challenge:
    now = time.monotonic() if now is None else now
    if data.get("mpcd") is True:
        raise NeedsBrowser(_("4chan asks for an extra check"))
    if isinstance(data.get("pcd"), (int, float)):
        raise Cooldown(data.get("pcd_msg") or "Please wait a while.", float(data["pcd"]))
    try_again = now + float(data["cd"]) if isinstance(data.get("cd"), (int, float)) else None
    if isinstance(data.get("error"), str):
        if wants_scripts(data["error"]):
            raise NeedsBrowser(_("4chan's captcha needs its own page"))
        if try_again is not None:
            raise Cooldown(data["error"], try_again - now)
        raise ChallengeError(data["error"])
    try:
        ch = Challenge(challenge=str(data["challenge"]), ttl=float(data["ttl"]), acquired=now,
                       try_again=try_again)
    except (KeyError, TypeError, ValueError):
        raise NeedsBrowser(_("4chan changed its captcha page")) from None
    if isinstance(data.get("tasks"), list):
        for raw in data["tasks"]:
            task = Task(choices=[_b64(i) for i in raw.get("items") or []])
            if isinstance(raw.get("str"), str):
                task.question, pictures = question_parts(raw["str"])
                if pictures:
                    task.question_image = pictures[0]
            if isinstance(raw.get("img"), str) and raw["img"]:
                # the picture the question talks about ("the object on the
                # right"); kept also when there is a text question
                task.question_image = _b64(raw["img"])
            ch.tasks.append(task)
        return ch
    ch.fg = _b64(data.get("img"))
    ch.bg = _b64(data.get("bg"))
    if isinstance(data.get("bg_width"), (int, float)):
        ch.bg_width = int(data["bg_width"])
    return ch


# --- the task question -------------------------------------------------------

def _hidden(style: str) -> bool:
    for part in style.split(";"):
        k, _sep, v = part.partition(":")
        k, v = k.strip().lower(), v.strip().lower()
        if k == "display" and v == "none":
            return True
        if k == "visibility" and v in ("hidden", "collapse"):
            return True
        if k == "opacity":
            try:
                if float(v) < 0.01:
                    return True
            except ValueError:
                pass
        if k == "width" and v == "1px":
            return True
    return False


class _Markup(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out = []
        self.link = False

    def handle_starttag(self, tag, attrs):
        href = dict(attrs).get("href") or ""
        if tag == "a" and href.startswith(("https://", "http://")) and not self.link:
            self.out.append(f'<a href="{_esc(href)}">')
            self.link = True
        elif tag == "br":
            self.out.append("\n")

    def handle_endtag(self, tag):
        if tag == "a" and self.link:
            self.out.append("</a>")
            self.link = False

    def handle_data(self, data):
        self.out.append(_esc(data))


def _esc(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def message_markup(text: str) -> str:
    """4chan's messages carry HTML ("verify your email <a href=...>here</a>"):
    Pango markup with the links kept and every other tag dropped."""
    p = _Markup()
    p.feed(str(text))
    p.close()
    if p.link:
        p.out.append("</a>")
    return "".join(p.out).strip()


class _Question(HTMLParser):
    VOID = {"br", "img", "hr", "input", "meta", "link", "wbr"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out: list[str] = []
        self.stack: list[bool] = []      # True = this element hides its content
        self.images: list[bytes] = []    # inline <img src="data:image/...">

    def handle_starttag(self, tag, attrs):
        if tag == "br":
            if not any(self.stack):
                self.out.append(" ")
            return
        if tag == "img":
            # the picture a question talks about ("the object on the right")
            # comes inline, floated right; Chance shows it the same way
            a = dict(attrs)
            src = a.get("src") or ""
            if src.startswith("data:image/") and not any(self.stack) and not _hidden(a.get("style") or ""):
                try:
                    self.images.append(_b64(src))
                except (ValueError, TypeError):
                    pass
            return
        if tag in self.VOID:
            return
        style = dict(attrs).get("style") or ""
        self.stack.append(_hidden(style) or tag in ("script", "style"))

    def handle_endtag(self, tag):
        if tag in self.VOID:
            return
        if self.stack:
            self.stack.pop()

    def handle_data(self, data):
        if not any(self.stack):
            self.out.append(data)


def question_parts(raw: str) -> tuple[str, list[bytes]]:
    """4chan's question as plain text, plus the pictures inside it. The HTML
    hides decoy words with CSS; they are dropped, like Chance does."""
    raw = raw.replace("Use the scroll bar below to ", "").replace(", then click Next.", "")
    p = _Question()
    p.feed(raw)
    p.close()
    text = re.sub(r"\s+", " ", "".join(p.out)).strip()
    return text[:1].upper() + text[1:], p.images


def question_text(raw: str) -> str:
    return question_parts(raw)[0]


# --- typing the answer ---------------------------------------------------------

def clean_answer(text: str, letters: list[str], remap: dict[str, str]) -> str:
    """Upper-case, swap look-alikes (O→0, B→8…) and drop what 4chan never uses."""
    out = []
    allowed = set(letters) if letters else None
    for ch in text.upper():
        ch = remap.get(ch, ch)
        if allowed is None or ch in allowed:
            out.append(ch)
    return "".join(out)


# --- lining up the slider ------------------------------------------------------

def to_rgba(pixels: bytes, width: int, height: int, rowstride: int, channels: int) -> bytes:
    """Tightly packed RGBA bytes from a GdkPixbuf-style buffer."""
    if channels == 4 and rowstride == width * 4:
        return bytes(pixels[:width * height * 4])
    out = bytearray(width * height * 4)
    for y in range(height):
        row = pixels[y * rowstride:y * rowstride + width * channels]
        for x in range(width):
            i = x * channels
            o = 4 * (x + y * width)
            out[o:o + 3] = row[i:i + 3]
            out[o + 3] = row[i + 3] if channels == 4 else 255
    return bytes(out)


def _count(sorted_col: list[int], red: int) -> int:
    # Chance's binarySearchCountBefore((r) => r > red): how many are brighter,
    # or the whole column when none is.
    n = len(sorted_col) - bisect_right(sorted_col, red)
    return n if n else len(sorted_col)


def align(fg: bytes, fg_w: int, fg_h: int, bg: bytes, bg_w: int, bg_h: int,
          bg_width: int | None = None) -> int:
    """The slide that lines the background up with the letters
    (Chance's _alignImage). fg and bg are RGBA bytes."""
    max_slide = (bg_width or bg_w) - fg_w
    if max_slide <= 0:
        return 0
    y0, y1 = int(fg_h * 0.2), -(-fg_h * 8 // 10)
    y1 = min(y1, fg_h - 3)
    fa = fg[3::4]                     # alpha plane
    fr = fg[0::4]                     # red plane
    to_check: list[tuple[int, int, int]] = []   # (x, bg pixel index, fg rank)
    clear_cols: list[int] = []
    for x in range(2, fg_w - 3):
        col = sorted(fr[x + y * fg_w] for y in range(y0, y1))
        clear = True
        for y in range(y0, y1):
            i = x + y * fg_w
            a = fa[i]
            if a:
                clear = False
            r1, r2, r3 = fa[i + 1], fa[i + 2], fa[i + 3]
            l1, l2 = fa[i - 1], fa[i - 2]
            if a == l1 == l2 and r1 == r2 == r3:
                if a > r1:
                    to_check.append((x + 1, x + 1 + y * bg_w, _count(col, fr[i])))
                elif a < r1:
                    to_check.append((x, x + y * bg_w, _count(col, fr[i + 1])))
            d1, d2, d3 = fa[i + fg_w], fa[i + 2 * fg_w], fa[i + 3 * fg_w]
            u1, u2 = fa[i - fg_w], fa[i - 2 * fg_w]
            if a == u1 == u2 and d1 == d2 == d3:
                if a > d1:
                    to_check.append((x, x + (y + 1) * bg_w, _count(col, fr[i])))
                elif a < d1:
                    to_check.append((x, x + y * bg_w, _count(col, fr[i + fg_w])))
        if clear:
            clear_cols.append(x)

    br = bg[0::4]
    by0, by1 = int(bg_h * 0.2), -(-bg_h * 8 // 10)
    bg_cols = [sorted(br[x + y * bg_w] for y in range(by0, by1)) for x in range(bg_w)]

    # Columns that repeat a few pixels later: the background is padded with
    # copies there, so lining up on them is a trick answer.
    best = [(1 << 51, -1)] * bg_w
    for x0 in range(bg_w - 5):
        for sweep in (5, 6, 7, 8, 9, 11, 13):
            x1 = x0 + sweep
            if x1 >= bg_w:
                continue
            limit = best[x0][0]
            mismatch = 0
            for y in range(bg_h):
                mismatch += abs(br[x1 + y * bg_w] - br[x0 + y * bg_w])
                if mismatch >= limit:
                    break
            else:
                best[x0] = (mismatch, sweep)
                if mismatch == 0:
                    break
    dupe_limit = 5 * bg_h
    dupe = [best[x][0] < dupe_limit and x > 0 and best[x - 1][1] == best[x][1] for x in range(bg_w)]
    empty = [c[0] > 103 or (c[-1] - c[0]) < 10 if c else True for c in bg_cols]

    size = bg_w * bg_h
    half = (by1 - by0) // 2
    dupe_penalty = bg_h * 250
    empty_penalty = round(0.75 * dupe_penalty)
    mism = [0] * max_slide
    for s in range(max_slide):
        m = 0
        for x0 in clear_cols:
            x = x0 + s
            if x >= bg_w:
                continue
            if dupe[x]:
                m += dupe_penalty
            if empty[x]:
                m += empty_penalty
        for cx, off, rank in to_check:
            pos = off + s
            if pos >= size or cx + s >= bg_w:
                continue
            idx = _count(bg_cols[cx + s], br[pos])
            if idx != rank:
                m += abs(idx - rank) * abs(idx - half)
        mism[s] = m

    # The right slide sits in a smooth valley; a lone dip is a trick slide.
    best_s, lowest = 0, float("inf")
    n = max_slide
    for x in range(n):
        if n == 1:
            v = mism[0]
        elif x == 0:
            v = (2 * mism[0] + mism[1]) / 3
        elif x == n - 1:
            v = (mism[n - 2] + 2 * mism[n - 1]) / 3
        else:
            v = (mism[x - 1] + 2 * mism[x] + mism[x + 1]) / 4
        if v < lowest:
            lowest, best_s = v, x
    return best_s
