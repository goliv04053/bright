"""Draw the README banner, docs/banner.svg: the app icon and the name on soft, wavy
bands that go from green to black.

    python3 tools/banner.py

docs/banner.png is that SVG rendered at 1280 × 360. Any SVG renderer that knows the
Cantarell or Inter font works; for example, with Playwright:
page.goto("file://.../docs/banner.svg") and page.screenshot(omit_background=True).
"""
import math
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
icon = open(os.path.join(ROOT, 'bright/data/icons/hicolor/scalable/apps/io.github.goliv04053.Bright.svg')).read()
inner = re.search(r'<svg[^>]*>(.*)</svg>', icon, re.S).group(1)
inner = re.sub(r'<!--.*?-->', '', inner, flags=re.S)
W, H = 1280, 360
SLANT = 0.55   # x shift per unit of y going up, like the "/" strokes of the sketch
N = 16
stops = [(0, (0x9f, 0xd6, 0xa2)), (0.3, (0x49, 0x7c, 0x4a)), (0.65, (0x2d, 0x5a, 0x31)), (1, (0x0b, 0x16, 0x0c))]
def color(t):
    for (a, ca), (b, cb) in zip(stops, stops[1:]):
        if t <= b:
            f = (t - a) / (b - a)
            return '#%02x%02x%02x' % tuple(round(x + (y - x) * f) for x, y in zip(ca, cb))
    return '#0b160c'
def edge(x0, k):
    # a slanted wavy line from the bottom (y=H) to the top (y=0), starting at x0 on the bottom
    pts = []
    for j in range(0, 41):
        y = H + 20 - (H + 40) * j / 40
        x = x0 + SLANT * (H - y) + 18 * math.sin(y / 50)
        pts.append((x, y))
    return pts
span = W + SLANT * H + 80
step = span / N
bands = []
for i in range(-1, N + 3):
    x0 = -SLANT * H - 40 + i * step
    left = edge(x0, i)
    right = edge(x0 + step + 2, i + 1)
    pts = left + right[::-1]
    d = 'M' + ' L'.join(f'{x:.1f} {y:.1f}' for x, y in pts) + ' Z'
    mid = x0 + step / 2 + SLANT * H / 2
    t = min(max(mid / W, 0), 1)
    bands.append(f'<path d="{d}" fill="{color(t)}"/>')
svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">
  <!-- README banner: the app icon (for now Chance's original art by Callum Moffat, GPL-3.0)
       and the name on slanted wavy bands going from green to black. -->
  <defs><clipPath id="c"><rect width="{W}" height="{H}" rx="28"/></clipPath>
    <linearGradient id="bgsoft" x1="0" y1="0" x2="{W}" y2="0" gradientUnits="userSpaceOnUse"><stop offset="0" stop-color="#9fd6a2"/><stop offset="0.3" stop-color="#497c4a"/><stop offset="0.65" stop-color="#2d5a31"/><stop offset="1" stop-color="#0b160c"/></linearGradient>
    <filter id="soft" x="-10%" y="-20%" width="120%" height="140%"><feGaussianBlur stdDeviation="10"/></filter></defs>
  <g clip-path="url(#c)">
    <rect width="{W}" height="{H}" fill="url(#bgsoft)"/>
    <g filter="url(#soft)">{''.join(bands)}</g>
  </g>
  <svg x="90" y="60" width="240" height="240" viewBox="0 0 128 128">{inner}</svg>
  <text x="380" y="226" font-family="Cantarell, Inter, sans-serif" font-weight="800" font-size="150" letter-spacing="-3" fill="#ffffff">Bright</text>
</svg>
'''
open(os.path.join(ROOT, 'docs/banner.svg'), 'w').write(svg)
