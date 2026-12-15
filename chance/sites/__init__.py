# SPDX-License-Identifier: GPL-3.0-or-later
"""Site registry (makeSite() in lib/sites/imageboard_site.dart)."""
from __future__ import annotations

from .base import Site
from .chan4 import Site4Chan
from .lainchan import SiteLainchan

TYPES: dict[str, type[Site]] = {
    "lainchan": SiteLainchan,
    "4chan": Site4Chan,
}

# Same default as Chance: its own test server, plus 4chan.
TESTCHAN = {
    "type": "lainchan", "name": "testchan", "baseUrl": "boards.chance.surf",
    "maxUploadSizeBytes": 8000000, "filesPerPost": 3,
}
BUILTIN_SITES = {
    "testchan": TESTCHAN,
    "4chan": {"type": "4chan", "name": "4chan"},
}
SITE_LIST_URL = "https://api.chance.surf/preferences/sites?platform=linux"


class UnsupportedSite(Exception):
    pass


def make_site(key: str, data: dict) -> Site:
    cls = TYPES.get(data.get("type", ""))
    if cls is None:
        raise UnsupportedSite(f"Tipo de site ainda não suportado: {data.get('type')}")
    return cls(key, data)


def is_supported(data: dict) -> bool:
    return data.get("type") in TYPES
