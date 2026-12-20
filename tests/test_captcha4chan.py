# SPDX-License-Identifier: GPL-3.0-or-later
"""4chan's captcha in the app (bright/captcha4chan.py and Site4Chan posting)."""
import base64
import json
import os
import random
import sys
import unittest
from pathlib import Path

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import test_sites  # noqa: E402,F401  (builds the fixtures and sets BRIGHT_FIXTURES)

from bright import captcha4chan as c4, net  # noqa: E402
from bright.posting import (CaptchaNeeded, Chan4Captcha, DraftPost, FormResponse, PostFailed,  # noqa: E402
                            WebPostingRequired)
from bright.sites import BUILTIN_SITES, make_site  # noqa: E402

FX = Path(os.environ["BRIGHT_FIXTURES"])
PNG = base64.b64encode(b"\x89PNG fake").decode()


def blobs(seed, slide, fw=120, h=50, bw=180):
    """Letters-and-background pair: black blobs on white that continue from
    the letters into the background when it is slid by `slide`."""
    rnd = random.Random(seed)
    def disc(n, w):
        return [(rnd.uniform(-20, w + 20), rnd.uniform(0, h), rnd.uniform(3, 8)) for _ in range(n)]
    pic, other, holes = disc(70, bw + 60), disc(50, bw), disc(18, fw)
    def ink(pts, x, y):
        return 20 if any((x - px) ** 2 + (y - py) ** 2 < r * r for px, py, r in pts) else 235
    fg, bg = bytearray(fw * h * 4), bytearray(bw * h * 4)
    for y in range(h):
        for x in range(fw):
            if any((x - cx) ** 2 + (y - cy) ** 2 < r * r for cx, cy, r in holes):
                v = ink(pic, x, y)
                fg[4 * (x + y * fw):4 * (x + y * fw) + 4] = bytes((v, v, v, 255))
        for x in range(bw):
            xs = x - slide
            inside = 0 <= xs < fw and fg[4 * (xs + y * fw) + 3] == 0
            v = ink(pic, xs, y) if inside else ink(other, x, y)
            bg[4 * (x + y * bw):4 * (x + y * bw) + 4] = bytes((v, v, v, 255))
    return bytes(fg), fw, h, bytes(bg), bw, h

def noise(seed):
    rnd = random.Random(seed)
    fw, h = rnd.randint(30, 80), rnd.randint(20, 40)
    bw = fw + rnd.randint(2, 40)
    fg = bytearray()
    for _ in range(fw * h):
        v = rnd.randrange(256)
        fg += bytes((v, v, v, rnd.choice((0, 0, 255, 255, 128))))
    bg = bytes(rnd.randrange(256) if i % 4 != 3 else 255 for i in range(bw * h * 4))
    return bytes(fg), fw, h, bg, bw, h



class MessageMarkupTests(unittest.TestCase):
    def test_link_kept_tags_dropped(self):
        # what 4chan sent during the real test (2026-12-19)
        msg = ('Please wait a while before making a thread or verify your email '
               '<a target="_blank" href="https://sys.4chan.org/signin">here</a>.')
        self.assertEqual(c4.message_markup(msg),
                         'Please wait a while before making a thread or verify your email '
                         '<a href="https://sys.4chan.org/signin">here</a>.')

    def test_plain_text_escaped(self):
        self.assertEqual(c4.message_markup("a < b & <b>c</b>"), "a &lt; b &amp; c")
        self.assertEqual(c4.message_markup('<a href="javascript:x()">x</a>'), "x")


