"""Draw Bright's icons from basic shapes (no outside art):

- bright/data/icons/hicolor/scalable/apps/io.github.goliv04053.Bright.svg: a white light
  bulb whose glass is a globe, with two four-pointed stars, on a rounded square that goes
  from purple to graphite;
- bright/data/icons/hicolor/symbolic/apps/io.github.goliv04053.Bright-symbolic.svg: the
  same bulb in one color, made only of filled shapes (GTK paints every shape of a symbolic
  icon with the text color, so strokes would turn into blobs).

    python3 tools/icon.py

The PNG copies (48, 64, 128 and 256 px) are these SVGs rendered by any SVG renderer; with
Playwright: page.set_content('<img src="file://...svg" width=256>') and an element
screenshot with omit_background=True. tools/banner.py uses bulb() for the README banner.
"""
import math
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ICONS = os.path.join(ROOT, 'bright/data/icons/hicolor')
APP_ID = 'io.github.goliv04053.Bright'
TOP, BOTTOM, PROFILE = '#c000ff', '#333333', '#1f1f1f'


def star(cx, cy, r, k=0.16):
    """A four-pointed star with slightly curved sides."""
    c = r * k
    return (f'M{cx},{cy - r} Q{cx + c},{cy - c} {cx + r},{cy} Q{cx + c},{cy + c} {cx},{cy + r} '
            f'Q{cx - c},{cy + c} {cx - r},{cy} Q{cx - c},{cy - c} {cx},{cy - r} Z')


def globe(cx, cy, r, lat=0.55, mer=0.42):
    """Lines of a simple globe: outline, equator, axis, one meridian ellipse, two parallels."""
    dy = r * lat
    hx = math.sqrt(r * r - dy * dy)
    bow = r * 0.18
    return (f'<circle cx="{cx}" cy="{cy}" r="{r}"/>'
            f'<path d="M{cx},{cy - r} V{cy + r} M{cx - r},{cy} H{cx + r} '
            f'M{cx - hx:.2f},{cy - dy:.2f} Q{cx},{cy - dy + bow:.2f} {cx + hx:.2f},{cy - dy:.2f} '
            f'M{cx - hx:.2f},{cy + dy:.2f} Q{cx},{cy + dy - bow:.2f} {cx + hx:.2f},{cy + dy:.2f}"/>'
            f'<ellipse cx="{cx}" cy="{cy}" rx="{r * mer:.2f}" ry="{r}"/>')


def bulb(color='#fff', big_star=(100, 27, 12)):
    """The bulb in a 128 × 128 box: globe glass, two bars for the base, two stars."""
    return (f'<g fill="none" stroke="{color}" stroke-width="4.5" stroke-linecap="round">'
            f'{globe(60, 50, 27)}</g>'
            f'<g fill="{color}">'
            '<rect x="45" y="84" width="30" height="6" rx="3"/>'
            '<path d="M47,94 H73 A7,7 0 0 1 66,101 V102 A3,3 0 0 1 63,105 H57 A3,3 0 0 1 54,102 '
            'V101 A7,7 0 0 1 47,94 Z"/>'
            f'<path d="{star(*big_star)}"/>'
            f'<path d="{star(103, 62, 7)}" opacity="0.85"/></g>')


def app_icon():
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="128" height="128" viewBox="0 0 128 128">
  <!-- Bright's icon, designed by Gabriel and Luis Felipe do Nascimento, drawn from basic shapes. Free: GPL-3.0-or-later or CC-BY-SA-4.0, at your choice. -->
  <defs>
    <linearGradient id="bg" x1="0" y1="10" x2="0" y2="112" gradientUnits="userSpaceOnUse">
      <stop offset="0" stop-color="{TOP}"/><stop offset="1" stop-color="{BOTTOM}"/>
    </linearGradient>
  </defs>
  <rect x="10" y="14" width="108" height="102" rx="22" fill="{PROFILE}"/>
  <rect x="10" y="10" width="108" height="102" rx="22" fill="url(#bg)"/>
  {bulb()}
</svg>
'''


def ring(cx, cy, rx, ry, w):
    """An elliptical ring as one filled path (even-odd)."""
    def ell(a, b):
        return (f'M{cx - a:.2f},{cy} A{a:.2f},{b:.2f} 0 1 0 {cx + a:.2f},{cy} '
                f'A{a:.2f},{b:.2f} 0 1 0 {cx - a:.2f},{cy} Z')
    return ell(rx + w / 2, ry + w / 2) + ' ' + ell(rx - w / 2, ry - w / 2)


def symbolic():
    c = '#2e3436'
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 16 16">
  <path fill="{c}" fill-rule="evenodd" d="{ring(7, 6.5, 5, 5, 1.5)}"/>
  <path fill="{c}" fill-rule="evenodd" d="{ring(7, 6.5, 2, 5, 1.25)}"/>
  <rect fill="{c}" x="2" y="5.875" width="10" height="1.25"/>
  <rect fill="{c}" x="4.5" y="12.5" width="5" height="1.5" rx="0.75"/>
  <rect fill="{c}" x="5.5" y="14.5" width="3" height="1.5" rx="0.75"/>
  <path fill="{c}" d="{star(13.5, 2.5, 2.5, 0.2)}"/>
</svg>
'''


if __name__ == '__main__':
    with open(os.path.join(ICONS, 'scalable/apps', APP_ID + '.svg'), 'w') as f:
        f.write(app_icon())
    with open(os.path.join(ICONS, 'symbolic/apps', APP_ID + '-symbolic.svg'), 'w') as f:
        f.write(symbolic())
