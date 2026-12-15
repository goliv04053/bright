# SPDX-License-Identifier: GPL-3.0-or-later
from __future__ import annotations

import unicodedata
from datetime import datetime, timezone


def relative_time(t: datetime, now: datetime | None = None) -> str:
    now = now or datetime.now(timezone.utc)
    s = int((now - t).total_seconds())
    if s < 60:
        return "agora"
    if s < 3600:
        return f"há {s // 60} min"
    if s < 86400:
        return f"há {s // 3600} h"
    if s < 86400 * 30:
        d = s // 86400
        return f"há {d} dia" + ("s" if d > 1 else "")
    if s < 86400 * 365:
        m = s // (86400 * 30)
        return f"há {m} " + ("meses" if m > 1 else "mês")
    y = s // (86400 * 365)
    return f"há {y} ano" + ("s" if y > 1 else "")


def local_time(t: datetime) -> str:
    return t.astimezone().strftime("%d/%m/%Y %H:%M:%S")


def post_time(t: datetime) -> str:
    """Time shown on posts and cards: relative, or the date if the user prefers."""
    from . import settings
    if settings.get("absolute_time"):
        return t.astimezone().strftime("%d/%m/%Y %H:%M")
    return relative_time(t)


def fold(text: str | None) -> str:
    """Lower-case text without accents, for searches ("Ação" matches "acao")."""
    if not text:
        return ""
    norm = unicodedata.normalize("NFKD", text)
    return "".join(c for c in norm if not unicodedata.combining(c)).casefold()
