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
    if rel.split("?")[0].endswith("/") and "?" not in rel:
        rel += "index"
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

# --- Hacker News -------------------------------------------------------------
HNF = "hacker-news.firebaseio.com/v0"
put(f"{HNF}/topstories.json", [8001, 8002, 8003])
put(f"{HNF}/item/8001.json", {"id": 8001, "by": "pg", "time": NOW - 3600, "title": "GNOME 50 lançado",
                              "url": "https://www.gnome.org/news/gnome-50/", "score": 512, "descendants": 3,
                              "type": "story", "kids": [8101]})
put(f"{HNF}/item/8002.json", {"id": 8002, "by": "dang", "time": NOW - 7200, "title": "Ask HN: GTK ou Qt?",
                              "text": "Qual vocês usam?<p>Pergunto por curiosidade.", "score": 88,
                              "descendants": 0, "type": "story"})
put(f"{HNF}/item/8003.json", {"id": 8003, "deleted": True})
put("hn.algolia.com/api/v1/items/8001", {
    "id": 8001, "created_at_i": NOW - 3600, "author": "pg", "title": "GNOME 50 lançado",
    "url": "https://www.gnome.org/news/gnome-50/", "points": 512, "text": None, "type": "story",
    "children": [
        {"id": 8101, "created_at_i": NOW - 3000, "author": "alice", "text": "Finalmente!<p>&gt; libadwaita 2",
         "type": "comment", "children": [
             {"id": 8102, "created_at_i": NOW - 2900, "author": "bob", "text": "Concordo", "children": []}]},
        {"id": 8103, "created_at_i": NOW - 2800, "author": "carol", "text": "Uso desde o 2.x", "children": []},
        {"id": 8104, "created_at_i": NOW - 2700, "author": None, "text": None, "children": []},
    ]})

# --- Reddit ------------------------------------------------------------------
RD = "www.reddit.com"
put(f"{RD}/subreddits/popular.json?limit=100&raw_json=1", {"data": {"children": [
    {"kind": "t5", "data": {"display_name": "gnome", "title": "GNOME", "over18": False,
                            "public_description": "O desktop GNOME"}},
    {"kind": "t5", "data": {"display_name": "linux", "title": "Linux", "over18": False}}]}})
# Board switcher: Reddit's subreddit search
put(f"{RD}/subreddits/search.json?q=fedora&limit=25&typeahead_active=true&raw_json=1", {"data": {"children": [
    {"kind": "t5", "data": {"display_name": "Fedora", "title": "Fedora Linux", "over18": False}},
    {"kind": "t5", "data": {"display_name": "FedoraSilverblue", "title": "Fedora Silverblue", "over18": False}}]}})
