# SPDX-License-Identifier: GPL-3.0-or-later
"""Phase 5: more site types and archives, offline."""
import os
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import test_sites  # noqa: E402,F401  (base fixtures + BRIGHT_FIXTURES)

FX = os.environ["BRIGHT_FIXTURES"]
subprocess.run([sys.executable, os.path.join(ROOT, "tests", "make_more_fixtures.py"), FX], check=True,
               capture_output=True)

from bright import net  # noqa: E402
from langs import InLanguage  # noqa: E402
from bright.posting import CaptchaNeeded, DraftFile, DraftPost, GridCaptcha, ImageCaptcha  # noqa: E402
from bright.sites import TYPES, make_site  # noqa: E402
from bright.sites.archives import SearchQuery, make_archive  # noqa: E402
from bright.spans import iter_spans, plain_text, to_markup  # noqa: E402


def kinds(spans):
    return [s.kind for s in iter_spans(spans)]


class VichanFamilyTests(unittest.TestCase):
    def test_lainchan_org_boards_from_html(self):
        site = make_site("lainchan", {"type": "lainchan_org", "name": "lainchan", "baseUrl": "lainchan.org"})
        self.assertEqual([b.name for b in site.get_boards()], ["λ", "Δ", "cyb"])

    def test_lainchan2_html_thumbnails_and_flags(self):
        site = make_site("l2", {"type": "lainchan2", "name": "L2", "baseUrl": "l2.example",
                                "imageThumbnailExtension": "", "defaultUsername": "Anon",
                                "boardsPath": "/", "boards": [{"name": "b", "title": "Random", "isWorksafe": False}]})
        self.assertEqual([b.name for b in site.get_boards()], ["b"])
        cat = site.get_catalog("b")
        self.assertEqual(cat[0].attachments[0].thumbnail_url, "https://l2.example/b/thumb/1700000000001.webp")
        t = site.get_thread("b", 10)
        self.assertEqual(t.posts[0].flag.name, "Brasil")
        self.assertEqual(t.posts[1].flag.image_url, "https://l2.example/static/flags/pt.png")
        self.assertEqual(t.posts[0].replied_by, [11])

    def test_frenschan_securimage(self):
        site = make_site("frens", {"type": "frenschan", "name": "frens", "baseUrl": "frenschan.org"})
        req = site.captcha_request("b", None)
        self.assertIsInstance(req, ImageCaptcha)
        data, extra = req.fetch()
        self.assertTrue(data.startswith(b"\x89PNG"))
        self.assertEqual(extra, {"captcha_cookie": "c00k1e"})
        self.assertEqual(req.field, "captcha_text")

    def test_other_variants_build(self):
        for t in ("wizchan", "erischan", "soyjak", "8kun"):
            site = make_site(t, {"type": t, "name": t, "baseUrl": f"{t}.example", "sysUrl": f"sys.{t}.example",
                                 "boardsPath": "/", "defaultUsername": "Anon"})
            self.assertEqual(site.type, t)
        self.assertEqual(make_site("s", {"type": "soyjak", "name": "s", "baseUrl": "s.x"}).res, "thread")
        k = make_site("k", {"type": "8kun", "name": "k", "baseUrl": "8kun.top", "sysUrl": "sys.8kun.top",
                            "imageUrl": "media.128ducks.com"})
        self.assertEqual(k.attachment_url("v", "ab.png"), "https://media.128ducks.com/file_store/ab.png")


