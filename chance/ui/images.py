# SPDX-License-Identifier: GPL-3.0-or-later
"""Asynchronous image loading into Gdk.Textures with a small memory cache."""
from __future__ import annotations

from collections import OrderedDict

import gi

gi.require_version("Gdk", "4.0")
gi.require_version("Gtk", "4.0")
from gi.repository import Gdk, GLib, Gtk  # noqa: E402

from .. import net  # noqa: E402

_MAX = 400
_cache: "OrderedDict[str, Gdk.Texture]" = OrderedDict()
_waiting: dict[str, list] = {}


def _decode(url: str, progress=None) -> Gdk.Texture:
    data = net.cached_bytes(url, progress=progress)
    return Gdk.Texture.new_from_bytes(GLib.Bytes.new(data))


def load(url: str, callback, error=None, progress=None) -> None:
    """callback(texture) on the main loop; error(exc) if it fails."""
    if not url:
        if error:
            error(ValueError("sem URL"))
        return
    tex = _cache.get(url)
    if tex is not None:
        _cache.move_to_end(url)
        callback(tex)
        return
    if url in _waiting:
        _waiting[url].append((callback, error))
        return
    _waiting[url] = [(callback, error)]

    def ok(texture):
        _cache[url] = texture
        while len(_cache) > _MAX:
            _cache.popitem(last=False)
        for cb, _ in _waiting.pop(url, []):
            cb(texture)

    def fail(exc):
        for _, eb in _waiting.pop(url, []):
            if eb:
                eb(exc)

    net.submit(_decode, url, progress, callback=ok, error=fail)


def set_picture(picture: Gtk.Picture, url: str) -> None:
    """Load url into picture unless the picture was reused for another url."""
    picture._want_url = url  # type: ignore[attr-defined]
    picture.set_paintable(None)

    def ok(tex):
        if getattr(picture, "_want_url", None) == url:
            picture.set_paintable(tex)

    load(url, ok)
