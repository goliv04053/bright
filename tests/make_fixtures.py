#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Builds offline sample data in the same JSON shapes the real sites serve.

Usage: python3 tests/make_fixtures.py OUTDIR
Then:  BRIGHT_FIXTURES=OUTDIR python3 -m bright
"""
import json
import random
import shutil
import subprocess
import sys
import time
from pathlib import Path

from PIL import Image, ImageDraw

out = Path(sys.argv[1] if len(sys.argv) > 1 else "tests/fixtures/data")
now = int(time.time())
rnd = random.Random(7)
COLORS = ["#3584e4", "#2ec27e", "#e5a50a", "#e01b24", "#9141ac", "#986a44", "#26a269", "#c64600"]


def put(rel, obj):
    p = out / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(obj, (bytes, bytearray)):
        p.write_bytes(obj)
    else:
        p.write_text(json.dumps(obj, ensure_ascii=False))


def image(rel, w, h, label, color):
    p = out / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    im = Image.new("RGB", (w, h), color)
    d = ImageDraw.Draw(im)
    for i in range(0, max(w, h) * 2, max(12, w // 10)):
        d.line([(i, 0), (0, i)], fill=(255, 255, 255), width=max(1, w // 60))
    d.rectangle([w // 2 - w // 4, h // 2 - h // 10, w // 2 + w // 4, h // 2 + h // 10], fill="white")
    d.text((w // 2 - len(label) * 3, h // 2 - 5), label, fill="black")
    fmt = "PNG" if rel.endswith(".png") else "JPEG"
    im.save(p, fmt)


_WEBM = None


def webm(rel):
    """A 2-second test video (needs ffmpeg; otherwise the file is left out)."""
    global _WEBM
    if _WEBM is None:
        _WEBM = b""
        if shutil.which("ffmpeg"):
            tmp = out / "_sample.webm"
            out.mkdir(parents=True, exist_ok=True)
            subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i",
                            "testsrc=duration=2:size=320x240:rate=15", "-c:v", "libvpx", "-b:v", "200k",
                            str(tmp)], check=False)
            if tmp.is_file():
                _WEBM = tmp.read_bytes()
                tmp.unlink()
    if _WEBM:
        put(rel, _WEBM)


SUBJECTS = ["Linux no desktop", "Qual seu editor favorito?", "Fotos de gatos", "GNOME 50 saiu",
            "Thread de wallpapers", "Ajuda com Fedora", "Jogos retrô", "Música para programar",
            "Rust ou C++?", "Home lab", "Teclados mecânicos", "Café"]
BODIES = [
    '<span class="quote">&gt;usar Windows em 2026</span><br>Por quê?',
    'Alguém já testou o <a href="https://gnome.org">gnome.org</a> novo?<br>Ficou muito bom.',
    '<strong>Importante:</strong> leiam as regras antes de postar.<br><em>Obrigado.</em>',
    'Meu código:<pre>def ola():\n    print("olá")</pre>funciona?',
    '<span class="spoiler">o final do filme é surpreendente</span>',
    'Concordo totalmente.',
    '<span class="heading">Aviso da moderação</span><br>Sem spam.',
]

# --- examplechan (vichan / lainchan) ------------------------------------------
lain_boards = [("b", "Aleatório", 0), ("tech", "Tecnologia", 1), ("art", "Arte", 1), ("meta", "Sobre o site", 1)]
put("boards.example.test/boards.json", {"boards": [
    {"board": b, "title": t, "ws_board": ws, "webm_audio": 1} for b, t, ws in lain_boards]})


def put_text(rel, text):
    p = out / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)


def lain_form_page(board, thread_id, posts):
    """The bits of a vichan page that posting reads: the post form and post ids."""
    spam = ('<tr><th>Quanto é 2 + 3?</th><td><input type="text" name="simple_spam"></td></tr>'
            if board == "meta" else "")
    hidden = f'<input type="hidden" name="thread" value="{thread_id}">' if thread_id else ""
    ids = "".join(f'<div class="post {"op" if i == 0 else "reply"}" id="{"op" if i == 0 else "reply"}_{p["no"]}">'
                  f'</div>' for i, p in enumerate(posts))
    return (f'<html><head><title>/{board}/</title></head><body>'
            f'<form name="post" onsubmit="return doPost(this)" enctype="multipart/form-data" '
            f'action="/post.php" method="post">{hidden}<input type="hidden" name="board" value="{board}">'
            f'<table><tr><th>Nome</th><td><input type="text" name="name"></td></tr>'
            f'<tr><th>E-mail</th><td><input type="text" name="email">'
            f'<input type="submit" name="post" value="{"Responder" if thread_id else "Nova thread"}"></td></tr>'
            f'<tr><th>Comentário</th><td><textarea name="body" rows="5"></textarea></td></tr>{spam}'
            f'<tr><th>Arquivo</th><td><input type="file" name="file"></td></tr></table>'
            f'<input type="hidden" name="hash" value="f1x7ur3"></form>{ids}</body></html>')


def lain_post(no, board, thread, i, with_image, quotes=()):
    com = rnd.choice(BODIES)
    q = "".join(f'<a onclick="highlightReply(\'{x}\', event);" href="/{board}/res/{thread}.html#{x}">&gt;&gt;{x}</a><br>'
                for x in quotes)
    p = {"no": no, "name": "Anonymous", "time": now - (300 - i) * 97, "com": q + com,
         "id": f"{rnd.randrange(16**6):06x}", "country": rnd.choice(["br", "pt", "us"]),
         "country_name": "Brasil"}
    if with_image:
        tim = f"{now}{no:04d}"
        w, h = rnd.choice([(800, 600), (600, 900), (1024, 1024)])
        p.update({"tim": tim, "ext": ".png", "filename": f"imagem_{no}", "w": w, "h": h,
                  "fsize": rnd.randrange(50_000, 900_000), "md5": "x"})
        image(f"boards.example.test/{board}/src/{tim}.png", w // 2, h // 2, f"{board} {no}", rnd.choice(COLORS))
        image(f"boards.example.test/{board}/thumb/{tim}.png", w // 5, h // 5, f"{no}", rnd.choice(COLORS))
    return p


no = 100
for board, _, _ in lain_boards:
    pages = [{"page": 0, "threads": []}, {"page": 1, "threads": []}]
    for t in range(12):
        no += 1
        tid = no
        op = lain_post(tid, board, tid, 0, True)
        op["sub"] = SUBJECTS[t % len(SUBJECTS)]
        if t == 0:
            op["sticky"] = 1
            op["locked"] = 1
            op["sub"] = "Regras do board"
        posts = [op]
        nrep = rnd.randrange(3, 40)
        for i in range(1, nrep + 1):
            no += 1
            prev = [p["no"] for p in posts]
            quotes = rnd.sample(prev, k=min(len(prev), rnd.choice([0, 0, 1, 1, 2])))
            posts.append(lain_post(no, board, tid, i, rnd.random() < 0.3, quotes))
        put(f"boards.example.test/{board}/res/{tid}.json", {"posts": posts})
        put_text(f"boards.example.test/{board}/res/{tid}.html", lain_form_page(board, tid, posts))
        cat = dict(op)
        cat["replies"] = nrep
        cat["images"] = sum(1 for p in posts[1:] if "tim" in p)
        pages[t // 6]["threads"].append(cat)
    put(f"boards.example.test/{board}/catalog.json", pages)
    put_text(f"boards.example.test/{board}/index.html", lain_form_page(board, None, []))
# post.php answers like vichan does with json_response=1
put_text("boards.example.test/post.php.response", json.dumps({"id": 990001,
                                                            "redirect": "/b/res/101.html#990001"}))

# --- 4chan -------------------------------------------------------------------
c_boards = [("g", "Technology", 1), ("v", "Video Games", 1), ("w", "Anime/Wallpapers", 1), ("b", "Random", 0)]
put("a.4cdn.org/boards.json", {"boards": [
    {"board": b, "title": t, "ws_board": ws, "max_filesize": 4194304, "meta_description": t}
    for b, t, ws in c_boards]})
BODIES4 = [
    '<span class="quote">&gt;be me</span><br><span class="quote">&gt;instalar Arch</span><br>funcionou de primeira',
    'Vejam <a href="https://flathub.org">https://flathub.org</a>',
    '<s>spoiler aqui</s> e texto normal',
    '<pre class="prettyprint">int main() {<br>  return 0;<br>}</pre>',
    'Sim.',
    '<span class="deadlink">&gt;&gt;99999</span> apagado',
]
no = 9000
for board, _, _ in c_boards:
    pages = [{"page": 1, "threads": []}, {"page": 2, "threads": []}]
    for t in range(10):
        no += 1
        tid = no
        posts = []
        for i in range(rnd.randrange(4, 30)):
            pno = tid if i == 0 else no + 1
            if i:
                no += 1
            prev = [p["no"] for p in posts]
            q = "".join(f'<a href="#p{x}" class="quotelink">&gt;&gt;{x}</a><br>'
                        for x in rnd.sample(prev, k=min(len(prev), rnd.choice([0, 1, 1, 2]))))
            if i == 3 and board == "g":
                q += f'<a href="/v/thread/{9000 + 1}#p{9000 + 1}" class="quotelink">&gt;&gt;&gt;/v/{9000 + 1}</a><br>'
            p = {"no": pno, "now": "", "name": "Anonymous", "time": now - (200 - i) * 131,
                 "com": q + rnd.choice(BODIES4), "resto": 0 if i == 0 else tid}
            if i == 0 or rnd.random() < 0.3:
                tim = now * 1000 + pno
                w, h = rnd.choice([(1280, 720), (720, 1280), (900, 900)])
                ext = ".webm" if (i and rnd.random() < 0.2) else ".jpg"
                p.update({"tim": tim, "ext": ext, "filename": f"arquivo{pno}", "w": w, "h": h,
                          "tn_w": w // 5, "tn_h": h // 5, "fsize": rnd.randrange(10_000, 3_000_000), "md5": "x"})
                if ext == ".jpg":
                    image(f"i.4cdn.org/{board}/{tim}.jpg", w // 2, h // 2, f"/{board}/ {pno}", rnd.choice(COLORS))
                else:
                    webm(f"i.4cdn.org/{board}/{tim}.webm")
                image(f"i.4cdn.org/{board}/{tim}s.jpg", w // 5, h // 5, f"{pno}", rnd.choice(COLORS))
            if i == 0:
                p["sub"] = SUBJECTS[(t + 3) % len(SUBJECTS)]
                if t == 0:
                    p["sticky"] = 1
                    p["closed"] = 1
            posts.append(p)
        put(f"a.4cdn.org/{board}/thread/{tid}.json", {"posts": posts})
        cat = dict(posts[0])
        cat["replies"] = len(posts) - 1
        cat["images"] = sum(1 for p in posts[1:] if "tim" in p)
        pages[t // 5]["threads"].append(cat)
    put(f"a.4cdn.org/{board}/catalog.json", pages)

# The made-up site goes first in a new app started on these fixtures (see bright/settings.py)
from examplesite import EXAMPLECHAN  # noqa: E402
put("test-sites.json", {"current_site": "examplechan", "sites": {"examplechan": EXAMPLECHAN}})

print("fixtures em", out)