class ChallengeTests(unittest.TestCase):
    def test_json_and_page(self):
        data = {"challenge": "abc", "ttl": 120, "img": PNG}
        self.assertEqual(c4.parse_twister(json.dumps(data)), data)
        self.assertEqual(c4.parse_twister(json.dumps({"twister": data})), data)
        page = ('<html><script>window.parent.postMessage({"twister": %s}, "*");</script></html>'
                % json.dumps(data))
        self.assertEqual(c4.parse_twister(page.encode()), data)
        with self.assertRaises(c4.NeedsBrowser):
            c4.parse_twister("<html>Something else</html>")

    def test_kinds(self):
        ch = c4.read_challenge({"challenge": "abc", "ttl": 120, "img": PNG, "bg": PNG, "bg_width": 349}, now=100)
        self.assertEqual((ch.kind, ch.bg_width, ch.fg), ("slider", 349, b"\x89PNG fake"))
        self.assertAlmostEqual(ch.remaining(now=130), 90)
        self.assertEqual(c4.read_challenge({"challenge": "abc", "ttl": 9, "img": PNG}).kind, "text")
        noop = c4.read_challenge({"challenge": "noop", "ttl": 60})
        self.assertTrue(noop.instant)
        tasks = c4.read_challenge({"challenge": "t", "ttl": 60, "tasks": [
            {"items": [PNG, PNG, PNG], "str": "Use the scroll bar below to select the <b>odd</b> one"
                                              "<span style=\"display:none\"> decoy</span>, then click Next."},
            {"items": [PNG], "img": PNG},
            {"items": [PNG], "img": PNG, "str": "Find the image that contains the object on the right"},
            {"items": [PNG], "str": 'Find the image that contains the object on the right'
                                    '<img src="data:image/png;base64,iVBORyBmYWtl" style="float:right">'
                                    '<img src="data:image/png;base64,ZGVjb3k=" style="display:none">'}]})
        self.assertEqual(tasks.kind, "tasks")
        self.assertEqual(tasks.tasks[0].question, "Select the odd one")
        self.assertEqual(len(tasks.tasks[0].choices), 3)
        self.assertEqual(tasks.tasks[1].question_image, b"\x89PNG fake")
        # a question and its picture together: "the object on the right" is
        # the picture, so both are kept
        self.assertEqual(tasks.tasks[2].question, "Find the image that contains the object on the right")
        self.assertEqual(tasks.tasks[2].question_image, b"\x89PNG fake")
        # 4chan puts that picture inside the question's HTML, floated right
        # (Chance shows it there too); hidden decoy pictures are skipped
        self.assertEqual(tasks.tasks[3].question, "Find the image that contains the object on the right")
        self.assertEqual(tasks.tasks[3].question_image, b"\x89PNG fake")
        self.assertFalse(tasks.instant)

    def test_refusals(self):
        with self.assertRaises(c4.NeedsBrowser):          # hCaptcha first
            c4.read_challenge({"mpcd": True})
        with self.assertRaises(c4.Cooldown) as cm:
            c4.read_challenge({"pcd": 30, "pcd_msg": "Please wait"})
        self.assertEqual((str(cm.exception), cm.exception.seconds), ("Please wait", 30))
        with self.assertRaises(c4.Cooldown):
            c4.read_challenge({"error": "Too fast", "cd": 12})
        with self.assertRaises(c4.ChallengeError):
            c4.read_challenge({"error": "Banned"})
        with self.assertRaises(c4.NeedsBrowser):          # new format we don't know
            c4.read_challenge({"something": 1})
        ch = c4.read_challenge({"challenge": "a", "ttl": 60, "img": PNG, "cd": 10}, now=5)
        self.assertEqual(ch.try_again, 15)

    def test_ticket(self):
        self.assertIsNone(c4.ticket_update({}))
        self.assertEqual(c4.ticket_update({"ticket": "xyz"}), "xyz")
        for falsy in (False, 0, "", None):
            self.assertEqual(c4.ticket_update({"ticket": falsy}), "")

    def test_question_text(self):
        html = ('select <span style="visibility:hidden">no</span><b>two</b>'
                '<i style="opacity: 0">x</i><span style="width:1px">y</span> cats')
        self.assertEqual(c4.question_text(html), "Select two cats")

    def test_clean_answer(self):
        site = make_site("4chan", BUILTIN_SITES["4chan"])
        letters, remap = site.captcha_letters, site.captcha_remap
        self.assertEqual(c4.clean_answer("ab0 o-8z", letters, remap), "A80082")
        self.assertEqual(c4.clean_answer("xyz", [], {}), "XYZ")


