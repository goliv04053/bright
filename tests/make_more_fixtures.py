#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline data for the phase 5 site types: vichan variants, jschan, LynxChan,
FoolFuuka. Written next to the data from make_fixtures.py.

python3 tests/make_more_fixtures.py DIR
"""
import base64
import json
import sys
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw

out = Path(sys.argv[1] if len(sys.argv) > 1 else "tests/fixtures/data")
NOW = 1765800000


def put(rel, obj):
    p = out / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(obj, (bytes, bytearray)):
        p.write_bytes(obj)
    elif isinstance(obj, str):
        p.write_text(obj)
    else:
        p.write_text(json.dumps(obj, ensure_ascii=False))


def png(w, h, color, label=""):
    im = Image.new("RGB", (w, h), color)
    d = ImageDraw.Draw(im)
    d.rectangle([w // 4, h // 3, 3 * w // 4, 2 * h // 3], fill="white")
    if label:
        d.text((w // 4 + 4, h // 3 + 4), label, fill="black")
    b = BytesIO()
    im.save(b, "PNG")
    return b.getvalue()


# --- lainchan_org: board list from the page's .boardlist ---------------------
put("lainchan.org/index", '<html><body><div class="boardlist"><span class="sub">'
    '[<a href="/λ/" title="Programming">λ</a> / <a href="/Δ/" title="Do It Yourself">Δ</a> / '
    '<a href="/cyb/" title="Cyberpunk">cyb</a>]</span></div><a href="/x/" title="fora">x</a></body></html>')

# --- lainchan2 with thumbnails only in the HTML and HTML-only flags ----------
L2 = "l2.example"
put(f"{L2}/b/catalog.json", [{"page": 0, "threads": [
    {"no": 10, "time": NOW - 500, "name": "Anon", "sub": "Fios", "com": "OP <span class=\"quote\">&gt;verde</span>",
     "tim": "1700000000001", "ext": ".jpg", "w": 800, "h": 600, "filename": "foto", "replies": 1, "images": 0}]}])
put(f"{L2}/b/catalog.html", '<div class="thread"><img class="thread-image" src="/b/thumb/1700000000001.webp"></div>')
put(f"{L2}/b/res/10.json", {"posts": [
    {"no": 10, "time": NOW - 500, "name": "Anon", "sub": "Fios", "com": "OP", "tim": "1700000000001",
     "ext": ".jpg", "w": 800, "h": 600, "filename": "foto"},
    {"no": 11, "resto": 10, "time": NOW - 400, "name": "Anon",
     "com": '<a href="/b/res/10.html#10">&gt;&gt;10</a><br>resposta'}]})
put(f"{L2}/b/res/10.html", '<div class="post op" id="op_10"><p class="intro"><label>'
    '<img class="flag" src="/static/flags/br.png" alt="Brasil"></label></p>'
    '<img class="post-image" src="/b/thumb/1700000000001.webp"></div>'
    '<div class="post reply" id="reply_11"><p class="intro"><label>'
    '<img class="flag" src="/static/flags/pt.png" alt="Portugal"></label></p></div>')

# --- frenschan: securimage captcha ------------------------------------------
put("frenschan.org/securimage.php?mode=get&extra=abcdefghijklmnopqrstuvwxyz", json.dumps({
    "cookie": "c00k1e", "expires_in": 300,
    "captchahtml": '<img src="data:image/png;base64,' + base64.b64encode(png(120, 40, "#e5a50a", "AB12")).decode()
                   + '">'}))

# --- jschan ------------------------------------------------------------------
J = "jschan.example"
put(f"{J}/boards.json?page=1", {"maxPage": 1, "boards": [
    {"_id": "b", "settings": {"name": "Aleatório", "sfw": False}, "sequence_value": 120},
    {"_id": "tech", "settings": {"name": "Tecnologia", "sfw": True}, "sequence_value": 50},
    {"_id": "x", "webring": True, "settings": {"name": "fora", "sfw": True}}]})


def js_post(pid, thread, msg, files=(), subject=None):
    return {"postId": pid, "thread": thread, "board": "tech", "u": (NOW - 1000 + pid) * 1000,
            "name": "Anon", "message": msg, "subject": subject, "userId": "abc123",
            "country": {"code": "BR", "name": "Brasil"}, "files": list(files), "email": None}


jfile = {"filename": "f1.png", "hash": "aa11", "extension": ".png", "thumbextension": ".webp",
         "originalFilename": "tela.png", "geometryString": "640x480", "size": 2048, "spoiler": False}
op = js_post(1, None, '<span class="greentext">&gt;jschan</span><br><span class="title">Título</span>',
             [jfile], "Primeira")
op.update({"replyposts": 2, "replyfiles": 0, "sticky": 0, "locked": 0, "replies": []})
put(f"{J}/tech/catalog.json", [op])
full = dict(op)
full["replies"] = [
    js_post(2, 1, '<a class="quote" href="/tech/thread/1.html#1">&gt;&gt;1</a><br>'
                  '<span class="pinktext">&lt;rosa</span> <span class="spoiler">segredo</span>'),
    js_post(3, 1, '<a class="quote" href="/tech/thread/1.html#2">&gt;&gt;2</a> <span class="mono">code()</span>')]
put(f"{J}/tech/thread/1.json", full)
put(f"{J}/captcha.location", f"https://{J}/captcha/0123abcd.jpg")
put(f"{J}/captcha/0123abcd.jpg", png(200, 200, "#3584e4"))
put(f"{J}/forms/board/tech/post.response", json.dumps({"postId": 4, "title": "Success"}))
put(f"{J}/forms/board/tech/actions.response", json.dumps({"title": "Success"}))

# --- LynxChan ----------------------------------------------------------------
LX = "lynx.example"
put(f"{LX}/boards.js", '<div id="divBoards"><div class="boardsCell"><span>'
    '<a class="linkBoard" href="/b/">/b/ - Aleatório</a></span><span class="labelPostCount">99</span></div>'
    '<div class="boardsCell"><span><a class="linkBoard" href="/v/">/v/ - Video games</a>'
    '<span class="indicatorSfw">sfw</span></span></div></div>')


def lx_post(pid, msg, files=()):
    return {"postId": pid, "name": "Anon", "markdown": msg, "creation": "2025-12-15T10:00:%02d.000Z" % (pid % 60),
            "id": "f00b4r", "files": list(files), "flag": "/.static/flags/br.png", "flagName": "Brasil"}


lxfile = {"path": "/.media/abc123.png", "thumb": "/.media/t_abc123", "originalName": "img.png",
          "width": 500, "height": 400, "size": 1000, "mime": "image/png"}
lxop = {"threadId": 100, "subject": "Lynx thread", "markdown": "<span class=\"greenText\">&gt;verde</span>",
        "name": "Anon", "creation": "2025-12-15T09:00:00.000Z", "pinned": False, "locked": False,
        "files": [lxfile], "postCount": 2, "fileCount": 0, "posts": []}
put(f"{LX}/b/1.json", {"pageCount": 1, "captchaMode": 1, "maxFileCount": 4, "maxFileSize": "16.00 MB",
                       "threads": [lxop]})
lxthread = dict(lxop)
lxthread["posts"] = [lx_post(101, '<a class="quoteLink" href="/b/res/100.html#100">&gt;&gt;100</a><br>oi'),
                     lx_post(102, '<a class="quoteLink" href="/b/res/100.html#101">&gt;&gt;101</a> '
                                  '<span class="redText">vermelho</span> <span class="spoiler">sp</span>')]
put(f"{LX}/b/res/100.json", lxthread)
put(f"{LX}/replyThread.js?json=1.response", json.dumps({"status": "ok", "data": 103}))
put(f"{LX}/newThread.js?json=1.response", json.dumps({"status": "ok", "data": 200}))
put(f"{LX}/contentActions.js?json=1.response", json.dumps({"status": "ok",
                                                          "data": {"removedThreads": 0, "removedPosts": 1}}))

# --- FoolFuuka archive ---------------------------------------------------------
FF = "archive.example"
put(f"{FF}/_/api/chan/archives", {"archives": {"1": {"shortname": "g", "name": "Technology", "is_nsfw": False},
                                               "2": {"shortname": "v", "name": "Video Games", "is_nsfw": False}}})


def ff_post(num, thread, comment, media=None, title=None):
    d = {"num": str(num), "thread_num": str(thread), "timestamp": NOW - 90000 + num, "name": "Anonymous",
         "trip": None, "title": title, "comment_processed": comment, "board": {"shortname": "g"},
         "poster_country": "BR", "poster_country_name": "Brazil", "media": media}
    return d


ff_media = {"media_orig": "1700000000123.jpg", "media_link": f"https://{FF}/g/image/1700000000123.jpg",
            "thumb_link": f"https://{FF}/g/thumb/1700000000123s.jpg", "media_filename": "velho.jpg",
            "safe_media_hash": "bWQ1", "media_w": "1000", "media_h": "800", "media_size": "123456", "spoiler": "0"}
put(f"{FF}/_/api/chan/thread/?board=g&num=5000", {"5000": {
    "op": dict(ff_post(5000, 5000, "Thread morta<br>\n<span class=\"greentext\">&gt;arquivo</span>", ff_media,
                       "Arquivada"), nreplies=2),
    "posts": {"5001": ff_post(5001, 5000, f'<a href="https://{FF}/g/post/5000/" class="backlink">&gt;&gt;5000</a>'
                                          '<br>salvo pelo arquivo'),
              "5002": ff_post(5002, 5000, '<span class="greentext"><a href="https://' + FF +
                                          '/g/thread/5000/#5001" class="backlink">&gt;&gt;5001</a></span>')}}})
put(f"{FF}/_/search/text/gnome/page/1/boards/g/",
    '<html><body><small>2 results found.</small>'
    '<article class="post doc_id_1 post_is_op" id="5000" data-board="g">'
    '<div class="post_controls"><a class="parent" href="https://' + FF + '/g/thread/5000/#5000">View</a></div>'
    '<h2 class="post_title">GNOME 50</h2><span class="post_author">Anonymous</span>'
    '<time datetime="2025-12-01T10:00:00+00:00"></time>'
    '<div class="post_file"><span class="post_file_metadata">120KiB, 1000x800</span>'
    '<a class="post_file_filename">gnome.png</a></div>'
    '<a href="https://' + FF + '/g/image/1700000000123.jpg"><img class="post_image" '
    'src="https://' + FF + '/g/thumb/1700000000123s.jpg" data-md5="bWQ1"></a>'
    '<div class="text">GNOME <b>50</b> saiu</div></article>'
    '<article class="post doc_id_2" id="5003" data-board="g">'
    '<div class="post_controls"><a class="parent" href="https://' + FF + '/g/thread/5000/#5003">View</a></div>'
    '<span class="post_author">Anonymous</span><time datetime="2025-12-01T11:00:00+00:00"></time>'
    '<div class="text">uso gnome desde 2010</div></article>'
    '<article class="post stub" id="x"></article></body></html>')

# --- a site behind a browser check --------------------------------------------
put("cf.example/b/catalog.json", "<!DOCTYPE html><html><head><title>Just a moment...</title></head>"
                                 "<body><script src=\"/cdn-cgi/challenge-platform/x.js\"></script></body></html>")
print("mais fixtures em", out)
