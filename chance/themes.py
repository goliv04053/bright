# SPDX-License-Identifier: GPL-3.0-or-later
"""Colour themes (Chance's "Themes" settings).

"system" is plain Adwaita (light/dark from GNOME, or forced). The others
recolour Adwaita through its named colours, the way Chance's themes set
background, bar, primary (text) and secondary (accent) colours."""
from __future__ import annotations

from dataclasses import dataclass

from .i18n import N_, _


@dataclass
class Theme:
    name: str
    dark: bool
    background: str
    bar: str
    text: str
    accent: str
    quote: str = ""          # greentext colour ("" = the default for light/dark)
    card: str = ""           # post/card background ("" = mix of background and bar)


THEMES: dict[str, Theme] = {
    "chance-light": Theme(N_("Chance Light"), False, "#ffffff", "#f9f9f9", "#000000", "#f44336"),
    "chance-dark": Theme(N_("Chance Dark"), True, "#141414", "#282828", "#ffffff", "#f44336"),
    "yotsuba": Theme("Yotsuba", False, "#ffffee", "#f0e0d6", "#800000", "#cc1105", "#789922", "#f0e0d6"),
    "yotsuba-b": Theme("Yotsuba B", False, "#eef2ff", "#d6daf0", "#000000", "#34345c", "#789922", "#d6daf0"),
    "tomorrow": Theme("Tomorrow", True, "#1d1f21", "#282a2e", "#c5c8c6", "#81a2be", "#b5bd68", "#282a2e"),
    "photon": Theme("Photon", False, "#eeeeee", "#dddddd", "#333333", "#ff6600", "#789922", "#dddddd"),
}


def _rgb(c: str) -> tuple[int, int, int]:
    c = c.lstrip("#")
    if len(c) == 3:
        c = "".join(ch * 2 for ch in c)
    return int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)


def mix(a: str, b: str, t: float) -> str:
    ra, ga, ba = _rgb(a)
    rb, gb, bb = _rgb(b)
    return "#%02x%02x%02x" % (round(ra + (rb - ra) * t), round(ga + (gb - ga) * t), round(ba + (bb - ba) * t))


def luminance(c: str) -> float:
    r, g, b = (x / 255 for x in _rgb(c))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def theme_for(settings_data: dict) -> Theme | None:
    key = settings_data.get("theme", "system")
    if key == "custom":
        c = settings_data.get("custom_theme") or {}
        try:
            return Theme(_("Custom"), bool(c.get("dark")), c["background"], c["bar"], c["text"], c["accent"])
        except KeyError:
            return None
    return THEMES.get(key)


def css(theme: Theme | None) -> str:
    if theme is None:
        return ""
    t = theme
    card = t.card or mix(t.background, t.bar, 0.6)
    on_accent = "#ffffff" if luminance(t.accent) < 0.6 else "#000000"
    lines = {
        "window_bg_color": t.background, "window_fg_color": t.text,
        "view_bg_color": t.background, "view_fg_color": t.text,
        "headerbar_bg_color": t.bar, "headerbar_fg_color": t.text, "headerbar_backdrop_color": t.bar,
        "sidebar_bg_color": t.bar, "sidebar_fg_color": t.text, "sidebar_backdrop_color": t.bar,
        "secondary_sidebar_bg_color": t.bar, "secondary_sidebar_fg_color": t.text,
        "card_bg_color": card, "card_fg_color": t.text,
        "popover_bg_color": t.background, "popover_fg_color": t.text,
        "dialog_bg_color": t.background, "dialog_fg_color": t.text,
        "accent_bg_color": t.accent, "accent_color": t.accent, "accent_fg_color": on_accent,
    }
    out = [f"@define-color {k} {v};" for k, v in lines.items()]
    # posts sit on the card colour, like replies on a classic imageboard
    out.append(f".chance-thread > row {{ background: {card}; border-bottom: 1px solid {t.background}; }}")
    out.append(f".chance-thread > row:hover {{ background: {mix(card, t.text, 0.04)}; }}")
    return "\n".join(out)


def apply(app, settings_data: dict) -> Theme | None:
    """Set the colour scheme and the theme CSS on the running app."""
    from gi.repository import Adw
    sm = Adw.StyleManager.get_default()
    # high contrast wins over the app's own colours
    theme = None if sm.get_high_contrast() else theme_for(settings_data)
    if theme is not None:
        sm.set_color_scheme(Adw.ColorScheme.FORCE_DARK if theme.dark else Adw.ColorScheme.FORCE_LIGHT)
    else:
        scheme = settings_data.get("color_scheme", "default")
        sm.set_color_scheme({"light": Adw.ColorScheme.FORCE_LIGHT,
                             "dark": Adw.ColorScheme.FORCE_DARK}.get(scheme, Adw.ColorScheme.DEFAULT))
    scale = int(settings_data.get("text_scale", 100) or 100)
    extra = f".chance-post, .chance-card, .chance-result {{ font-size: {scale}%; }}" if scale != 100 else ""
    provider = getattr(app, "theme_provider", None)
    if provider is not None:
        text = css(theme) + "\n" + extra
        if hasattr(provider, "load_from_string"):
            provider.load_from_string(text)
        else:
            provider.load_from_data(text.encode())
    return theme