put(f"{RD}/r/gnome/hot.json?limit=100&raw_json=1", {"data": {"children": [
    {"kind": "t3", "data": {"id": "abc12", "subreddit": "gnome", "title": "Meu tema", "author": "u1",
                            "created_utc": NOW - 500, "num_comments": 2, "score": 99, "is_self": False,
                            "post_hint": "image", "url": "https://i.redd.it/tema.png",
                            "preview": {"images": [{"source": {"url": "https://i.redd.it/tema.png"},
                                                    "resolutions": [{"url": "https://preview.redd.it/tema.png?width=320&amp;s=x"}]}]},
                            "stickied": True}},
    {"kind": "t3", "data": {"id": "abc13", "subreddit": "gnome", "title": "Galeria", "author": "u2",
                            "created_utc": NOW - 400, "num_comments": 0, "score": 5, "is_gallery": True,
                            "gallery_data": {"items": [{"media_id": "m1"}, {"media_id": "m2"}]},
                            "media_metadata": {
                                "m1": {"status": "valid", "m": "image/png", "s": {"u": "https://i.redd.it/m1.png", "x": 800, "y": 600},
                                       "p": [{"u": "https://preview.redd.it/m1.png?width=108"}]},
                                "m2": {"status": "valid", "m": "image/jpg", "s": {"u": "https://i.redd.it/m2.jpg", "x": 640, "y": 480},
                                       "p": []}}}},
    {"kind": "t3", "data": {"id": "abc14", "subreddit": "gnome", "title": "Vídeo", "author": "u3",
                            "created_utc": NOW - 300, "num_comments": 0, "score": 1, "is_video": True,
                            "secure_media": {"reddit_video": {"fallback_url": "https://v.redd.it/xyz/DASH_720.mp4?source=fallback",
                                                              "width": 1280, "height": 720}}}},
    {"kind": "t3", "data": {"id": "abc15", "subreddit": "gnome", "title": "Link", "author": "u4",
                            "created_utc": NOW - 200, "num_comments": 0, "score": 2,
                            "url": "https://blogs.gnome.org/post", "thumbnail": "default"}},
]}})
put(f"{RD}/r/gnome/comments/abc12.json?raw_json=1", [
    {"data": {"children": [{"kind": "t3", "data": {
        "id": "abc12", "subreddit": "gnome", "title": "Meu tema", "author": "u1", "created_utc": NOW - 500,
        "num_comments": 2, "score": 99, "is_self": True,
        "selftext_html": "&lt;!-- SC_OFF --&gt;&lt;div class=\"md\"&gt;&lt;p&gt;Olhem &lt;a href=\"/r/linux\"&gt;r/linux&lt;/a&gt;&lt;/p&gt;&lt;/div&gt;"}}]}},
    {"data": {"children": [
        {"kind": "t1", "data": {"id": "c1", "author": "x", "created_utc": NOW - 100, "score": 10, "parent_id": "t3_abc12",
                                "body_html": "<div class=\"md\"><blockquote><p>tema</p></blockquote><p>Lindo <span class=\"md-spoiler-text\">segredo</span></p></div>",
                                "replies": {"data": {"children": [
                                    {"kind": "t1", "data": {"id": "c2", "author": "y", "created_utc": NOW - 50, "score": 3,
                                                            "parent_id": "t1_c1", "body_html": "<p>valeu</p>", "replies": ""}},
                                    {"kind": "more", "data": {"count": 4}}]}}}},
        {"kind": "t1", "data": {"id": "c3", "author": "z", "created_utc": NOW - 40, "score": -2,
                                "parent_id": "t3_abc12", "body_html": "<p>não gostei</p>", "replies": ""}}]}}])

put("preview.redd.it/tema.png?width=320&s=x", png(320, 200, "#9141ac", "tema"))
put("preview.redd.it/m1.png?width=108", png(108, 81, "#26a269", "m1"))
put("i.redd.it/m2.jpg", png(640, 480, "#e5a50a", "m2"))
put("i.redd.it/tema.png", png(800, 500, "#9141ac", "tema"))

# --- 2ch (dvach) ---------------------------------------------------------------
DV = "2ch.example"
put(f"{DV}/index.json", {"boards": [{"id": "b", "name": "Бред", "category": "Разное", "max_files_size": 20480},
                                    {"id": "e", "name": "18+", "category": "Взрослым"}]})
dv_files = [{"path": "/b/src/900/17000.png", "thumbnail": "/b/thumb/900/17000s.jpg", "fullname": "кот.png",
             "md5": "abc", "width": 800, "height": 600, "size": 120}]
put(f"{DV}/b/catalog.json", {"board": {"threads_per_page": 20}, "threads": [
    {"num": 900, "subject": "Тред", "comment": "Привет", "name": 'Аноним <span id="id_tag_aa">ID: Abc</span>',
     "timestamp": NOW - 1000, "sticky": 0, "posts_count": 3, "files_count": 2, "files": dv_files,
     "lasthit": NOW - 10, "op": 1}]})
put(f"{DV}/b/res/900.json", {"posts_count": 3, "files_count": 1, "threads": [{"posts": [
    {"num": 900, "subject": "Тред", "comment": "Привет", "name": "Аноним", "timestamp": NOW - 1000,
     "sticky": 0, "files": dv_files, "op": 1, "icon": '<img src="/flags/RU.png">'},
    {"num": 901, "comment": '<a href="/b/res/900.html#900" class="post-reply-link" data-thread="900" '
                            'data-num="900">&gt;&gt;900</a><br><span class="unkfunc">&gt;гринтекст</span>',
     "name": "Аноним", "timestamp": NOW - 900, "files": []}]}]})