class JsChanTests(InLanguage, unittest.TestCase):
    def setUp(self):
        self.site = make_site("js", {"type": "jschan", "name": "JS", "baseUrl": "jschan.example",
                                     "faviconPath": "/favicon.ico"})

    def test_read(self):
        boards = self.site.get_boards()
        self.assertEqual([b.name for b in boards], ["", "b", "tech"])
        self.assertEqual(self.site.format_board(""), "Tudo")
        cat = self.site.get_catalog("tech")
        self.assertEqual((cat[0].id, cat[0].title, cat[0].reply_count), (1, "Primeira", 2))
        a = cat[0].attachments[0]
        self.assertEqual(a.url, "https://jschan.example/file/aa11.png")
        self.assertEqual(a.thumbnail_url, "https://jschan.example/file/thumb/aa11.webp")
        self.assertEqual((a.width, a.height), (640, 480))
        t = self.site.get_thread("tech", 1)
        self.assertEqual([p.id for p in t.posts], [1, 2, 3])
        self.assertEqual(t.posts[0].replied_by, [2])
        self.assertEqual(t.posts[0].flag.name, "Brasil")
        k = kinds(self.site.spans(t.posts[1]))
        self.assertIn("quotelink", k)
        self.assertIn("pink", k)
        self.assertIn("spoiler", k)
        self.assertIn("code", kinds(self.site.spans(t.posts[2])))
        self.assertIn("heading", kinds(self.site.spans(t.posts[0])))
        self.assertIn("(OP)", to_markup(self.site.spans(t.posts[1]), op_id=1, thread_id=1))

    def test_post_with_grid_captcha(self):
        draft = DraftPost("tech", 1, text="oi jschan")
        with self.assertRaises(CaptchaNeeded) as cm:
            self.site.submit_post(draft)
        req = cm.exception.request
        self.assertIsInstance(req, GridCaptcha)
        img, extra = req.fetch()
        self.assertEqual(extra, {"captchaid": "0123abcd"})
        r = self.site.submit_post(draft, {"captcha": [5, 1, 9], **extra})
        self.assertEqual((r.thread_id, r.post_id), (1, 4))
        sent = net.LAST_FIXTURE_POST
        self.assertEqual(sent["fields"]["captcha"], [1, 5, 9])
        self.assertEqual(sent["fields"]["message"], "oi jschan")
        self.assertEqual(sent["headers"]["Cookie"], "captchaid=0123abcd")

    def test_delete(self):
        site = make_site("js", {"type": "jschan", "name": "JS", "baseUrl": "jschan.example",
                                "deletingCaptcha": "none"})
        self.assertTrue(site.delete_post("tech", 1, 3, "pw"))
        self.assertEqual(net.LAST_FIXTURE_POST["fields"]["checkedposts"], "3")


class LynxchanTests(unittest.TestCase):
    def setUp(self):
        self.site = make_site("lx", {"type": "lynxchan", "name": "Lynx", "baseUrl": "lynx.example"})

    def test_read(self):
        boards = self.site.get_boards()
        self.assertEqual([(b.name, b.title, b.is_worksafe) for b in boards],
                         [("b", "Aleatório", False), ("v", "Video games", True)])
        cat = self.site.get_catalog("b")
        self.assertEqual((cat[0].id, cat[0].title, cat[0].reply_count), (100, "Lynx thread", 2))
        self.assertEqual(cat[0].attachments[0].url, "https://lynx.example/.media/abc123.png")
        self.assertEqual(self.site.board_info["b"]["maxFileSize"], 16 * 1024 * 1024)
        t = self.site.get_thread("b", 100)
        self.assertEqual([p.id for p in t.posts], [100, 101, 102])
        self.assertEqual(t.posts[0].replied_by, [101])
        self.assertEqual(t.posts[1].flag.name, "Brasil")
        self.assertIn("pink", kinds(self.site.spans(t.posts[2])))
        self.assertIn("quote", kinds(self.site.spans(t.posts[0])))

    def test_post(self):
        # captchaMode 1 = only new threads need a captcha
        self.assertIsNone(self.site.captcha_request("b", 100))
        self.assertIsNotNone(self.site.captcha_request("b", None))
        tmp = os.path.join(FX, "upload.png")
        with open(tmp, "wb") as f:
            f.write(b"\x89PNG\r\n\x1a\nfake")
        r = self.site.submit_post(DraftPost("b", 100, text="resposta", files=[DraftFile(tmp, spoiler=True)]))
        self.assertEqual((r.thread_id, r.post_id), (100, 103))
        f = net.LAST_FIXTURE_POST["fields"]
        self.assertEqual((f["boardUri"], f["threadId"], f["message"]), ("b", "100", "resposta"))
        self.assertEqual(f["fileSpoiler"], ["spoiler"])
        self.assertEqual(net.LAST_FIXTURE_POST["files"]["files"], ["upload.png"])
        with self.assertRaises(CaptchaNeeded):
            self.site.submit_post(DraftPost("b", None, text="nova"))
        r = self.site.submit_post(DraftPost("b", None, text="nova"), {"captcha": "abc", "captchaId": "id1"})
        self.assertEqual(r.thread_id, 200)
        self.assertTrue(self.site.delete_post("b", 100, 103, "pw"))
        self.assertEqual(net.LAST_FIXTURE_POST["fields"]["b-100-103"], "true")

    def test_8chan_is_lynxchan(self):
        s = make_site("8", {"type": "8chan", "name": "8chan", "baseUrl": "8chan.moe"})
        self.assertEqual(s.web_url("v", 1, 2), "https://8chan.moe/v/res/1.html#2")


