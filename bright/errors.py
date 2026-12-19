# SPDX-License-Identifier: GPL-3.0-or-later
"""Plain-language error messages (HIG Writing Style: the user's terms, not
the system's). describe(exc) gives a short sentence for the screen; the
technical detail stays available behind a Details button."""
from __future__ import annotations

import json
import socket
import ssl
import urllib.error
from .i18n import _  # noqa: E402


def is_offline(exc: BaseException) -> bool:
    """True when the error means the network itself is unreachable."""
    reason = getattr(exc, "reason", exc)
    if isinstance(reason, socket.gaierror):
        return True
    if isinstance(reason, OSError) and getattr(reason, "errno", None) in (101, 113):   # ENETUNREACH, EHOSTUNREACH
        return True
    return False


def describe(exc: BaseException) -> str:
    from . import net
    from .sites.base import ArchivesFailed
    if isinstance(exc, ArchivesFailed):
        return describe(exc.main)
    if isinstance(exc, net.Blocked):
        return _("The site blocked this connection")
    if isinstance(exc, net.GatewayRequired):
        return _("The site asks for a browser check")
    if isinstance(exc, net.HTTPError):
        code = exc.status
        if code == 404:
            return _("Not found on the site; it may have been deleted")
        if code in (401, 403):
            return _("The site refused access")
        if code == 429:
            return _("The site got too many requests; wait a little and try again")
        if 500 <= code < 600:
            return _("The site is down or having problems")
        return _("The site answered with an error ({code})").format(code=code)
    if is_offline(exc):
        return _("No internet connection")
    reason = getattr(exc, "reason", exc)
    if isinstance(reason, (socket.timeout, TimeoutError)):
        return _("The site took too long to answer")
    if isinstance(reason, ssl.SSLError):
        return _("Problem with the site's security certificate")
    if isinstance(reason, ConnectionRefusedError):
        return _("The site refused the connection")
    if isinstance(reason, (ConnectionError, urllib.error.URLError, OSError)):
        return _("Could not reach the site")
    if isinstance(exc, (json.JSONDecodeError, ValueError, KeyError, IndexError, TypeError)):
        return _("The site answered something the app does not understand")
    return _("Something went wrong")


def detail(exc: BaseException) -> str:
    """The technical text, for the Details button."""
    name = type(exc).__name__
    text = str(exc)
    return f"{name}: {text}" if text else name