# --- Futaba (2chan.net), Shift_JIS pages -------------------------------------------
FT = "www.2chan.example"
put(f"{FT}/index2.html", '<table><tr><td><a href="//img.2chan.example/b/futaba.htm">二次元裏</a></td>'
                         '<td><a href="//may.2chan.example/id/futaba.htm">二次元ID</a></td></tr></table>'.encode("cp932"))
ft_thread = ('<div class="thre" data-res="1234">'
             '画像ファイル名：<a href="/b/src/1234.jpg" target="_blank">1234.jpg</a>-(54321 B) '
             '<a href="/b/src/1234.jpg" target="_blank"><img src="/b/thumb/1234s.jpg"></a>'
             '<span class="csb">無題</span> Name <span class="cnm">としあき</span> '
             '<span class="cnw">25/12/15(月)10:20:30</span><span class="cno">No.1234</span>'
             '<blockquote>スレ本文<br>二行目</blockquote>'
             '<table><tr><td class="rtd"><span class="cnm">としあき</span>'
             '<span class="cnw">25/12/15(月)10:21:00</span><span class="cno">No.1235</span>'
             '<blockquote><font color="#789922">&gt;二行目</font><br>そうだね</blockquote></td></tr></table>'
             '<table><tr><td class="rtd"><span class="cnm">としあき</span>'
             '<span class="cnw">25/12/15(月)10:22:00</span><span class="cno">No.1236</span>'
             '<span class="sod">そうだねx3</span>'
             '<blockquote><font color="#789922">&gt;No.1235</font><br>わかる</blockquote></td></tr></table>'
             '<font color="#707070">レス5件省略。</font></div>')
put("img.2chan.example/b/thumb/1234s.jpg", png(125, 125, "#c01c28", "futaba"))
put("img.2chan.example/b/futaba.htm", f"<html><body>{ft_thread}</body></html>".encode("cp932"))
put("img.2chan.example/b/res/1234.htm", f"<html><body>{ft_thread}</body></html>".encode("cp932"))

# --- Karachan ------------------------------------------------------------------
KC = "karachan.example"
put(f"{KC}/search.php", '<div id="menu"><a data-linktype="imageboard" data-short="b" title="Random">/b/</a>'
                        '<a data-linktype="other" data-short="x" title="X">x</a></div>')
kc_thread = ('<div class="thread" id="t700"><div class="post op" id="p700">'
             '<div class="file"><div class="fileText">(12.5K, 640x480, kot.png)</div>'
             '<a class="fileThumb" href="/b/src/700.png"><img src="/b/thumb/700s.jpg"></a></div>'
             '<div class="postInfo"><span class="subject">Temat</span><span class="name">Anonim</span>'
             '<span class="dateTime" data-raw="' + str(NOW - 500) + '">x</span>'
             '<span class="posteruid">(ID: Ab12)</span></div>'
             '<blockquote class="postMessage">Cześć <s>spoiler</s></blockquote></div>'
             '<span class="summary">10 omitted</span>'
             '<div class="post reply" id="p701"><div class="postInfo"><span class="name">Anonim</span>'
             '<span class="dateTime" data-raw="' + str(NOW - 400) + '">x</span></div>'
             '<blockquote class="postMessage"><a class="quotelink" href="/b/res/700.html#p700">&gt;&gt;700</a>'
             '<br><span class="quote">&gt;zielony</span><div class="backlink">junk</div></blockquote></div></div>')