class ArchiveTests(unittest.TestCase):
    def setUp(self):
        self.arch = make_archive({"type": "foolfuuka", "name": "Arquivo", "baseUrl": "archive.example"})

    def test_thread(self):
        self.assertTrue(self.arch.has_board("g"))
        self.assertFalse(self.arch.has_board("pol"))
        t = self.arch.get_thread("g", 5000)
        self.assertEqual(t.archive_name, "Arquivo")
        self.assertEqual([p.id for p in t.posts], [5000, 5001, 5002])
        self.assertEqual(t.title, "Arquivada")
        self.assertEqual(t.posts[0].replied_by, [5001])
        self.assertEqual(t.posts[1].replied_by, [5002])
        self.assertEqual(t.attachments[0].url, "https://archive.example/g/image/1700000000123.jpg")
        self.assertEqual(t.attachments[0].size_in_bytes, 123456)
        self.assertEqual(plain_text(self.arch.spans(t.posts[0])), "Thread morta\n>arquivo")

    def test_site_falls_back_to_archive(self):
        site = make_site("4chan", {"type": "4chan", "name": "4chan",
                                   "archives": [{"type": "foolfuuka", "name": "Arquivo",
                                                 "baseUrl": "archive.example"}, {"type": "desconhecido"}]})
        self.assertEqual(len(site.archives), 1)
        with self.assertRaises(net.HTTPError):
            site.get_thread("g", 5000)
        t = site.get_archived_thread("g", 5000)
        self.assertEqual(t.id, 5000)
        with self.assertRaises(Exception):
            site.get_archived_thread("pol", 1)

    def test_search(self):
        res = self.arch.search(SearchQuery(text="gnome", boards=["g"]))
        self.assertEqual(res.count, 2)
        self.assertEqual(len(res.results), 2)
        op, reply = res.results
        self.assertEqual((op.id, op.title), (5000, "GNOME 50"))
        self.assertEqual(op.attachments[0].size_in_bytes, 120 * 1024)
        self.assertEqual((reply.id, reply.thread_id), (5003, 5000))
        self.assertEqual(plain_text(self.arch.spans(reply)), "uso gnome desde 2010")


class GatewayTests(unittest.TestCase):
    def test_browser_check_detected(self):
        site = make_site("cf", {"type": "lainchan", "name": "cf", "baseUrl": "cf.example"})
        with self.assertRaises(net.GatewayRequired) as cm:
            site.get_catalog("b")
        self.assertEqual(cm.exception.page, "https://cf.example/")

    def test_cookie_import(self):
        net.import_cookies([("cf.example", "/", "cf_clearance", "ok", True, None)])
        self.assertEqual(net.cookie_value("cf.example", "cf_clearance"), "ok")

    def test_all_types_registered(self):
        for t in ("lainchan", "lainchan_org", "lainchan2", "wizchan", "frenschan", "erischan", "soyjak", "8kun",
                  "4chan", "jschan", "lynxchan", "8chan", "hackernews", "reddit", "dvach", "futaba", "karachan",
                  "xenforo", "jforum"):
            self.assertIn(t, TYPES)


