# SPDX-License-Identifier: GPL-3.0-or-later
"""Fixes brought over from the original Chance (commits from 2026-11-29 to 2026-12-07)."""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from bright import errors, net  # noqa: E402
from bright.sites import make_site  # noqa: E402
from bright.sites.base import ArchivesFailed, Site  # noqa: E402
from bright.spans import iter_spans, make_spans  # noqa: E402
from langs import InLanguage  # noqa: E402


class RedditLinkTextTests(unittest.TestCase):
    """a8b993a6: Reddit escapes link text twice."""

    def test_entities(self):
        spans = make_spans('<p><a href="https://example.com/?a=1&amp;b=2">a &amp;amp; b</a></p>', "gnome", 1, "reddit")
        links = [s for s in iter_spans(spans) if s.kind == "link"]
        self.assertEqual(links[0].text, "a & b")


class HackerNewsReplyCountTests(unittest.TestCase):
    """a4ba7374: the thread uses the catalog's count (HN "descendants")."""

    def test_uses_descendants(self):
        site = make_site("hn", {"type": "hackernews", "name": "Hacker News"})
        algolia = {"id": 5, "created_at_i": 0, "author": "pg", "title": "T", "type": "story", "children": [
            {"id": 6, "created_at_i": 1, "author": "a", "text": "x", "children": []}]}

        def fake(url, *a, **k):
            return {"id": 5, "descendants": 4} if "firebaseio" in url else algolia
        with mock.patch.object(net, "get_json", side_effect=fake):
            self.assertEqual(site.get_thread("top", 5).reply_count, 4)

        def no_firebase(url, *a, **k):
            if "firebaseio" in url:
                raise net.HTTPError(500, url)
            return algolia
        with mock.patch.object(net, "get_json", side_effect=no_firebase):
            self.assertEqual(site.get_thread("top", 5).reply_count, 1)


class _Archive:
    def __init__(self, name, exc):
        self.name, self.exc = name, exc

    def get_thread(self, board, thread_id):
        raise self.exc


class _Site:
    get_archived_thread = Site.get_archived_thread

    def __init__(self, archives):
        self.archives = archives

    def archives_for(self, board):
        return self.archives

    def web_url(self, board, thread_id=None):
        return "https://example.com/"


class ArchiveErrorsTests(InLanguage, unittest.TestCase):
    """8c3ebe43: keep every archive's error when none of them works."""

    def test_all_not_found(self):
        site = _Site([_Archive("a", net.HTTPError(404, "u")), _Archive("b", net.HTTPError(404, "v"))])
        with self.assertRaises(net.HTTPError) as cm:
            site.get_archived_thread("g", 1)
        self.assertEqual(cm.exception.status, 404)

    def test_keeps_every_error(self):
        site = _Site([_Archive("desu", net.HTTPError(404, "u")), _Archive("4plebs", net.HTTPError(503, "v"))])
        with self.assertRaises(ArchivesFailed) as cm:
            site.get_archived_thread("g", 1)
        self.assertIn("desu", errors.detail(cm.exception))
        self.assertIn("4plebs", errors.detail(cm.exception))
        self.assertEqual(errors.describe(cm.exception), "O site está fora do ar ou com problemas")


if __name__ == "__main__":
    unittest.main()