put(f"{KC}/b/", f"<html><body>{kc_thread}</body></html>")
put(f"{KC}/b/res/700.html", f"<html><body>{kc_thread}</body></html>")
# karachan since late 2026: the menu is on the home page (data-linktype="2", "*" = all
# boards), /search.php is gone, and the file line is "Plik: <a download=…>name</a> (size, WxH)"
KC2 = "karachan2.example"
put(f"{KC2}/", '<div id="menu"><a data-linktype="2" data-short="*" href="/*/" title="Wszystkie">*</a>'
               '<a data-linktype="2" data-short="c" href="/c/" title="Programowanie">/c/</a>'
               '<a data-linktype="2" data-short="b" href="/b/" title="Random">/b/</a>'
               '<a href="/search">szukaj</a></div>')
put(f"{KC2}/c/", "<html><body>" + kc_thread.replace(
    '<div class="fileText">(12.5K, 640x480, kot.png)</div>',
    '<span class="fileText">Plik: <a href="/c/src/700.png" download="kot.png">kot.png</a> (12.5K, 640x480)</span>')
    + "</body></html>")

# --- XenForo -------------------------------------------------------------------
XF = "forum.example"
put(f"{XF}/community/forums/-/list", '<div class="node node--forum"><h3 class="node-title">'
                                     '<a href="/community/forums/linux.12/">Linux</a></h3></div>')
put(f"{XF}/community/forums/linux.12/page-1",
    '<div class="structItem structItem--thread js-threadListItem-555">'
    '<div class="structItem-title"><span class="label label--primary">Dúvida</span>'
    '<a href="/community/threads/x.555/" data-tp-primary="on">GNOME no Fedora</a></div>'
    '<a class="username">maria</a><time data-time="' + str(NOW - 9000) + '"></time>'
    '<div class="structItem-cell structItem-cell--meta"><dl><dt>Replies</dt><dd>1.2K</dd></dl></div>'
    '<div class="structItem-cell--latest"><time data-time="' + str(NOW - 60) + '"></time></div></div>')


def xf_post(pid, user, body, page_imgs=""):
    return ('<article class="message message--post" id="js-post-' + str(pid) + '">'
            '<div class="message-name"><a href="/members/' + user + '.1/">' + user + '</a></div>'
            '<div class="message-attribution-main"><time data-time="' + str(NOW - 9000 + pid) + '"></time></div>'
            '<div class="message-body"><div class="bbWrapper">' + body + '</div></div>' + page_imgs + '</article>')


xf_nav = ('<div class="pageNav-main"><a class="pageNav-page{c1}">1</a><a class="pageNav-page">2</a>'
          '<a class="pageNav-page{c3}">60</a></div>')
put(f"{XF}/community/threads/555/page-1",
    '<h1 class="p-title-value"><span class="label">Dúvida</span>GNOME no Fedora</h1>'
    + xf_nav.format(c1=" pageNav-page--current", c3="")
    + xf_post(9001, "maria", 'Como instalo?<div class="bbImageWrapper"><img src="/data/attachments/print.png" '
                             'alt="print.png" width="300" height="200"></div>')
    + xf_post(9002, "joao", '<blockquote class="bbCodeBlock bbCodeBlock--quote"><div class="bbCodeBlock-content">'
                            '<div class="bbCodeBlock-expandContent">Como instalo?</div></div></blockquote>'
                            'Com <b>dnf</b>.'))
put(f"{XF}/community/threads/555/page-60",
    xf_nav.format(c1="", c3=" pageNav-page--current")
    + xf_post(9999, "ana", "Resolvido, obrigado!"))

# --- JForum --------------------------------------------------------------------
JF = "jforum.example"
put(f"{JF}/forums/forums/list.page", '<table><tr class="forum-list"><td><span class="forumlink">'
                                     '<a href="/forums/forums/show/7.page">Geral</a></span>'
                                     '<span class="genmed">Conversa geral</span><span class="gensmall">42</span></td></tr></table>')
put(f"{JF}/forums/forums/show/7.page", '<table><tr class="topic-list"><td><span class="subject-line">'
                                       '<a href="/forums/posts/list/321.page">Olá a todos</a></span></td>'
                                       '<td class="answers"><span>Replies: 4</span></td>'
                                       '<td class="first-post">12/14/2025 09:30 <a href="#">jose</a></td></tr></table>')