class TreeSiteTests(unittest.TestCase):
    def test_hackernews(self):
        site = make_site("hn", {"type": "hackernews", "name": "Hacker News"})
        self.assertEqual(site.format_board("ask"), "Ask HN")
        cat = site.get_catalog("top")
        self.assertEqual([t.id for t in cat], [8001, 8002])          # deleted item dropped
        self.assertEqual(cat[0].attachments[0].type.value, "url")
        self.assertEqual(cat[0].attachments[0].filename, "gnome.org")
        self.assertEqual(cat[0].op.score, 512)
        self.assertEqual(plain_text(site.spans(cat[1].op)), "Qual vocês usam?\nPergunto por curiosidade.")
        t = site.get_thread("top", 8001)
        self.assertEqual([(p.id, p.depth, p.parent_id) for p in t.posts],
                         [(8001, 0, None), (8101, 1, 8001), (8102, 2, 8101), (8103, 1, 8001)])
        self.assertEqual(t.post_by_id(8101).replied_by, [8102])
        self.assertIn("quote", kinds(site.spans(t.post_by_id(8101))))

    def test_reddit(self):
        from bright.sites.reddit import from_reddit_id, to_reddit_id
        self.assertEqual(to_reddit_id(from_reddit_id("abc12")), "abc12")
        site = make_site("reddit", {"type": "reddit", "name": "Reddit"})
        self.assertEqual([b.name for b in site.get_boards()], ["gnome", "linux"])
        cat = site.get_catalog("gnome")
        img, gal, vid, link = cat
        self.assertTrue(img.is_sticky)
        self.assertEqual(img.attachments[0].thumbnail_url, "https://preview.redd.it/tema.png?width=320&s=x")
        self.assertEqual([a.url for a in gal.attachments], ["https://i.redd.it/m1.png", "https://i.redd.it/m2.jpg"])
        self.assertEqual((vid.attachments[0].type.value, vid.attachments[0].url),
                         ("mp4", "https://v.redd.it/xyz/DASH_720.mp4"))
        self.assertEqual((link.attachments[0].type.value, link.attachments[0].filename), ("url", "blogs.gnome.org"))
        t = site.get_thread("gnome", from_reddit_id("abc12"))
        self.assertEqual([(p.depth, p.score) for p in t.posts], [(0, 99), (1, 10), (2, 3), (1, -2)])
        op_links = [s for s in iter_spans(site.spans(t.op)) if s.kind == "link"]
        self.assertEqual(op_links[0].href, "https://www.reddit.com/r/linux")
        k = kinds(site.spans(t.posts[1]))
        self.assertIn("quote", k)
        self.assertIn("spoiler", k)
        self.assertEqual(t.posts[1].replied_by, [t.posts[2].id])
        self.assertEqual(site.web_url("gnome", t.id), "https://www.reddit.com/r/gnome/comments/abc12/")


class MoreImageboardTests(unittest.TestCase):
    def test_dvach(self):
        site = make_site("2ch", {"type": "dvach", "name": "2ch", "baseUrl": "2ch.example"})
        boards = site.get_boards()
        self.assertEqual([(b.name, b.is_worksafe) for b in boards], [("b", True), ("e", False)])
        self.assertEqual(boards[0].max_image_size_bytes, 20480 * 1024)
        cat = site.get_catalog("b")
        self.assertEqual((cat[0].posts[0].poster_id, cat[0].posts[0].name), ("ID: Abc", "Аноним"))
        self.assertEqual(cat[0].attachments[0].url, "https://2ch.example/b/src/900/17000.png")
        t = site.get_thread("b", 900)
        self.assertEqual(t.op.replied_by, [901])
        self.assertEqual(t.op.flag.image_url, "https://2ch.example/flags/RU.png")
        self.assertEqual(t.op.poster_id, "OP")

    def test_futaba(self):
        site = make_site("2chan", {"type": "futaba", "name": "Futaba", "baseUrl": "www.2chan.example",
                                   "maxUploadSizeBytes": 2000000})
        self.assertEqual([b.name for b in site.get_boards()], ["b", "id"])
        self.assertEqual(site.web_url("id", 5), "https://may.2chan.example/id/res/5.htm")
        cat = site.get_catalog("b")
        self.assertEqual(cat[0].reply_count, 7)
        t = site.get_thread("b", 1234)
        op, r1, r2 = t.posts
        self.assertEqual(op.attachments[0].url, "https://img.2chan.example/b/src/1234.jpg")
        self.assertEqual(op.attachments[0].size_in_bytes, 54321)
        self.assertEqual(op.name, "としあき")
        self.assertEqual(op.time.hour, 10)
        self.assertEqual(r1.quotes, [1234])          # ">二行目" resolved to the OP by its text
        self.assertEqual(r2.quotes, [1235])          # ">No.1235"
        self.assertEqual(r2.score, 3)
        self.assertEqual(op.replied_by, [1235])

    def test_karachan(self):
        site = make_site("kara", {"type": "karachan", "name": "Karachan", "baseUrl": "karachan.example"})
        self.assertEqual([b.name for b in site.get_boards()], ["b"])
        cat = site.get_catalog("b")
        self.assertEqual(cat[0].reply_count, 11)
        t = site.get_thread("b", 700)
        self.assertEqual(t.title, "Temat")
        self.assertEqual(t.op.poster_id, "Ab12")
        a = t.op.attachments[0]
        self.assertEqual((a.url, a.width, a.size_in_bytes), ("https://karachan.example/b/src/700.png", 640, 12800))
        self.assertIn("spoiler", kinds(site.spans(t.op)))
        self.assertEqual(t.op.replied_by, [701])
        self.assertNotIn("junk", plain_text(site.spans(t.posts[1])))

    def test_karachan_2026(self):
        # the layout seen in the real test (2026-12-19)
        site = make_site("kara2", {"type": "karachan", "name": "Karachan", "baseUrl": "karachan2.example"})
        self.assertEqual([(b.name, b.title) for b in site.get_boards()], [("c", "Programowanie"), ("b", "Random")])
        a = site.get_catalog("c")[0].attachments[0]
        self.assertEqual((a.filename, a.width, a.height, a.size_in_bytes), ("kot.png", 640, 480, 12800))


