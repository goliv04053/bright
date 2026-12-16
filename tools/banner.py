"""Draw the README banner, docs/banner.svg: the bulb from the app icon and the name
"Bright" on a purple-to-graphite gradient, with a wireframe globe and a star on the right.
Everything is drawn here from basic shapes; the name uses the Inter font (SIL OFL).

    python3 tools/banner.py

docs/banner.png is that SVG rendered at 1280 × 360 with Inter installed; for example, with
Playwright: page.goto("file://.../docs/banner.svg") and page.screenshot(omit_background=True).
"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from icon import BOTTOM, TOP, bulb, star  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
W, H = 1280, 360


def sphere(r=900.0):
    """A wireframe globe of radius r around (0, 0), seen from slightly above: 24 meridians
    and a parallel every 3.6°, front halves only."""
    out = []
    for k in range(13):
        rx = r * math.sin(math.radians(k * 7.5))
        out.append(f'<ellipse rx="{rx:.1f}" ry="{r}"/>' if rx > 0.5 else f'<path d="M0,{-r} V{r}"/>')
    lat = 1.8
    while lat < 90:
        y = r * math.sin(math.radians(lat))
        rr = r * math.cos(math.radians(lat))
        for cy in (y, -y):
            out.append(f'<path d="M{-rr:.1f},{cy:.1f} A{rr:.1f},{rr * 0.0175:.2f} 0 0 0 {rr:.1f},{cy:.1f}"/>')
        lat += 3.6
    out.append(f'<circle r="{r}"/>')
    return ''.join(out)


svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">
  <!-- README banner, designed by Gabriel and Luis Felipe do Nascimento, drawn from basic shapes. Free: GPL-3.0-or-later or CC-BY-SA-4.0, at your choice. -->
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="0" y2="{H}" gradientUnits="userSpaceOnUse">
      <stop offset="0" stop-color="{TOP}"/><stop offset="0.6" stop-color="#5a1a78"/>
      <stop offset="1" stop-color="{BOTTOM}"/>
    </linearGradient>
    <clipPath id="card"><rect width="{W}" height="{H}" rx="16"/></clipPath>
  </defs>
  <rect width="{W}" height="{H}" rx="16" fill="url(#bg)"/>
  <g clip-path="url(#card)">
    <g transform="translate(1150 430) scale(0.3439)" fill="none" stroke="#fff" stroke-width="5.5"
       opacity="0.55">{sphere()}</g>
  </g>
  <path d="{star(987, 67, 27, 0.148)}" fill="#fff"/>
  <g transform="translate(70 70) scale(1.71875)">{bulb(big_star=(104, 25, 13))}</g>
  <text x="310" y="221.5" font-family="Inter, Cantarell, sans-serif" font-weight="600"
        font-size="150" letter-spacing="-2" fill="#fff">Bright</text>
</svg>
'''

with open(os.path.join(ROOT, 'docs', 'banner.svg'), 'w') as f:
    f.write(svg)
