# SPDX-License-Identifier: GPL-3.0-or-later
"""Ranking of the quick board switcher and the storage it reads."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from bright.boardindex import NO_MATCH, Entry, _close, rank, tier  # noqa: E402
from bright.models import Board  # noqa: E402
from bright.storage import Storage  # noqa: E402


def e(name, title="", site="4chan", site_name="4chan", **kw):
    return Entry(site_key=site, site_name=site_name, board=Board(name=name, title=title), **kw)


class CloseTest(unittest.TestCase):
    def test_edits(self):
        self.assertTrue(_close("tech", "tech"))
        self.assertTrue(_close("tehc", "tech"))   # swapped
        self.assertTrue(_close("tec", "tech"))    # missing
        self.assertTrue(_close("teech", "tech"))  # extra
        self.assertTrue(_close("toch", "tech"))   # wrong
        self.assertFalse(_close("tcwh", "tech"))
        self.assertFalse(_close("te", "tech"))


class TierTest(unittest.TestCase):
    def test_order(self):
        g = e("g", "Technology")
        self.assertEqual(tier(g, "g"), 0)
        self.assertEqual(tier(g, "/g/"), 0)
        self.assertEqual(tier(e("gif", "Adult GIF"), "g"), 1)
        self.assertEqual(tier(g, "tech"), 2)
        self.assertEqual(tier(e("vg", "Video"), "g"), 3)
        self.assertEqual(tier(e("sci", "Science & Math"), "math"), 2)
        self.assertEqual(tier(e("a", "Anime & Manga", site_name="Lainchan"), "lain"), 5)
        self.assertEqual(tier(e("linux", ""), "lnux"), 6)
        self.assertEqual(tier(e("pcbuild", ""), "pcb"), 1)
        self.assertEqual(tier(e("technology", ""), "tcnlgy"), 7)
        self.assertEqual(tier(g, "cooking"), NO_MATCH)

    def test_every_word_must_match(self):
        self.assertNotEqual(tier(e("ck", "Food & Cooking"), "food cooking"), NO_MATCH)
        self.assertEqual(tier(e("ck", "Food & Cooking"), "food tech"), NO_MATCH)

    def test_accents(self):
        self.assertEqual(tier(e("brasil", ""), "brasíl"), 0)
        self.assertEqual(tier(e("mu", "Música"), "musica"), 2)


class RankTest(unittest.TestCase):
    def test_empty_query_shows_favorites_then_used(self):
        es = [e("a"), e("g", favorite=1), e("v", favorite=0), e("tv", uses=5), e("x", uses=9), e("b")]
        self.assertEqual([x.board.name for x in rank(es, "")], ["v", "g", "x", "tv"])

    def test_exact_first_then_favorites_then_current_site(self):
        es = [e("gif", "Adult GIF"), e("g", "Technology", site="other", site_name="Other", site_rank=1),
              e("g", "Technology"), e("gd", "Graphic Design", favorite=0), e("vg")]
        out = [(x.site_key, x.board.name) for x in rank(es, "g")]
        self.assertEqual(out[:2], [("4chan", "g"), ("other", "g")])
        self.assertEqual(out[2], ("4chan", "gd"))   # favorite before other prefixes
        self.assertEqual(out[-1], ("4chan", "vg"))  # contains, after prefixes

    def test_synthetic_after_prefixes(self):
        es = [e("linux", "Linux", site="r", site_name="Reddit"),
              e("lin", "", site="r", site_name="Reddit", synthetic=True),
              e("vg", "Linux games", site="r", site_name="Reddit")]
        out = [x.board.name for x in rank(es, "lin")]
        self.assertEqual(out, ["linux", "vg", "lin"])  # a guessed name comes after real matches

    def test_limit(self):
        es = [e(f"b{i}") for i in range(500)]
        self.assertEqual(len(rank(es, "b", limit=50)), 50)


class StorageTest(unittest.TestCase):
    def setUp(self):
        self.s = Storage(Path(tempfile.mkdtemp()) / "t.db")

    def test_cache(self):
        self.assertEqual(self.s.cached_boards("4chan"), [])
        self.s.cache_boards("4chan", [Board("g", "Technology"), Board("b", "Random", is_worksafe=False)])
        got = self.s.cached_boards("4chan")
        self.assertEqual([(b.name, b.title, b.is_worksafe) for b in got],
                         [("g", "Technology", True), ("b", "Random", False)])

    def test_uses(self):
        self.s.board_opened("4chan", "g")
        self.s.board_opened("4chan", "g")
        self.s.board_opened("reddit", "linux")
        self.s._upsert("4chan", "g", 1, opened_at=1.0)
        self.s._upsert("4chan", "v", 2, opened_at=2.0)
        uses = self.s.board_uses()
        self.assertEqual(uses[("4chan", "g")], 3)
        self.assertEqual(uses[("4chan", "v")], 1)
        self.assertEqual(uses[("reddit", "linux")], 1)


if __name__ == "__main__":
    unittest.main()
