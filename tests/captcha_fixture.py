# SPDX-License-Identifier: GPL-3.0-or-later
"""Made-up 4chan captchas for tests/drive16.py: a slider pair whose text only
reads clearly at one slide, and a pick-the-picture task. Drawn here with
Pillow, so there's no 4chan artwork in the repo."""
import base64
import io
import random

from PIL import Image, ImageDraw, ImageFont

FG_W, H, BG_W = 300, 80, 380


def _font(size):
    for name in ("DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                 "/usr/share/fonts/dejavu-sans-fonts/DejaVuSans-Bold.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    return ImageFont.load_default()


def _png(img) -> str:
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return base64.b64encode(buf.getvalue()).decode()


def slider(text="H8KA2", slide=37, seed=4):
    """(fg, bg) base64 PNGs. Seen together at `slide`, the picture is the
    text over a speckled background; at any other slide the pieces clash."""
    rnd = random.Random(seed)
    full = Image.new("L", (FG_W, H), 235)
    d = ImageDraw.Draw(full)
    for _ in range(900):
        x, y = rnd.randrange(FG_W), rnd.randrange(H)
        d.point((x, y), fill=rnd.choice((60, 120, 180)))
    font = _font(46)
    x = 18
    for ch in text:
        d.text((x, 12 + rnd.randint(-6, 6)), ch, fill=25, font=font)
        x += 52
    # holes in the letters' picture, which the background fills in
    mask = Image.new("L", (FG_W, H), 255)
    md = ImageDraw.Draw(mask)
    for _ in range(26):
        cx, cy, r = rnd.randrange(FG_W), rnd.randrange(H), rnd.randint(8, 18)
        md.ellipse((cx - r, cy - r, cx + r, cy + r), fill=0)
    fg = Image.merge("RGBA", (full, full, full, mask))
    # the background: decoy strokes, with the missing pieces at `slide`
    bg = Image.new("L", (BG_W, H), 235)
    bd = ImageDraw.Draw(bg)
    for _ in range(1100):
        bd.point((rnd.randrange(BG_W), rnd.randrange(H)), fill=rnd.choice((60, 120, 180)))
    for _ in range(14):
        x0, y0 = rnd.randrange(BG_W), rnd.randrange(H)
        bd.line((x0, y0, x0 + rnd.randint(-30, 30), y0 + rnd.randint(-30, 30)), fill=30, width=6)
    holes = Image.eval(mask, lambda v: 255 - v)
    bg.paste(full, (slide, 0), holes)
    return _png(fg), _png(bg.convert("RGBA"))


def choices():
    """Three pictures for a task: two circles and a square."""
    out = []
    for shape in ("circle", "square", "circle"):
        img = Image.new("RGBA", (80, 80), (240, 240, 240, 255))
        d = ImageDraw.Draw(img)
        if shape == "circle":
            d.ellipse((14, 14, 66, 66), fill=(40, 90, 200, 255))
        else:
            d.rectangle((16, 16, 64, 64), fill=(40, 90, 200, 255))
        out.append(_png(img))
    return out


def _shape(d, kind, x, y, r, fill):
    if kind == "circle":
        d.ellipse((x - r, y - r, x + r, y + r), fill=fill)
    elif kind == "square":
        d.rectangle((x - r, y - r, x + r, y + r), fill=fill)
    else:
        d.polygon(((x, y - r), (x + r, y + r), (x - r, y + r)), fill=fill)


def reference(kind="triangle"):
    """The small picture a task can bring next to its question: the object
    to look for in the strips."""
    img = Image.new("RGBA", (80, 80), (230, 230, 230, 255))
    _shape(ImageDraw.Draw(img), kind, 40, 40, 24, (200, 60, 40, 255))
    return _png(img)


def strips(count=5, answer=2, kind="triangle", seed=7):
    """Wide 300 × 80 strips, like 4chan's: each a row of shapes on a
    speckled band; only strip `answer` has the reference object."""
    rnd = random.Random(seed)
    others = [k for k in ("circle", "square", "triangle") if k != kind]
    out = []
    for i in range(count):
        img = Image.new("RGBA", (FG_W, H), (215, 215, 215, 255))
        d = ImageDraw.Draw(img)
        for _ in range(500):
            d.point((rnd.randrange(FG_W), rnd.randrange(H)), fill=(150, 150, 150, 255))
        slots = list(range(5))
        target = rnd.choice(slots) if i == answer else None
        for s in slots:
            k = kind if s == target else rnd.choice(others)
            fill = (200, 60, 40, 255) if s == target else (60, 60, 60, 255)
            _shape(d, k, 30 + s * 60, 40 + rnd.randint(-10, 10), 16, fill)
        out.append(_png(img))
    return out
