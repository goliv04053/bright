# SPDX-License-Identifier: GPL-3.0-or-later
"""Bring the data of the previous name over on the first start.

Up to version 1.2.1 the app was called "Chance for GNOME" and kept its files in
~/.config/chance-gtk and ~/.local/share/chance-gtk (database chance.db). Bright keeps
them in ~/.config/bright and ~/.local/share/bright (bright.db). The old folders are
copied, never moved or deleted, so going back to an old AppImage still works.

This module must not import the rest of the app: it runs before the interface
language is read from the settings."""
from __future__ import annotations

import os
import shutil
from pathlib import Path

OLD = "chance-gtk"
NEW = "bright"
OLD_DB = "chance.db"
NEW_DB = "bright.db"


def _base(var: str, default: str) -> Path:
    return Path(os.environ.get(var) or os.path.expanduser(default))


def _empty(d: Path) -> bool:
    return not d.exists() or not any(d.iterdir())


def migrate() -> list[str]:
    """Copy the old config and data folders if the new ones are still empty.
    Returns what was copied (for the tests)."""
    done = []
    for var, default in (("XDG_CONFIG_HOME", "~/.config"), ("XDG_DATA_HOME", "~/.local/share")):
        base = _base(var, default)
        old, new = base / OLD, base / NEW
        if not old.is_dir() or not _empty(new):
            continue
        try:
            shutil.copytree(old, new, dirs_exist_ok=True)
            for suffix in ("", "-wal", "-shm", "-journal"):
                src = new / (OLD_DB + suffix)
                if src.exists():
                    src.rename(new / (NEW_DB + suffix))
            done.append(str(new))
        except OSError:
            # Starting with empty settings is better than not starting at all
            continue
    return done