class AlignTests(unittest.TestCase):
    # Answers of Chance's own _alignImage (Dart, built from moffatman/chan)
    # for the same pictures: the port must give exactly the same slide.
    BLOBS = [(1, 12, 11), (2, 30, 56), (3, 47, 47), (4, 5, 4), (5, 22, 55), (6, 40, 29)]
    NOISE = [(0, 3), (1, 3), (2, 3), (3, 2), (4, 2), (5, 0)]

    def test_same_as_chance(self):
        for seed, slide, chance in self.BLOBS:
            self.assertEqual(c4.align(*blobs(seed, slide)), chance, (seed, slide))
        for seed, chance in self.NOISE:
            self.assertEqual(c4.align(*noise(seed)), chance, seed)

    def test_no_room(self):
        fg, fw, h, bg, bw, _h = noise(0)
        self.assertEqual(c4.align(fg, fw, h, fg, fw, h), 0)
        self.assertEqual(c4.align(fg, fw, h, bg, bw, h, bg_width=fw), 0)

    def test_to_rgba(self):
        rgb = bytes([1, 2, 3, 4, 5, 6, 0, 0])        # 2×1 RGB, rowstride 8
        self.assertEqual(c4.to_rgba(rgb, 2, 1, 8, 3), bytes([1, 2, 3, 255, 4, 5, 6, 255]))
        rgba = bytes(range(8))
        self.assertEqual(c4.to_rgba(rgba, 2, 1, 8, 4), rgba)