put(f"{JF}/forums/posts/list/321.page",
    '<div class="category-heading-topic">Olá a todos</div>'
    '<table><tr class="postinfo"><td><span class="date"><img src="x.gif"><a name="3210">12/14/2025 09:30</a></span></td></tr>'
    '<tr class="postrow"><td><div class="postShowUserDiv"><span class="genmed">jose</span></div>'
    '<table class="postbody"><tr><td>Primeiro post <font color="red">vermelho</font>'
    '<span style="display: none;">escondido</span><input type="button" value="x"></td></tr></table></td></tr>'
    '<tr class="postinfo"><td><span class="date"><img src="x.gif"><a name="3211">12/14/2025 10:00</a></span></td></tr>'
    '<tr class="postrow"><td><div class="postShowUserDiv"><span class="genmed">ana</span></div>'
    '<table class="postbody"><tr><td>Bem-vindo!</td></tr></table></td></tr></table>')

# --- Ayase Quart and Fuuka archives ------------------------------------------------
AQ = "aq.example"
put(f"{AQ}/", '<ul class="ul3col"><li><a href="/g/catalog">/g/ - Technology</a></li>'
              '<li><a href="/v/catalog">/v/ - Video Games</a></li></ul>')
aq_post = ('<div data-board="g" data-thread-num="6000" data-num="{num}"><div class="post reply">'
           '<span class="subject">{subj}</span><span class="name">Anon</span>'
           '<span class="dateTime" data-utc="' + str(NOW - 100) + '"></span>'
           '{file}<blockquote class="postMessage">{msg}</blockquote></div></div>')
aq_file = ('<div class="file" data-media-hash="aGFzaA"><div class="fileText"><a>tux.png</a> <span>(1.5 KB, 64x64)</span></div>'
           '<a class="fileThumb"><img id="m1" data-full_media_src="/media/g/tux.png" data-thumb_src="/thumbs/g/tux.jpg"></a></div>')
put(f"{AQ}/g/thread/6000", '<div class="board">' +
    aq_post.format(num=6000, subj="Arquivado", file=aq_file, msg="OP do arquivo")
    + aq_post.format(num=6001, subj="", file="", msg='<a href="#p6000" class="quotelink">&gt;&gt;6000</a><br>resposta')
    + '</div>')
put(f"{AQ}/fts?page=1&hits_per_page=50&boards=g&comment=tux",
    '<div id="resulttop">search hits: 1</div>' + aq_post.format(num=6000, subj="Arquivado", file=aq_file, msg="tux"))
FK = "fuuka.example"
fk_reply = ('<td class="reply" id="p{num}"><a class="js" href="/a/thread/7000#p{num}">No.</a>'
            '<span class="postername">Anonymous</span><span class="posttime" title="' + str((NOW - 50) * 1000) + '">x</span>'
            '<p>{msg}</p></td>')
put(f"{FK}/a/thread/7000?board=a&num=7000",
    '<div id="p7000"><a class="js" href="/a/thread/7000">No.</a><span class="filetitle">Velho</span>'
    '<span>File: 2.0 KB, 64x64, anime.jpg</span><a href="/a/post/x">View same</a>'
    '<a href="https://fuuka.example/data/a/img/0000/70/7000123.jpg"><img class="thumb" src="//fuuka.example/data/a/thumb/0000/70/7000123s.jpg"></a>'
    '<span class="postername">Anonymous</span><span class="posttime" title="' + str((NOW - 60) * 1000) + '">x</span>'
    '<p>OP antigo</p></div>'
    '<table><tr>' + fk_reply.format(num=7001, msg='<a href="#p7000">&gt;&gt;7000</a><br><span class="unkfunc">&gt;verde</span>')
    + '</tr></table>')

# --- a site behind a browser check --------------------------------------------
put("cf.example/b/catalog.json", "<!DOCTYPE html><html><head><title>Just a moment...</title></head>"
                                 "<body><script src=\"/cdn-cgi/challenge-platform/x.js\"></script></body></html>")
print("mais fixtures em", out)
