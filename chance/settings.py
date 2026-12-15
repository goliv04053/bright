# SPDX-License-Identifier: GPL-3.0-or-later
"""Small JSON settings file in ~/.config/chance-gtk/settings.json."""
from __future__ import annotations

import json
import os
from pathlib import Path

from .sites import BUILTIN_SITES

DEFAULTS = {
    # key -> site config (same shape as Chance's sites.json entries)
    "sites": dict(BUILTIN_SITES),
    "site_order": list(BUILTIN_SITES),
    "current_site": "testchan",
    "current_board": {},          # site key -> board name
    "favorite_boards": {},        # site key -> [board names]
    "catalog_sort": "bump",
    "show_nsfw_boards": True,
    "hide_spoilers": True,
    "filters": "",
    "watch_interval_minutes": 5,
    "watch_notifications": True,
    "thread_autoupdate_seconds": 60,
    "gallery_muted": False,
    "post_name": "",
    "watch_on_post": True,         # watch a thread automatically after posting in it
}


def config_dir() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    d = Path(base) / "chance-gtk"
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
            pass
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