class PostTests(unittest.TestCase):
    def setUp(self):
        self.site = make_site("4chan", BUILTIN_SITES["4chan"])
        self.draft = DraftPost("g", 9001, text="oi", name="Ana", subject="ignored for replies")
        d = FX / "sys.4chan.org"
        d.mkdir(parents=True, exist_ok=True)
        (d / "captcha?board=g&thread_id=9001&ticket=t1").write_text(json.dumps(
            {"challenge": "ch1", "ttl": 120, "img": PNG, "ticket": "t2"}))
        (d / "g").mkdir(exist_ok=True)
        self.resp = d / "g" / "post.response"
        self.resp.write_text("<html><title>Post successful!</title><!-- thread:9001,no:9051 --></html>")

    def test_asks_for_the_captcha_then_posts(self):
        with self.assertRaises(CaptchaNeeded) as cm:
            self.site.submit_post(self.draft)
        req = cm.exception.request
        self.assertIsInstance(req, Chan4Captcha)
        self.assertIn("A", req.letters)
        ch, ticket = req.fetch("t1")
        self.assertEqual((ch.challenge, ch.kind, ticket), ("ch1", "text", "t2"))
        r = self.site.submit_post(self.draft, {"t-challenge": "ch1", "t-response": "ABC12"})
        self.assertEqual((r.thread_id, r.post_id), (9001, 9051))
        post = net.LAST_FIXTURE_POST
        self.assertEqual(post["url"], "https://sys.4chan.org/g/post")
        f = post["fields"]
        self.assertEqual((f["mode"], f["resto"], f["com"], f["name"], f["t-challenge"], f["t-response"]),
                         ("regist", "9001", "oi", "Ana", "ch1", "ABC12"))
        self.assertIsNone(f["sub"])
        self.assertEqual(post["headers"]["Origin"], "https://boards.4chan.org")
        self.assertEqual(post["files"], {"upfile": None})

    def test_wait_keeps_the_ticket(self):
        # 4chan's wait carries a new ticket; losing it makes the wait start over
        d = FX / "sys.4chan.org"
        (d / "captcha?board=g&thread_id=9001&ticket=t2").write_text(json.dumps(
            {"pcd": 300, "pcd_msg": "Please wait a while before making a thread.", "ticket": "t3"}))
        (d / "captcha?board=g&thread_id=9001&ticket=t3").write_text(json.dumps(
            {"error": "You have to wait a while.", "cd": 30, "ticket": False}))
        with self.assertRaises(CaptchaNeeded) as cm:
            self.site.submit_post(self.draft)
        req = cm.exception.request
        with self.assertRaises(c4.Cooldown) as wait:
            req.fetch("t2")
        self.assertEqual((wait.exception.seconds, wait.exception.ticket), (300, "t3"))
        with self.assertRaises(c4.Cooldown) as wait:
            req.fetch("t3")
        self.assertEqual(wait.exception.ticket, "")       # 4chan said to forget it

    def test_monocle_page(self):
        # 4chan's captcha that only answers after Spur's Monocle script ran:
        # loaded in the hidden browser, whose posted message is the answer
        html = '<html><head><script async src="https://mcl.spur.us/d/mcl.js?tk=1"></script></head></html>'
        self.assertTrue(c4.wants_scripts(html))
        self.assertTrue(c4.wants_scripts("Please unblock <i>spur.us</i> and <i>mcl.io</i> to proceed."))
        self.assertFalse(c4.wants_scripts('<script>window.parent.postMessage({"twister": {}}, "*");</script>'))
        with self.assertRaises(c4.NeedsBrowser):
            c4.read_challenge({"error": "Please unblock <i>spur.us</i> and <i>mcl.io</i> to proceed."})
        d = FX / "sys.4chan.org"
        (d / "captcha?board=g&thread_id=9001&ticket=m1").write_text(html)
        with self.assertRaises(CaptchaNeeded) as cm:
            self.site.submit_post(self.draft)
        req = cm.exception.request
        calls = []

        def runner(url, key, referer, timeout):
            calls.append((url, key, referer))
            return {"twister": {"challenge": "after-mcl", "ttl": 120, "img": PNG, "ticket": "m2"}}
        old = net._page_runner
        net.set_page_runner(runner)
        try:
            ch, ticket = req.fetch("m1")
            self.assertEqual((ch.challenge, ticket), ("after-mcl", "m2"))
            self.assertEqual(calls, [("https://sys.4chan.org/captcha?board=g&thread_id=9001&ticket=m1", "twister",
                                      "https://boards.4chan.org/g/thread/9001")])

            def slow(*_a):
                raise TimeoutError
            net.set_page_runner(slow)
            with self.assertRaises(c4.NeedsBrowser):
                req.fetch("m1")
        finally:
            net.set_page_runner(old)
        with self.assertRaises(c4.NeedsBrowser):       # no browser at all: 4chan's page
            req.fetch("m1")

    def test_email_check_links(self):
        from bright.posting import find_link
        self.assertEqual(self.site.auth_url, "https://sys.4chan.org/signin")
        for ok in ("https://sys.4chan.org/signin?v=abc", "https://www.4chan.org/x", "https://boards.4chan.org/g/"):
            self.assertTrue(self.site.is_auth_link(ok), ok)
        for bad in ("http://sys.4chan.org/signin", "https://evil4chan.org/", "https://4chan.org.evil.test/",
                    "javascript:alert(1)", ""):
            self.assertFalse(self.site.is_auth_link(bad), bad)
        self.assertEqual(find_link("Click: https://sys.4chan.org/signin?t=Ab_9-x.\nThanks"),
                         "https://sys.4chan.org/signin?t=Ab_9-x")
        self.assertEqual(find_link("<http://sys.4chan.org/verify/123>"), "https://sys.4chan.org/verify/123")
        self.assertEqual(find_link("sys.4chan.org/signin?t=1"), "https://sys.4chan.org/signin?t=1")
        self.assertIsNone(find_link("no link here"))
        self.assertEqual(make_site("examplechan", BUILTIN_SITES["4chan"]).auth_cookie_urls()[1],
                         "https://boards.4chan.org/")

    def test_new_thread(self):
        self.resp.write_text("<!-- thread:0,no:9100 -->")
        draft = DraftPost("g", None, text="oi", subject="Hello")
        r = self.site.submit_post(draft, {"t-challenge": "noop", "t-response": ""})
        self.assertEqual((r.thread_id, r.post_id), (9100, 9100))
        self.assertEqual(net.LAST_FIXTURE_POST["fields"]["sub"], "Hello")
        self.assertIsNone(net.LAST_FIXTURE_POST["fields"]["resto"])

    def result(self, body, status=200):
        return self.site._post_result(self.draft, FormResponse(status, "https://sys.4chan.org/g/post", body, False),
                                      "pw")

    def test_answers(self):
        r = self.result('<meta http-equiv="refresh" content="1;URL=https://boards.4chan.org/g/thread/9001#p9060">')
        self.assertEqual(r.post_id, 9060)
        with self.assertRaises(PostFailed):              # spam filter: no number
            self.result('<meta http-equiv="refresh" content="1;URL=https://boards.4chan.org/g/">')
        with self.assertRaises(PostFailed) as cm:
            self.result('<span id="errmsg" style="color:red">Error: You seem to have mistyped the '
                        '<a href="#">CAPTCHA</a>.</span>')
        self.assertEqual(str(cm.exception), "Error: You seem to have mistyped the CAPTCHA.")
        with self.assertRaises(WebPostingRequired):
            self.result('<span id="errmsg">You must verify your e-mail address before posting.</span>')
        with self.assertRaises(WebPostingRequired):
            self.result("<title>Just a moment...</title><div id=\"challenge-form\">cf-chl</div>", 403)
        with self.assertRaises(PostFailed):
            self.result("<html>?</html>", 500)


if __name__ == "__main__":
    unittest.main()
