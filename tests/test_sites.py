# SPDX-License-Identifier: GPL-3.0-or-later
"""python3 -m unittest discover -s tests   (builds fixtures in a temp dir)"""
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from bright.models import AttachmentType  # noqa: E402
from bright.sites import BUILTIN_SITES, make_site  # noqa: E402
from examplesite import EXAMPLECHAN  # noqa: E402

EXAMPLE_SITES = {"examplechan": EXAMPLECHAN}
from bright.spans import make_spans, plain_text, quoted_ids, to_markup  # noqa: E402

FX = tempfile.mkdtemp(prefix="bright-fx-")
subprocess.run([sys.executable, os.path.join(ROOT, "tests", "make_fixtures.py"), FX], check=True,
               capture_output=True)
os.environ["BRIGHT_FIXTURES"] = FX
os.environ["XDG_CACHE_HOME"] = os.path.join(FX, ".cache")


class SpanTests(unittest.TestCase):
    def test_lainchan_quotes_and_greentext(self):
        html = ('<a onclick="highlightReply(\'12\', event);" href="/tech/res/10.html#12">&gt;&gt;12</a><br>'
                '<span class="quote">&gt;implying</span><br>texto <strong>forte</strong>')
        spans = make_spans(html, "tech", 10, "lainchan")
        self.assertEqual(quoted_ids(spans, 10), [12])
        self.assertEqual(plain_text(spans), ">>12\n>implying\ntexto forte")
        markup = to_markup(spans, op_id=12)
        self.assertIn('href="quote:tech/10/12"', markup)
        self.assertIn("(OP)", markup)
        self.assertIn("<b>forte</b>", markup)

    def test_4chan_formats(self):
        html = ('<a href="#p9001" class="quotelink">&gt;&gt;9001</a><br>'
                '<a href="/v/thread/5#p6" class="quotelink">&gt;&gt;&gt;/v/6</a><br>'
                '<s>segredo</s> <span class="deadlink">&gt;&gt;77</span> '
                '<pre class="prettyprint">a<br>b</pre> https://exemplo.com/x?y=1.')
        spans = make_spans(html, "g", 9000, "4chan")
        kinds = [s.kind for s in spans]
        self.assertIn("spoiler", kinds)
        self.assertIn("deadlink", kinds)
        self.assertIn("code", kinds)
        self.assertEqual(quoted_ids(spans, 9000), [9001])
        cross = [s for s in spans if s.kind == "quotelink" and s.board == "v"][0]
        self.assertEqual((cross.thread_id, cross.post_id), (5, 6))
        link = [s for s in spans if s.kind == "link"][0]
        self.assertEqual(link.href, "https://exemplo.com/x?y=1")
        markup = to_markup(spans, thread_id=9000)
        self.assertIn("&gt;&gt;&gt;/v/6", markup)

    def test_markup_is_valid_pango(self):
        try:
            import gi
            gi.require_version("Pango", "1.0")
            from gi.repository import Pango
        except (ImportError, ValueError):
            self.skipTest("sem PyGObject")
        html = '<span class="quote">&gt;a &amp; b &lt;c&gt;</span><br><font color="red">x</font><u>y</u>'
        Pango.parse_markup(to_markup(make_spans(html, "b", 1)), -1, "\0")


class SiteTests(unittest.TestCase):
    def check_site(self, key, board):
        site = make_site(key, EXAMPLE_SITES.get(key) or BUILTIN_SITES[key])
        boards = site.get_boards()
        self.assertIn(board, [b.name for b in boards])
        catalog = site.get_catalog(board)
        self.assertGreater(len(catalog), 5)
        self.assertTrue(catalog[0].is_sticky)
        t = catalog[1]
        self.assertTrue(t.attachments[0].thumbnail_url.startswith("https://"))
        thread = site.get_thread(board, t.id)
        self.assertEqual(thread.posts[0].id, t.id)
        self.assertEqual(thread.reply_count, len(thread.posts) - 1)
        self.assertTrue(any(p.replied_by for p in thread.posts))
        for p in thread.posts:
            for q in p.quotes:
                target = thread.post_by_id(q)
                if target:
                    self.assertIn(p.id, target.replied_by)
        return site, thread

    def test_examplechan(self):
        site, thread = self.check_site("examplechan", "tech")
        a = thread.posts[0].attachments[0]
        self.assertEqual(a.type, AttachmentType.IMAGE)
        self.assertTrue(a.url.endswith(".png") and "/tech/src/" in a.url)
        self.assertEqual(site.web_url("tech", thread.id), f"https://boards.example.test/tech/res/{thread.id}.html")

    def test_4chan(self):
        site, thread = self.check_site("4chan", "g")
        a = thread.posts[0].attachments[0]
        self.assertRegex(a.thumbnail_url, r"https://i\.4cdn\.org/g/\d+s\.jpg$")
        self.assertEqual(site.web_url("g", 1, 2), "https://boards.4chan.org/g/thread/1#p2")

    def test_missing_thread(self):
        from bright import net
        site = make_site("4chan", BUILTIN_SITES["4chan"])
        with self.assertRaises(net.HTTPError) as cm:
            site.get_thread("g", 1)
        self.assertEqual(cm.exception.status, 404)


if __name__ == "__main__":
    unittest.main()


class MediaTests(unittest.TestCase):
    def test_download_progress_and_save_many(self):
        from pathlib import Path

        from bright import net
        site = make_site("4chan", BUILTIN_SITES["4chan"])
        thread = site.get_thread("g", site.get_catalog("g")[1].id)
        items = [a for p in thread.posts for a in p.attachments
                 if (Path(FX) / a.url.split("://", 1)[1]).is_file()]
        self.assertTrue(items)
        seen = []
        net.download(items[0].url, Path(FX) / ".dl" / "x", progress=lambda d, t: seen.append((d, t)))
        self.assertTrue(seen and seen[-1][0] == seen[-1][1] > 0)

        try:
            import gi  # noqa: F401
            from bright.ui.viewer import save_many
        except (ImportError, ValueError):
            self.skipTest("sem PyGObject")
        target = Path(tempfile.mkdtemp())
        dup = items + items[:1]          # same name twice must not overwrite
        n = save_many(dup, target)
        self.assertEqual(n, len(dup))
        self.assertEqual(len(list(target.iterdir())), len(dup))
