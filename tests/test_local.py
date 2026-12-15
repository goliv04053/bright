# SPDX-License-Identifier: GPL-3.0-or-later
"""Filters and the local database."""
import os
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from chance import filters  # noqa: E402
from langs import InLanguage  # noqa: E402
from chance.models import (Attachment, AttachmentType, Post, Thread, thread_from_dict,  # noqa: E402
                           thread_to_dict)
from chance.sites import BUILTIN_SITES, make_site  # noqa: E402
from chance.storage import Storage  # noqa: E402

NOW = datetime(2026, 12, 1, tzinfo=timezone.utc)
SITE = make_site("4chan", BUILTIN_SITES["4chan"])


def post(pid, text="", **kw):
    return Post(board="g", id=pid, thread_id=1, time=NOW, text=text, span_format="4chan", **kw)


def thread(posts, **kw):
    t = Thread(board="g", id=1, time=NOW, posts=posts, reply_count=len(posts) - 1, **kw)
    return SITE.finish_thread(t)


class FilterTests(InLanguage, unittest.TestCase):
    def test_parse_and_hide(self):
        fl, err = filters.parse("/linux/i\n// comentário\n#/desligado/\n")
        self.assertEqual(err, [])
        self.assertEqual(len(fl), 1)
        r = filters.match_post(fl, SITE, post(2, "Eu uso LINUX"), 1)
        self.assertTrue(r.hide)
        self.assertIsNone(filters.match_post(fl, SITE, post(3, "windows"), 1))

    def test_qualifiers(self):
        fl, err = filters.parse("Cor/gato/i;highlight:vermelho;boards:g,v\n"
                                "/x/;type:posterID;reply\n"
                                "/^$/;type:text;file:only\n"
                                "/.*/;minReplyCount:2;thread;top\n")
        self.assertEqual(err, [])
        r = filters.match_post(fl, SITE, post(2, "um gato"), 1)
        self.assertFalse(r.hide)
        self.assertEqual(r.highlight, "#e01b24")
        self.assertEqual(r.reason, "filtro Cor")
        p = Post(board="b", id=2, thread_id=1, time=NOW, text="um gato")
        self.assertIsNone(filters.match_post(fl[:1], SITE, p, 1))            # other board
        self.assertTrue(filters.match_post(fl, SITE, post(3, "oi", poster_id="x"), 1).hide)
        self.assertIsNone(filters.match_post(fl[1:2], SITE, post(1, "oi", poster_id="x"), 1))  # OP
        img = Attachment(board="g", id="1", type=AttachmentType.IMAGE, url="u", thumbnail_url="t")
        self.assertTrue(filters.match_post(fl[2:3], SITE, post(4, "", attachments=[img]), 1).hide)
        self.assertIsNone(filters.match_post(fl[2:3], SITE, post(5, ""), 1))
        t = thread([post(1, "op"), post(2, "a"), post(3, "b")])
        self.assertTrue(filters.match_thread(fl[3:], SITE, t).top)

    def test_errors(self):
        _fl, err = filters.parse("sem barra\n/(/\n/a/;nada\n/a/;highlight:naoexiste\n")
        self.assertEqual(len(err), 4)

    def test_site_board_scoping(self):
        fl, _ = filters.parse("/a/;boards:4chan/g\n/b/;exclude:g\n")
        self.assertTrue(filters.match_post(fl, SITE, post(2, "a"), 1))
        self.assertIsNone(filters.match_post(fl, SITE, post(2, "b"), 1))


class StorageTests(unittest.TestCase):
    def setUp(self):
        self.db = Storage(Path(tempfile.mkdtemp()) / "t.db")
        self.events = []
        self.db.connect(self.events.append)
        self.t = thread([post(1, "op", subject="Assunto"), post(2, '<a href="#p1" class="quotelink">&gt;&gt;1</a>'),
                         post(3, "c")], title="Assunto")

    def test_history_saved_watched(self):
        st = self.db.thread_opened(SITE, self.t)
        self.assertEqual(st.last_seen_post, 3)
        self.assertEqual([h.thread_id for h in self.db.history()], [1])
        self.db.set_saved(SITE, self.t, True)
        snap = self.db.saved_threads()[0].snapshot
        self.assertEqual([p.id for p in snap.posts], [1, 2, 3])
        self.db.set_watched(SITE, self.t, True)
        self.db.set_unseen("4chan", "g", 1, 4, 7)
        self.assertEqual(self.db.total_unseen(), 4)
        self.db.mark_seen("4chan", "g", 1, 7)
        self.assertEqual(self.db.total_unseen(), 0)
        self.db.clear_history()
        self.assertEqual(self.db.history(), [])
        self.assertEqual(len(self.db.saved_threads()), 1)     # saved survives clearing history
        self.assertIn("saved", self.events)

    def test_posts_and_hidden(self):
        p = self.t.posts[1]
        self.db.set_post_saved("4chan", p, True)
        self.assertTrue(self.db.is_post_saved("4chan", "g", 2))
        self.assertEqual(self.db.saved_posts()[0][1].text, p.text)
        self.db.set_post_hidden("4chan", "g", 1, 3, True)
        self.assertEqual(self.db.hidden_posts("4chan", "g", 1), {3})
        self.db.set_thread_hidden("4chan", "g", 1, True)
        self.assertEqual(self.db.hidden_threads("4chan", "g"), {1})
        self.db.set_value("tabs", {"tabs": [{"site": "4chan"}]})
        self.assertEqual(self.db.get_value("tabs")["tabs"][0]["site"], "4chan")

    def test_roundtrip(self):
        t2 = thread_from_dict(thread_to_dict(self.t))
        self.assertEqual(t2.title, "Assunto")
        self.assertEqual(t2.posts[1].time, NOW)


if __name__ == "__main__":
    unittest.main()
