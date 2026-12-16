import unittest

from bright import links
from bright.sites import make_site


def sites():
    return [make_site("4chan", {"type": "4chan", "name": "4chan"}),
            make_site("examplechan", {"type": "lainchan", "name": "examplechan", "baseUrl": "boards.example.test"}),
            make_site("reddit", {"type": "reddit", "name": "Reddit"}),
            make_site("hn", {"type": "hackernews", "name": "Hacker News"})]


class LinkTests(unittest.TestCase):
    def test_4chan_thread_and_post(self):
        t = links.resolve("https://boards.4chan.org/g/thread/123456#p123460", sites())
        self.assertEqual((t.site.key, t.board, t.thread_id, t.post_id), ("4chan", "g", 123456, 123460))

    def test_4chan_board_without_scheme(self):
        t = links.resolve("boards.4chan.org/g/", sites())
        self.assertEqual((t.site.key, t.board, t.thread_id), ("4chan", "g", None))

    def test_lainchan(self):
        t = links.resolve("https://boards.example.test/tech/res/424.html", sites())
        self.assertEqual((t.site.key, t.board, t.thread_id), ("examplechan", "tech", 424))

    def test_reddit(self):
        t = links.resolve("https://www.reddit.com/r/gnome/comments/1abcde/some_title/", sites())
        self.assertIsNotNone(t)
        self.assertEqual((t.site.key, t.board), ("reddit", "gnome"))

    def test_hackernews_item(self):
        t = links.resolve("https://news.ycombinator.com/item?id=4242", sites())
        self.assertEqual((t.site.key, t.thread_id), ("hn", 4242))

    def test_unknown(self):
        self.assertIsNone(links.resolve("https://example.com/foo", sites()))


if __name__ == "__main__":
    unittest.main()
