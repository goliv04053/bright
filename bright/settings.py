# SPDX-License-Identifier: GPL-3.0-or-later
"""Small JSON settings file in ~/.config/bright/settings.json."""
from __future__ import annotations

import json
import os
from pathlib import Path

from .sites import BUILTIN_SITES, REMOVED_SITES
from .i18n import _

DEFAULTS = {
    # key -> site config (same shape as Chance's sites.json entries)
    "sites": dict(BUILTIN_SITES),
    "site_order": list(BUILTIN_SITES),
    "current_site": "4chan",
    "current_board": {},          # site key -> board name
    "favorite_boards": {},        # site key -> [board names]
    "catalog_sort": "bump",
    "catalog_view": "grid",       # grid | list
    "language": "",               # "" = follow the system; else a code like "pt_BR"
    # window state (not part of backups)
    "window_width": 1200,
    "window_height": 800,
    "window_maximized": False,
    "sidebar_visible": True,
    "show_nsfw_boards": True,
    "hide_spoilers": True,
    "filters": "",
    "watch_interval_minutes": 5,
    "watch_notifications": True,
    "thread_autoupdate_seconds": 60,
    "gallery_muted": False,
    "post_name": "",
    "watch_on_post": True,         # watch a thread automatically after posting in it
    # --- appearance (phase 6) ---
    "theme": "system",             # key of themes.THEMES, "custom", or "system" (Adwaita)
    "color_scheme": "default",     # for the system theme: default (follow GNOME), light, dark
    "custom_theme": {"dark": False, "background": "#ffffff", "bar": "#f9f9f9",
                     "text": "#000000", "accent": "#e01b24"},
    "text_scale": 100,             # percent, posts and catalog cards
    "thumb_size": 120,             # px, post thumbnails (OP gets 1.5x)
    "card_width": 190,             # px, catalog cards
    "absolute_time": False,        # 15/12/2026 10:20 instead of "há 5 min"
    "show_ids": True,
    "show_flags": True,
    "hide_default_names": False,   # hide "Anonymous" and the like
    "video_loop": True,
    "download_dir": "",            # "" = ask every time (starts in ~/Downloads)
    "history_days": 0,             # 0 = keep forever
    # Thread layout (Chance's tree mode). Reddit and Hacker News are always trees.
    "thread_layout": "linear",     # linear | tree, for threads opened the first time
    "tree_hide_nested": False,     # replies to top-level posts start collapsed
    "tree_collapsed_show_body": False,
    "tree_replies_to_op_top_level": True,
    "tree_new_at_bottom": True,    # replies from the automatic refresh wait below the tree
}

_current: "Settings | None" = None


def current() -> "Settings | None":
    """The settings of the running app (None in tests that never made one)."""
    return _current


def get(key, default=None):
    s = _current
    if s is None:
        return DEFAULTS.get(key, default)
    return s.data.get(key, DEFAULTS.get(key, default))


def config_dir() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    d = Path(base) / "bright"
    d.mkdir(parents=True, exist_ok=True)
    return d


class Settings:
    def __init__(self, path: Path | None = None):
        self.path = path or config_dir() / "settings.json"
        self.data = json.loads(json.dumps(DEFAULTS))
        try:
            loaded = json.loads(self.path.read_text())
            if isinstance(loaded, dict):
                self.data.update(loaded)
        except (OSError, ValueError):
            self._add_test_sites()
        # Sites that are no longer offered (testchan) leave the saved settings
        for key in REMOVED_SITES:
            self.data["sites"].pop(key, None)
        if self.data["current_site"] not in self.data["sites"]:
            self.data["current_site"] = next(iter(self.data["sites"]), "")
        # Built-in sites saved by older versions get the newer config keys (e.g. archives)
        for key, builtin in BUILTIN_SITES.items():
            saved = self.data["sites"].get(key)
            if isinstance(saved, dict):
                for k, v in builtin.items():
                    saved.setdefault(k, v)
        # Keep order in sync with the set of sites
        order = [k for k in self.data["site_order"] if k in self.data["sites"]]
        order += [k for k in self.data["sites"] if k not in order]
        self.data["site_order"] = order
        global _current
        _current = self

    def _add_test_sites(self) -> None:
        """With BRIGHT_FIXTURES (tests and screenshot scripts), a new settings file
        starts on the made-up site of tests/make_fixtures.py."""
        root = os.environ.get("BRIGHT_FIXTURES")
        if not root:
            return
        try:
            extra = json.loads((Path(root) / "test-sites.json").read_text())
        except (OSError, ValueError):
            return
        self.data["sites"] = {**extra["sites"], **self.data["sites"]}
        self.data["site_order"] = list(extra["sites"]) + list(self.data["site_order"])
        self.data["current_site"] = extra["current_site"]

    def __getitem__(self, key):
        return self.data[key]

    def __setitem__(self, key, value):
        self.data[key] = value
        self.save()

    def save(self) -> None:
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data, indent=1, ensure_ascii=False))
        tmp.replace(self.path)

    # --- helpers ---------------------------------------------------------
    def add_site(self, key: str, data: dict) -> None:
        self.data["sites"][key] = data
        if key not in self.data["site_order"]:
            self.data["site_order"].append(key)
        self.save()

    def remove_site(self, key: str) -> None:
        self.data["sites"].pop(key, None)
        if key in self.data["site_order"]:
            self.data["site_order"].remove(key)
        if self.data["current_site"] == key:
            self.data["current_site"] = next(iter(self.data["site_order"]), "")
        self.save()

    def favorites(self, site: str) -> list[str]:
        return self.data["favorite_boards"].get(site, [])

    def toggle_favorite(self, site: str, board: str) -> bool:
        favs = self.data["favorite_boards"].setdefault(site, [])
        if board in favs:
            favs.remove(board)
            on = False
        else:
            favs.append(board)
            on = True
        self.save()
        return on


# --- backup ------------------------------------------------------------------------
BACKUP_KEYS = [k for k in DEFAULTS if k not in ("current_board", "window_width", "window_height",
                                                "window_maximized", "sidebar_visible")]


def export_backup(settings: "Settings") -> str:
    """Settings, sites, favourites and filters as JSON (no history or cookies)."""
    data = {k: settings.data[k] for k in BACKUP_KEYS if k in settings.data}
    return json.dumps({"bright-backup": 1, "settings": data}, indent=1, ensure_ascii=False)


def import_backup(settings: "Settings", text: str) -> int:
    """Merge a backup into the settings. Returns how many keys were restored."""
    obj = json.loads(text)
    if not isinstance(obj, dict) or "settings" not in obj or not isinstance(obj["settings"], dict):
        raise ValueError(_("This file is not a Bright backup"))
    n = 0
    for k, v in obj["settings"].items():
        if k in BACKUP_KEYS and isinstance(v, type(DEFAULTS[k])):
            settings.data[k] = v
            n += 1
    order = [k for k in settings.data["site_order"] if k in settings.data["sites"]]
    order += [k for k in settings.data["sites"] if k not in order]
    settings.data["site_order"] = order
    settings.save()
    return n
