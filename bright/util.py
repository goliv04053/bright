# SPDX-License-Identifier: GPL-3.0-or-later
from __future__ import annotations

import unicodedata
from datetime import datetime, timezone

from .i18n import _, decimal_point, ngettext


def relative_time(t: datetime, now: datetime | None = None) -> str:
    now = now or datetime.now(timezone.utc)
    s = int((now - t).total_seconds())
    if s < 60:
        return _("now")
    if s < 3600:
        return _("{n} min ago").format(n=s // 60)
    if s < 86400:
        return _("{n} h ago").format(n=s // 3600)
    if s < 86400 * 30:
        d = s // 86400
        return ngettext("{n} day ago", "{n} days ago", d).format(n=d)
    if s < 86400 * 365:
        m = s // (86400 * 30)
        return ngettext("{n} month ago", "{n} months ago", m).format(n=m)
    y = s // (86400 * 365)
    return ngettext("{n} year ago", "{n} years ago", y).format(n=y)


def local_time(t: datetime) -> str:
    # Translators: strftime format of a full date and time.
    return t.astimezone().strftime(_("%m/%d/%Y %H:%M:%S"))


def post_time(t: datetime) -> str:
    """Time shown on posts and cards: relative, or the date if the user prefers."""
    from . import settings
    if settings.get("absolute_time"):
        # Translators: strftime format of the date on posts.
        return t.astimezone().strftime(_("%m/%d/%Y %H:%M"))
    return relative_time(t)


def fold(text: str | None) -> str:
    """Lower-case text without accents, for searches ("Ação" matches "acao")."""
    if not text:
        return ""
    norm = unicodedata.normalize("NFKD", text)
    return "".join(c for c in norm if not unicodedata.combining(c)).casefold()


def human_size(n: float) -> str:
    """File size with the language's decimal separator and a narrow no-break
    space before the unit ("797,2 KB" in Portuguese, "797.2 KB" in English)."""
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            num = f"{n:.0f}" if unit == "B" else f"{n:.1f}".replace(".", decimal_point())
            return f"{num}\u202f{unit}"
        n /= 1024
    return str(n)