class ForumTests(unittest.TestCase):
    def test_xenforo(self):
        site = make_site("xf", {"type": "xenforo", "name": "Fórum", "baseUrl": "forum.example",
                                "basePath": "/community", "faviconPath": "/favicon.ico", "postsPerPage": 20})
        self.assertEqual([b.name for b in site.get_boards()], ["linux.12"])
        self.assertEqual(site.format_board("linux.12"), "Linux")
        cat = site.get_catalog("linux.12")
        self.assertEqual((cat[0].id, cat[0].reply_count, cat[0].title), (555, 1200, "[Dúvida] GNOME no Fedora"))
        t = site.get_thread("linux.12", 555)
        self.assertEqual(t.title, "[Dúvida] GNOME no Fedora")
        ids = [p.id for p in t.posts]
        self.assertEqual(ids, [555, 9002, -2, 9999])        # page 1, gap for 2..59, last page
        self.assertEqual(t.op.attachments[0].url, "https://forum.example/data/attachments/print.png")
        self.assertIn("quote", kinds(site.spans(t.posts[1])))
        gap_links = [s.href for s in iter_spans(site.spans(t.posts[2])) if s.kind == "link"]
        self.assertEqual(gap_links, ["https://forum.example/community/threads/555/page-2"])

    def test_jforum(self):
        site = make_site("jf", {"type": "jforum", "name": "JF", "baseUrl": "jforum.example",
                                "basePath": "/forums", "faviconPath": "/favicon.ico"})
        boards = site.get_boards()
        self.assertEqual(boards[0].name, "7.Geral")
        self.assertEqual(site.format_board("7.Geral"), "Geral")
        cat = site.get_catalog("7.Geral")
        self.assertEqual((cat[0].id, cat[0].reply_count, cat[0].op.name), (321, 4, "jose"))
        t = site.get_thread("7.Geral", 321)
        self.assertEqual([p.name for p in t.posts], ["jose", "ana"])
        text = plain_text(site.spans(t.op))
        self.assertIn("vermelho", text)
        self.assertNotIn("escondido", text)
        self.assertEqual(t.op.time.day, 14)


class MoreArchiveTests(unittest.TestCase):
    def test_ayase_quart(self):
        arch = make_archive({"type": "ayase_quart", "name": "AQ", "baseUrl": "aq.example"})
        self.assertTrue(arch.has_board("g"))
        t = arch.get_thread("g", 6000)
        self.assertEqual((t.title, len(t.posts)), ("Arquivado", 2))
        self.assertEqual(t.op.attachments[0].url, "https://aq.example/media/g/tux.png")
        self.assertEqual(t.op.attachments[0].size_in_bytes, 1536)
        self.assertEqual(t.op.replied_by, [6001])
        res = arch.search(SearchQuery(text="tux", boards=["g"]))
        self.assertEqual((res.count, len(res.results), res.results[0].id), (1, 1, 6000))

    def test_fuuka(self):
        arch = make_archive({"type": "fuuka", "name": "Fuuka", "baseUrl": "fuuka.example",
                             "boards": [{"name": "a", "title": "Anime"}]})
        t = arch.get_thread("a", 7000)
        self.assertEqual((t.title, [p.id for p in t.posts]), ("Velho", [7000, 7001]))
        a = t.op.attachments[0]
        self.assertEqual((a.url, a.thumbnail_url, a.filename),
                         ("https://fuuka.example/data/a/img/0000/70/7000123.jpg",
                          "https://fuuka.example/data/a/thumb/0000/70/7000123s.jpg", "anime.jpg"))
        self.assertEqual(t.op.replied_by, [7001])
        self.assertIn("quote", kinds(arch.spans(t.posts[1])))


if __name__ == "__main__":
    unittest.main()
