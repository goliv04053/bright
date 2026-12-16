# SPDX-License-Identifier: GPL-3.0-or-later
"""Site registry (makeSite() in lib/sites/imageboard_site.dart)."""
from __future__ import annotations

import json
from pathlib import Path

from .base import Site
from .chan4 import Site4Chan
from .dvach import SiteDvach
from .forums import SiteJForum, SiteXenforo
from .futaba import SiteFutaba
from .hackernews import SiteHackerNews
from .jschan import SiteJsChan
from .karachan import SiteKarachan
from .lainchan import SiteLainchan
from .lynxchan import Site8Chan, SiteLynxchan
from .reddit import SiteReddit
from .vichan import (Site8Kun, SiteErischan, SiteFrenschan, SiteLainchan2, SiteLainchanOrg, SiteSoyjak,
                     SiteWizchan)
from ..i18n import _

TYPES: dict[str, type[Site]] = {
    "lainchan": SiteLainchan,
    "lainchan_org": SiteLainchanOrg,
    "lainchan2": SiteLainchan2,
    "wizchan": SiteWizchan,
    "frenschan": SiteFrenschan,
    "erischan": SiteErischan,
    "soyjak": SiteSoyjak,
    "8kun": Site8Kun,
    "4chan": Site4Chan,
    "jschan": SiteJsChan,
    "lynxchan": SiteLynxchan,
    "8chan": Site8Chan,
    "hackernews": SiteHackerNews,
    "reddit": SiteReddit,
    "dvach": SiteDvach,
    "futaba": SiteFutaba,
    "karachan": SiteKarachan,
    "xenforo": SiteXenforo,
    "jforum": SiteJForum,
}

# Public FoolFuuka archives of 4chan (boards come from each archive's API)
ARCHIVES_4CHAN = [
    {"type": "foolfuuka", "name": "desuarchive", "baseUrl": "desuarchive.org",
     "staticUrl": "desu-usergeneratedcontent.xyz"},
    {"type": "foolfuuka", "name": "archived.moe", "baseUrl": "archived.moe", "staticUrl": "archived.moe"},
    {"type": "foolfuuka", "name": "4plebs", "baseUrl": "archive.4plebs.org", "staticUrl": "archive.4plebs.org"},
    {"type": "foolfuuka", "name": "b4k", "baseUrl": "arch.b4k.dev", "staticUrl": "arch.b4k.dev"},
    {"type": "foolfuuka", "name": "palanq", "baseUrl": "archive.palanq.win", "staticUrl": "archive.palanq.win"},
]
BUILTIN_SITES = {
    "4chan": {"type": "4chan", "name": "4chan", "archives": ARCHIVES_4CHAN},
}
# Sites that used to be built in and are taken out of saved settings
REMOVED_SITES = ("testchan",)
SITE_LIST = Path(__file__).resolve().parent.parent / "data" / "sites.json"


def known_sites() -> dict:
    """Every site in bright/data/sites.json, by key (same shape as Chance's site list)."""
    with open(SITE_LIST, encoding="utf-8") as f:
        return json.load(f)["sites"]


class UnsupportedSite(Exception):
    pass


def make_site(key: str, data: dict) -> Site:
    cls = TYPES.get(data.get("type", ""))
    if cls is None:
        raise UnsupportedSite(_("This kind of site is not supported yet: {type}").format(type=data.get("type")))
    return cls(key, data)


def is_supported(data: dict) -> bool:
    return data.get("type") in TYPES
