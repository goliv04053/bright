# SPDX-License-Identifier: GPL-3.0-or-later
"""Small shared widgets: the loading spinner (HIG Spinners), error details."""
from __future__ import annotations

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, GLib, Gtk  # noqa: E402

from .. import errors  # noqa: E402
from ..i18n import _  # noqa: E402

SPINNER_DELAY_MS = 600


def spinner(size: int = 32) -> Gtk.Widget:
    """A centred spinner that only appears when the wait lasts more than a
    moment, so quick loads don't flash an animation. Uses Adw.Spinner
    (Libadwaita 1.6+) and falls back to Gtk.Spinner."""
    if hasattr(Adw, "Spinner"):
        sp = Adw.Spinner(width_request=size, height_request=size)
    else:
        sp = Gtk.Spinner(spinning=True, width_request=size, height_request=size)
    sp.set_halign(Gtk.Align.CENTER)
    sp.set_valign(Gtk.Align.CENTER)
    sp.set_opacity(0)
    state = {"src": 0}

    def show():
        state["src"] = 0
        sp.set_opacity(1)
        return False

    def mapped(*_):
        sp.set_opacity(0)
        if state["src"]:
            GLib.source_remove(state["src"])
        state["src"] = GLib.timeout_add(SPINNER_DELAY_MS, show)

    def unmapped(*_):
        if state["src"]:
            GLib.source_remove(state["src"])
            state["src"] = 0
        sp.set_opacity(0)

    sp.connect("map", mapped)
    sp.connect("unmap", unmapped)
    return sp


def details_button(parent_getter) -> Gtk.Button:
    """A _("Details") button for an error status page; set button.exc first."""
    btn = Gtk.Button(label=_("Details"), halign=Gtk.Align.CENTER)
    btn.add_css_class("flat")
    btn.exc = None

    def show(*_a):
        if btn.exc is None:
            return
        dlg = Adw.AlertDialog(heading=_("Error Details"), body=errors.detail(btn.exc))
        dlg.set_body_use_markup(False)
        dlg.add_response("close", _("Close"))
        dlg.present(parent_getter())
    btn.connect("clicked", show)
    return btn


def error_page(title: str, retry_cb, parent_getter) -> Adw.StatusPage:
    """Status page for a failed load: plain message, Try Again, Details."""
    page = Adw.StatusPage(icon_name="dialog-error-symbolic", title=title)
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, halign=Gtk.Align.CENTER)
    retry = Gtk.Button(label=_("Try Again"), halign=Gtk.Align.CENTER)
    retry.add_css_class("pill")
    retry.add_css_class("suggested-action")
    retry.connect("clicked", lambda *_: retry_cb())
    box.append(retry)
    page.details = details_button(parent_getter)
    box.append(page.details)
    page.set_child(box)

    def show_error(exc):
        page.set_description(errors.describe(exc))
        page.details.exc = exc
    page.show_error = show_error
    return page


def add_text_zoom(widget, app):
    """Ctrl++ / Ctrl+− / Ctrl+0 and Ctrl+scroll change the text size of posts
    and catalogue cards (the same setting as in Preferences)."""
    sc = Gtk.ShortcutController()
    for trig, step in (("<Control>plus", 10), ("<Control>equal", 10), ("<Control>KP_Add", 10),
                       ("<Control>minus", -10), ("<Control>KP_Subtract", -10),
                       ("<Control>0", 0), ("<Control>KP_0", 0)):
        sc.add_shortcut(Gtk.Shortcut.new(Gtk.ShortcutTrigger.parse_string(trig),
                                         Gtk.CallbackAction.new(lambda *_a, s=step: (app.change_text_scale(s), True)[1])))
    widget.add_controller(sc)
    scroll = Gtk.EventControllerScroll(flags=Gtk.EventControllerScrollFlags.VERTICAL
                                       | Gtk.EventControllerScrollFlags.DISCRETE)
    scroll.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)

    def on_scroll(ctl, _dx, dy):
        if not ctl.get_current_event_state() & Gdk.ModifierType.CONTROL_MASK or not dy:
            return False
        app.change_text_scale(-10 if dy > 0 else 10)
        return True
    scroll.connect("scroll", on_scroll)
    widget.add_controller(scroll)
