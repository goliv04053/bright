# SPDX-License-Identifier: GPL-3.0-or-later
"""Keyboard shortcuts window (Ctrl+?)."""
from __future__ import annotations

from html import escape

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gtk  # noqa: E402
from ..i18n import N_, _  # noqa: E402

SECTIONS = [
    (N_("General"), [
        ("<Control>comma", N_("Preferences")),
        ("<Control>question", N_("Keyboard Shortcuts")),
        ("<Control>k", N_("Go to Board")),
        ("<Control>l", N_("Open Address")),
        ("F10", N_("Main Menu")),
        ("<Control>q", N_("Quit")),
    ]),
    (N_("Tabs"), [
        ("<Control>t", N_("New Tab")),
        ("<Control>w", N_("Close Tab")),
        ("<Control>Tab <Control>Page_Down", N_("Next Tab")),
        ("<Shift><Control>Tab <Control>Page_Up", N_("Previous Tab")),
        ("<Control>Home <Control>End", N_("First / Last Tab")),
        ("<Alt>1...<Alt>9", N_("Go to Tab 1 to 9")),
    ]),
    (N_("Sidebar"), [
        ("F9", N_("Show or Hide")),
        ("<Control>1", N_("Boards")),
        ("<Control>2", N_("Watched Threads")),
        ("<Control>3", N_("Saved")),
        ("<Control>4", N_("History")),
    ]),
    (N_("Catalog"), [
        ("<Control>f", N_("Search the Catalog (or Just Start Typing)")),
        ("<Control>r F5", N_("Reload")),
        ("<Control>n", N_("New Thread")),
        ("<Shift>F10 Menu", N_("Card Menu")),
    ]),
    (N_("Text"), [
        ("<Control>plus", N_("Larger Text")),
        ("<Control>minus", N_("Smaller Text")),
        ("<Control>0", N_("Normal Text Size")),
    ]),
    (N_("Thread"), [
        ("<Control>f", N_("Search in Thread")),
        ("<Control>g", N_("Next Result")),
        ("<Shift><Control>g", N_("Previous Result")),
        ("<Shift>F10 Menu", N_("Post Menu")),
        ("<Control>e", N_("Reply")),
        ("<Control>Return", N_("Send the Post")),
        ("Escape", N_("Close the Reply Box")),
        ("<Shift><Control>m", N_("Thread Media")),
        ("<Control>r F5", N_("Reload")),
        ("<Control>d", N_("Save the Thread")),
        ("<Alt>Left", N_("Back")),
    ]),
    (N_("Gallery"), [
        ("Left Right", N_("Previous / Next")),
        ("Home End", N_("First / Last")),
        ("plus minus", N_("Zoom In / Out")),
        ("1 0", N_("Actual Size / Fit")),
        ("r", N_("Rotate")),
        ("t", N_("Thumbnail Strip")),
        ("g", N_("Grid With All the Media")),
        ("m", N_("Sound On/Off")),
        ("f F11", N_("Fullscreen")),
        ("<Control>s", N_("Save")),
        ("<Control>c", N_("Copy Image")),
        ("Escape <Control>w", N_("Close")),
    ]),
]


def build_xml() -> str:
    groups = []
    for title, items in SECTIONS:
        rows = "".join(
            f'<child><object class="GtkShortcutsShortcut"><property name="accelerator">{escape(acc)}</property>'
            f'<property name="title">{escape(_(label))}</property></object></child>' for acc, label in items)
        groups.append(f'<child><object class="GtkShortcutsGroup"><property name="title">{escape(_(title))}</property>'
                      f"{rows}</object></child>")
    return ('<interface><object class="GtkShortcutsWindow" id="win"><property name="modal">1</property>'
            '<child><object class="GtkShortcutsSection"><property name="section-name">main</property>'
            '<property name="max-height">16</property>' + "".join(groups) + "</object></child></object></interface>")


def _show_adw(parent) -> bool:
    """Libadwaita 1.8+ (GNOME 49): the new shortcuts dialog. GtkShortcutsWindow
    is deprecated since GTK 4.18."""
    if not (hasattr(Adw, "ShortcutsDialog") and hasattr(Adw, "ShortcutsItem")):
        return False
    dlg = Adw.ShortcutsDialog()
    for title, items in SECTIONS:
        sec = Adw.ShortcutsSection(title=_(title))
        for acc, label in items:
            sec.add(Adw.ShortcutsItem(title=_(label), accelerator=acc))
        dlg.add(sec)
    dlg.present(parent)
    return True


def show(parent):
    if _show_adw(parent):
        return None
    builder = Gtk.Builder.new_from_string(build_xml(), -1)
    win = builder.get_object("win")
    win.set_transient_for(parent)
    win.present()
    return win
