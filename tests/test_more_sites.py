# SPDX-License-Identifier: GPL-3.0-or-later
"""Phase 5: more site types and archives, offline."""
import os
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import test_sites  # noqa: E402,F401  (base fixtures + CHANCE_FIXTURES)

FX = os.environ["CHANCE_FIXTURES"]
subprocess.run([sys.executable, os.path.join(ROOT, "tests", "make_more_fixtures.py"), FX], check=True,
               capture_output=True)

from chance import net  # noqa: E402
from chance.posting import CaptchaNeeded, DraftFile, DraftPost, GridCaptcha, ImageCaptcha  # noqa: E402
from chance.sites import TYPES, make_site  # noqa: E402
from chance.sites.archives import SearchQuery, make_archive  # noqa: E402
from chance.spans import iter_spans, plain_text, to_markup  # noqa: E402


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


class JsChanTests(unittest.TestCase):
    def setUp(self):
        self.site = make_site("js", {"type": "jschan", "name": "JS", "baseUrl": "jschan.example",
                                     "faviconPath": "/favicon.ico"})

    def test_read(self):
        boards = self.site.get_boards()
        self.assertEqual([b.name for b in boards], ["", "b", "tech"])
        self.assertEqual(self.site.format_board(""), "JS")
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
                  "4chan", "jschan", "lynxchan", "8chan"):
            self.assertIn(t, TYPES)


if __name__ == "__main__":
    unittest.main()
