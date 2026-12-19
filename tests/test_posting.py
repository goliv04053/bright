# SPDX-License-Identifier: GPL-3.0-or-later
"""Phase 4: posting (offline, against the fixtures built by make_fixtures.py)."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import test_sites  # noqa: E402,F401  (builds the fixtures and sets BRIGHT_FIXTURES)

from bright import net  # noqa: E402
from bright.posting import (CaptchaNeeded, DraftFile, DraftPost, FormResponse, PostFailed,  # noqa: E402
                            PostReceipt, TextQuestion, WebPostingRequired, encode_multipart)
from bright.sites import BUILTIN_SITES, make_site  # noqa: E402
from examplesite import EXAMPLECHAN  # noqa: E402
from bright.storage import Storage  # noqa: E402

FX = Path(os.environ["BRIGHT_FIXTURES"])
RESPONSE = FX / "boards.example.test" / "post.php.response"


class PostingTests(unittest.TestCase):
    def setUp(self):
        self.site = make_site("examplechan", EXAMPLECHAN)
        self.orig = RESPONSE.read_text()
        self.tmp = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
        self.tmp.write(b"\x89PNG\r\n\x1a\nfake")
        self.tmp.close()

    def tearDown(self):
        RESPONSE.write_text(self.orig)
        os.unlink(self.tmp.name)

    def test_multipart(self):
        body, ctype = encode_multipart({"body": "olá", "thread": "5"}, {"file": DraftFile(self.tmp.name)})
        boundary = ctype.split("boundary=")[1]
        self.assertIn(b'name="body"\r\n\r\nol\xc3\xa1\r\n', body)
        self.assertIn(b'filename="' + Path(self.tmp.name).name.encode() + b'"', body)
        self.assertIn(b"Content-Type: image/png", body)
        self.assertTrue(body.endswith(f"--{boundary}--\r\n".encode()))

    def test_reply(self):
        draft = DraftPost("b", 101, text=">>102\nconcordo", options="sage",
                          files=[DraftFile(self.tmp.name, spoiler=True)])
        r = self.site.submit_post(draft)
        self.assertEqual((r.board, r.thread_id, r.post_id), ("b", 101, 990001))
        self.assertTrue(r.password)
        sent = net.LAST_FIXTURE_POST
        self.assertTrue(sent["url"].endswith("/post.php"))
        f = sent["fields"]
        self.assertEqual(f["body"], ">>102\nconcordo")
        self.assertEqual(f["thread"], "101")
        self.assertEqual(f["board"], "b")
        self.assertEqual(f["email"], "sage")
        self.assertEqual(f["hash"], "f1x7ur3")        # hidden fields of the real form are kept
        self.assertEqual(f["json_response"], "1")
        self.assertEqual(f["spoiler"], "on")
        self.assertEqual(sent["files"]["file"], Path(self.tmp.name).name)

    def test_new_thread(self):
        r = self.site.submit_post(DraftPost("tech", None, text="nova", subject="Assunto"))
        self.assertEqual(r.thread_id, 990001)
        self.assertNotIn("thread", net.LAST_FIXTURE_POST["fields"])
        self.assertEqual(net.LAST_FIXTURE_POST["fields"]["subject"], "Assunto")

    def test_simple_spam_question(self):
        tid = self.site.get_catalog("meta")[0].id
        draft = DraftPost("meta", tid, text="oi")
        with self.assertRaises(CaptchaNeeded) as cm:
            self.site.submit_post(draft)
        q = cm.exception.request
        self.assertIsInstance(q, TextQuestion)
        self.assertEqual(q.question, "Quanto é 2 + 3?")
        self.site.submit_post(draft, {"simple_spam": "5"})
        self.assertEqual(net.LAST_FIXTURE_POST["fields"]["simple_spam"], "5")

    def test_errors(self):
        RESPONSE.write_text(json.dumps({"error": "Flood detectado"}))
        with self.assertRaisesRegex(PostFailed, "Flood"):
            self.site.submit_post(DraftPost("b", 101, text="x"))
        RESPONSE.write_text('<html><head><title>Error</title></head><body><h1>Error</h1>'
                            '<h2>Seu post é muito longo.</h2></body></html>')
        with self.assertRaisesRegex(PostFailed, "muito longo"):
            self.site.submit_post(DraftPost("b", 101, text="x"))
        RESPONSE.write_text('<html><body><div class="h-captcha" data-sitekey="k"></div></body></html>')
        with self.assertRaises(WebPostingRequired):
            self.site.submit_post(DraftPost("b", 101, text="x"))

    def test_redirect_response(self):
        draft = DraftPost("b", 101, text="x")
        resp = FormResponse(200, "https://boards.example.test/b/res/101.html#555", "", True)
        r = self.site._parse_post_response(draft, resp, "pw", 0, None)
        self.assertEqual((r.thread_id, r.post_id, r.password), (101, 555, "pw"))

    def test_delete(self):
        self.assertTrue(self.site.delete_post("b", 101, 990001, "pw", file_only=True))
        f = net.LAST_FIXTURE_POST["fields"]
        self.assertEqual((f["delete_990001"], f["password"], f["file"]), ("on", "pw", "on"))

    def test_4chan_web_posting(self):
        # Native posting asks for 4chan's captcha first (tests/test_captcha4chan.py);
        # the site's page stays as the fallback.
        site = make_site("4chan", BUILTIN_SITES["4chan"])
        draft = DraftPost("g", 9001, text="oi", subject="")
        with self.assertRaises(CaptchaNeeded):
            site.submit_post(draft)
        self.assertEqual(site.web_post_url(draft), "https://boards.4chan.org/g/thread/9001")
        self.assertEqual(site.web_form_fields(draft)["com"], "oi")
        html = "<html><title>Post successful!</title><!-- thread:9001,no:9050 --></html>"
        self.assertEqual(site.web_post_success("https://sys.4chan.org/g/post", html), (9001, 9050))
        self.assertEqual(site.web_post_success("https://sys.4chan.org/g/post",
                                               "<!-- thread:0,no:9100 -->"), (9100, 9100))
        self.assertIsNone(site.web_post_success("https://boards.4chan.org/g/", "<html></html>"))
        self.assertEqual(self.site.web_post_success("https://boards.example.test/b/res/101.html#990002", ""),
                         (101, 990002))


class LocalPostingTests(unittest.TestCase):
    def test_you_and_drafts(self):
        st = Storage(Path(tempfile.mkdtemp()) / "t.db")
        st.add_you("examplechan", PostReceipt("b", 101, 990001, "pw"))
        self.assertEqual(st.you_ids("examplechan", "b", 101), {990001})
        self.assertEqual(st.you_password("examplechan", "b", 990001), "pw")
        d = DraftPost("b", 101, text="rascunho", files=[DraftFile("/tmp/x.png", spoiler=True)])
        st.save_draft("examplechan", d)
        back = st.load_draft("examplechan", "b", 101)
        self.assertEqual(back.text, "rascunho")
        self.assertTrue(back.files[0].spoiler)
        st.save_draft("examplechan", DraftPost("b", 101))      # empty draft deletes it
        self.assertIsNone(st.load_draft("examplechan", "b", 101))
        st.save_draft("examplechan", DraftPost("tech", None, text="thread nova"))
        self.assertEqual(st.load_draft("examplechan", "tech", None).text, "thread nova")
        st.clear_draft("examplechan", "tech", None)
        self.assertIsNone(st.load_draft("examplechan", "tech", None))


if __name__ == "__main__":
    unittest.main()
