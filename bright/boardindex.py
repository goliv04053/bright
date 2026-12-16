# SPDX-License-Identifier: GPL-3.0-or-later
"""Ranking for the quick board switcher (Chance: lib/pages/board_switcher.dart).

Every board of every configured site is a candidate. With no query the switcher
shows favorites and the boards used most; with a query, boards are ordered by how
well they match (exact name, start of the name, start of a word of the title,
anywhere in the name or title, the site's name, then a fuzzy match that forgives
one wrong, missing or extra letter), and among equal matches favorites come
first, then the current site, then the sites and boards used most.
"""
from __future__ import annotations

from dataclasses import dataclass

from .models import Board
from .util import fold

NO_MATCH = 99
MAX_RESULTS = 200


@dataclass
class Entry:
    site_key: str
    site_name: str
    board: Board
    favorite: int | None = None   # position in the site's favorites, None if not one
    uses: int = 0
    site_rank: int = 0            # 0 = current site, then by use
    synthetic: bool = False       # "go to r/<query>" on sites that open any board


def _close(a: str, b: str) -> bool:
    """True when a and b differ by at most one inserted, deleted, replaced or
    swapped letter."""
    if a == b:
        return True
    la, lb = len(a), len(b)
    if abs(la - lb) > 1:
        return False
    if la == lb:
        diff = [i for i in range(la) if a[i] != b[i]]
        if len(diff) == 1:
            return True
        return len(diff) == 2 and diff[1] == diff[0] + 1 and a[diff[0]] == b[diff[1]] and a[diff[1]] == b[diff[0]]
    if la > lb:
        a, b = b, a
    i = 0
    while i < len(a) and a[i] == b[i]:
        i += 1
    return a[i:] == b[i + 1:]


def _subsequence(q: str, s: str) -> bool:
    it = iter(s)
    return all(c in it for c in q)


def _word_tier(word: str, name: str, title: str, title_words: list[str], site: str) -> int:
    if name == word:
        return 0
    if name.startswith(word):
        return 1
    if any(w.startswith(word) for w in title_words):
        return 2
    if word in name:
        return 3
    if word in title:
        return 4
    if site.startswith(word):
        return 5
    if len(word) >= 3 and (_close(word, name) or _close(word, name[:len(word)])):
        return 6
    if len(word) >= 2 and _subsequence(word, name):
        return 7
    return NO_MATCH


def tier(entry: Entry, query: str) -> int:
    """How well entry matches query: 0 is best, NO_MATCH means it doesn't."""
    words = [w.strip("/") for w in fold(query).split()]
    words = [w for w in words if w]
    if not words:
        return 0
    name = fold(entry.board.name)
    title = fold(entry.board.title)
    title_words = [w for w in "".join(c if c.isalnum() else " " for c in title).split()]
    site = fold(entry.site_name)
    worst = 0
    for w in words:
        t = _word_tier(w, name, title, title_words, site)
        if t == NO_MATCH:
            return NO_MATCH
        worst = max(worst, t)
    return worst


def rank(entries: list[Entry], query: str, limit: int = MAX_RESULTS) -> list[Entry]:
    """The entries to show for query, best first."""
    q = query.strip()
    if not q:
        chosen = [e for e in entries if e.favorite is not None or e.uses > 0]
        chosen.sort(key=lambda e: (e.favorite is None, e.favorite if e.favorite is not None else 0,
                                   -e.uses, e.site_rank, fold(e.board.name)))
        return chosen[:limit]
    scored = []
    for e in entries:
        t = 6.5 if e.synthetic else tier(e, q)  # a guessed name comes after every real match
        if t != NO_MATCH:
            scored.append((t, e))
    scored.sort(key=lambda te: (te[0], te[1].favorite is None, te[1].site_rank, -te[1].uses,
                                len(te[1].board.name), fold(te[1].board.name)))
    return [e for _t, e in scored[:limit]]
