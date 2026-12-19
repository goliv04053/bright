# SPDX-License-Identifier: GPL-3.0-or-later
"""Preferences pages added in phase 6: appearance, behaviour extras and data
(Chance's settings pages "Appearance", "Behaviour" and "Data")."""
from __future__ import annotations

from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk  # noqa: E402

from .. import net, themes  # noqa: E402
from ..settings import export_backup, import_backup  # noqa: E402
from ..i18n import NC_, N_, _, ngettext  # noqa: E402

SCHEMES = [("default", N_("Follow the System")), ("light", N_("Light")), ("dark", N_("Dark"))]
THEME_KEYS = ["system"] + list(themes.THEMES) + ["custom"]
THEME_NAMES = ([N_("Adwaita (GNOME default)")] + [t.name for t in themes.THEMES.values()] + [N_("Custom")])
CARD_SIZES = [(150, NC_("cards", "Small")), (190, NC_("cards", "Medium")), (240, NC_("cards", "Large"))]
THUMB_SIZES = [(90, NC_("thumbnails", "Small")), (120, NC_("thumbnails", "Medium")), (170, NC_("thumbnails", "Large"))]
HISTORY_DAYS = [(0, N_("Forever")), (7, N_("1 week")), (30, N_("1 month")), (90, N_("3 months")), (365, N_("1 year"))]


def _rgba(hexcolor):
    c = Gdk.RGBA()
    c.parse(hexcolor)
    return c


def _hex(rgba):
    return "#%02x%02x%02x" % (round(rgba.red * 255), round(rgba.green * 255), round(rgba.blue * 255))


def _threads(n):
    return ngettext("{n} thread", "{n} threads", n).format(n=n)


def _human(n):
    from ..util import human_size
    return human_size(n)


class _Combo(Adw.ComboRow):
    """ComboRow over (value, label) pairs bound to one settings key."""

    def __init__(self, dlg, key, choices, title, subtitle="", on_change=None):
        super().__init__(title=title, subtitle=subtitle,
                         model=Gtk.StringList.new([_(label) for _v, label in choices]))
        self.values = [v for v, _l in choices]
        cur = dlg.settings.data.get(key)
        if cur in self.values:
            self.set_selected(self.values.index(cur))
        else:   # a value saved by hand: pick the nearest number, or the first
            try:
                self.set_selected(min(range(len(self.values)), key=lambda i: abs(self.values[i] - cur)))
            except TypeError:
                self.set_selected(0)

        def changed(row, _p):
            i = row.get_selected()
            if 0 <= i < len(self.values):
                dlg.settings[key] = self.values[i]
                if on_change:
                    on_change()
        self.connect("notify::selected", changed)


def _switch(dlg, key, title, subtitle="", on_change=None):
    row = Adw.SwitchRow(title=title, subtitle=subtitle, active=bool(dlg.settings.data.get(key)))

    def changed(r, _p):
        dlg.settings[key] = r.get_active()
        if on_change:
            on_change()
    row.connect("notify::active", changed)
    return row


def language_group(dlg) -> Adw.PreferencesGroup:
    """Interface language: follow the system or pick one of the translations.
    Takes effect the next time Bright starts."""
    from .. import i18n
    g = Adw.PreferencesGroup(title=_("Language"))
    codes = [""] + i18n.available_languages()
    names = [_("Follow the System")] + [i18n.language_name(c) for c in codes[1:]]
    row = Adw.ComboRow(title=_("Interface language"), model=Gtk.StringList.new(names))
    cur = dlg.settings.data.get("language") or ""
    row.set_selected(codes.index(cur) if cur in codes else 0)

    def changed(r, _p):
        i = r.get_selected()
        if not 0 <= i < len(codes) or codes[i] == (dlg.settings.data.get("language") or ""):
            return
        dlg.settings["language"] = codes[i]
        # said in the language just picked, since that is the one they read
        dlg.add_toast(Adw.Toast(title=i18n.translate_to(codes[i], N_("Restart Bright to change the language")),
                                timeout=6))
    row.connect("notify::selected", changed)
    g.add(row)
    dlg.language_row = row
    return g


def appearance_page(dlg) -> Adw.PreferencesPage:
    s = dlg.settings
    app = dlg.window.app
    page = Adw.PreferencesPage(title=_("Appearance"), icon_name="applications-graphics-symbolic")

    def restyle():
        app.apply_theme()
        dlg.window.refilter_pages()

    page.add(language_group(dlg))

    g = Adw.PreferencesGroup(title=_("Theme"), description=_("Themes recolor the app, like Chance's themes"))
    page.add(g)
    theme_row = _Combo(dlg, "theme", list(zip(THEME_KEYS, THEME_NAMES)), _("Color theme"))
    g.add(theme_row)
    scheme_row = _Combo(dlg, "color_scheme", SCHEMES, _("Light or dark"),
                        _("Only for the Adwaita theme; the others have their own"), on_change=restyle)
    g.add(scheme_row)

    custom = Adw.ExpanderRow(title=_("Custom theme"), subtitle=_("Pick the four colors, as in Chance"))
    g.add(custom)
    ct = dict(s["custom_theme"])
    color_rows = {}
    for key, label in (("background", _("Background")), ("bar", _("Bars")), ("text", _("Text")),
                       ("accent", _("Accent"))):
        row = Adw.ActionRow(title=label)
        btn = Gtk.ColorDialogButton(dialog=Gtk.ColorDialog(with_alpha=False), valign=Gtk.Align.CENTER)
        btn.set_rgba(_rgba(ct.get(key, "#888888")))
        row.add_suffix(btn)
        custom.add_row(row)
        color_rows[key] = btn
    dark_row = Adw.SwitchRow(title=_("Dark theme"), subtitle=_("Uses GNOME's dark icons and controls"),
                             active=bool(ct.get("dark")))
    custom.add_row(dark_row)

    def save_custom(*_):
        new = {k: _hex(b.get_rgba()) for k, b in color_rows.items()}
        new["dark"] = dark_row.get_active()
        s["custom_theme"] = new
        if s["theme"] == "custom":
            restyle()
    for b in color_rows.values():
        b.connect("notify::rgba", save_custom)
    dark_row.connect("notify::active", save_custom)

    def theme_changed(*_):
        is_system = s["theme"] == "system"
        scheme_row.set_sensitive(is_system)
        custom.set_expanded(s["theme"] == "custom")
        restyle()
    theme_row.connect("notify::selected", theme_changed)
    scheme_row.set_sensitive(s["theme"] == "system")

    g2 = Adw.PreferencesGroup(title=_("Sizes"))
    page.add(g2)
    scale = Adw.SpinRow.new_with_range(70, 160, 5)
    scale.set_title(_("Post text size (%)"))
    scale.set_value(s["text_scale"])

    def scale_changed(r, _p):
        s["text_scale"] = int(r.get_value())
        app.apply_theme()
    scale.connect("notify::value", scale_changed)
    g2.add(scale)
    g2.add(_Combo(dlg, "thumb_size", THUMB_SIZES, _("Thumbnails in posts"), on_change=dlg.window.refilter_pages))
    g2.add(_Combo(dlg, "card_width", CARD_SIZES, _("Catalog cards"), _("Applies to catalogs opened later")))

    g3 = Adw.PreferencesGroup(title=_("Posts"))
    page.add(g3)
    refresh = dlg.window.refilter_pages
    g3.add(_switch(dlg, "absolute_time", _("Show date and time"), _("Instead of “5 min ago”"), refresh))
    g3.add(_switch(dlg, "show_ids", _("Show poster IDs"), on_change=refresh))
    g3.add(_switch(dlg, "show_flags", _("Show flags"), on_change=refresh))
    g3.add(_switch(dlg, "hide_default_names", _("Hide the default name"),
                   _("Hides “Anonymous” and the like; names and tripcodes stay"), refresh))
    g3.add(_switch(dlg, "hide_spoilers", _("Hide spoiler images"), _("They stay blurred until opened"), refresh))

    # Chance's tree mode (lib/pages/settings/appearance.dart, "Thread layout")
    g4 = Adw.PreferencesGroup(title=_("Thread Layout"),
                              description=_("In a tree, each reply sits under the post it answers. Reddit and "
                                            "Hacker News always use a tree."))
    page.add(g4)
    # Two choices: a switch, not a drop-down (HIG Drop-Down Lists).
    tree_row = Adw.SwitchRow(title=_("Show new threads as trees"), subtitle=_("Change one thread from its menu"),
                             active=dlg.settings.data.get("thread_layout") == "tree")
    tree_row.connect("notify::active",
                     lambda r, _p: dlg.settings.__setitem__("thread_layout", "tree" if r.get_active() else "linear"))
    g4.add(tree_row)
    g4.add(_switch(dlg, "tree_hide_nested", _("Hide nested replies at first"),
                   _("Only the top-level posts show; open their replies with the arrow")))
    g4.add(_switch(dlg, "tree_collapsed_show_body", _("Collapsed posts show their text"), on_change=refresh))
    g4.add(_switch(dlg, "tree_replies_to_op_top_level", _("Replies to the OP at the top level"),
                   _("Otherwise they go under the OP"), refresh))
    g4.add(_switch(dlg, "tree_new_at_bottom", _("New replies at the bottom"),
                   _("Replies that arrive while you read stay below the tree until you refresh")))
    return page


def behaviour_groups(dlg, page: Adw.PreferencesPage) -> None:
    s = dlg.settings
    g = Adw.PreferencesGroup(title=_("Media"))
    page.add(g)
    g.add(_switch(dlg, "gallery_muted", _("Start videos muted")))
    g.add(_switch(dlg, "video_loop", _("Loop videos")))
    row = Adw.ActionRow(title=_("Save folder"), subtitle=s["download_dir"] or _("Always ask"))
    pick = Gtk.Button(icon_name="folder-open-symbolic", valign=Gtk.Align.CENTER, tooltip_text=_("Choose folder"))
    pick.add_css_class("flat")
    clear = Gtk.Button(icon_name="edit-clear-symbolic", valign=Gtk.Align.CENTER, tooltip_text=_("Always ask"),
                       visible=bool(s["download_dir"]))
    clear.add_css_class("flat")
    row.add_suffix(pick)
    row.add_suffix(clear)
    g.add(row)

    def set_dir(path):
        s["download_dir"] = path
        row.set_subtitle(path or _("Always ask"))
        clear.set_visible(bool(path))

    def choose(*_a):
        fd = Gtk.FileDialog(title=_("Folder for saving images and videos"))

        def done(d, res):
            try:
                f = d.select_folder_finish(res)
            except GLib.Error:
                return
            set_dir(f.get_path())
        fd.select_folder(dlg.window, None, done)
    pick.connect("clicked", choose)
    clear.connect("clicked", lambda *_: set_dir(""))

    g2 = Adw.PreferencesGroup(title=_("Posting"))
    page.add(g2)
    name = Adw.EntryRow(title=_("Default name in posts"), text=s["post_name"], show_apply_button=True)
    name.connect("apply", lambda r: s.__setitem__("post_name", r.get_text().strip()))
    g2.add(name)
    g2.add(_switch(dlg, "watch_on_post", _("Watch the threads I post in")))


def data_page(dlg) -> Adw.PreferencesPage:
    s = dlg.settings
    w = dlg.window
    page = Adw.PreferencesPage(title=_("Data"), icon_name="drive-harddisk-symbolic")

    g = Adw.PreferencesGroup(title=_("Image and video cache"))
    page.add(g)
    cache = Adw.ActionRow(title=_("Space used"), subtitle=_("Calculating…"))
    btn = Gtk.Button(label=_("Clear"), valign=Gtk.Align.CENTER)
    btn.add_css_class("destructive-action")
    cache.add_suffix(btn)
    g.add(cache)

    def show_size(n):
        cache.set_subtitle(_human(n))
    net.submit(net.media_cache_size, callback=show_size, error=lambda e: cache.set_subtitle("?"))

    def cleared(_r):
        show_size(0)
        dlg.add_toast(Adw.Toast(title=_("Cache cleared")))
    btn.connect("clicked", lambda *_: net.submit(net.clear_media_cache, callback=cleared,
                                                    error=lambda e: dlg.add_toast(Adw.Toast(title=str(e)))))

    g2 = Adw.PreferencesGroup(title=_("History"))
    page.add(g2)

    def prune():
        n = w.storage.prune_history(s["history_days"])
        if n:
            dlg.add_toast(Adw.Toast(title=ngettext("{n} old thread left the history", "{n} old threads left the history", n).format(n=n)))
    g2.add(_Combo(dlg, "history_days", HISTORY_DAYS, _("Keep history for"),
                  _("Saved and watched threads always stay"), on_change=prune))
    hist = Adw.ActionRow(title=_("Delete all history"), subtitle=_threads(w.storage.history_count()))
    hbtn = Gtk.Button(label=_("Delete"), valign=Gtk.Align.CENTER)
    hbtn.add_css_class("destructive-action")
    hist.add_suffix(hbtn)
    g2.add(hist)

    def clear(*_a):
        keys = w.storage.clear_history()
        hist.set_subtitle(_threads(0))
        if not keys:
            return
        toast = Adw.Toast(title=_("History deleted"), button_label=_("Undo"), timeout=6)

        def undo(*_):
            w.storage.restore_history(keys)
            hist.set_subtitle(_threads(w.storage.history_count()))
        toast.connect("button-clicked", undo)
        dlg.add_toast(toast)
    hbtn.connect("clicked", clear)

    g3 = Adw.PreferencesGroup(title=_("Settings backup"),
                              description=_("Sites, favorite boards, filters and preferences in a JSON file. "
                                            "It does not include history, cookies or passwords."))
    page.add(g3)
    exp = Adw.ActionRow(title=_("Export"), activatable=True)
    exp.add_suffix(Gtk.Image(icon_name="document-save-symbolic"))
    imp = Adw.ActionRow(title=_("Import"), activatable=True)
    imp.add_suffix(Gtk.Image(icon_name="document-open-symbolic"))
    g3.add(exp)
    g3.add(imp)

    def json_filter():
        f = Gtk.FileFilter(name=_("Bright backup (JSON)"))
        f.add_pattern("*.json")
        store = Gio.ListStore.new(Gtk.FileFilter)
        store.append(f)
        return store

    def do_export(*_a):
        fd = Gtk.FileDialog(title=_("Export Settings"), initial_name="bright-backup.json",
                            filters=json_filter())

        def done(d, res):
            try:
                f = d.save_finish(res)
            except GLib.Error:
                return
            Path(f.get_path()).write_text(export_backup(s), encoding="utf-8")
            dlg.add_toast(Adw.Toast(title=_("Settings exported")))
        fd.save(w, None, done)

    def do_import(*_a):
        fd = Gtk.FileDialog(title=_("Import Settings"), filters=json_filter())

        def done(d, res):
            try:
                f = d.open_finish(res)
            except GLib.Error:
                return
            try:
                n = import_backup(s, Path(f.get_path()).read_text(encoding="utf-8"))
            except (OSError, ValueError) as e:
                dlg.add_toast(Adw.Toast(title=_("Could not import: {error}").format(error=e)))
                return
            w.app.apply_theme()
            w.reload_sites()
            w.refilter_pages()
            dlg.add_toast(Adw.Toast(title=ngettext("{n} setting imported", "{n} settings imported", n).format(n=n)))
        fd.open(w, None, done)
    exp.connect("activated", do_export)
    imp.connect("activated", do_import)

    g4 = Adw.PreferencesGroup(title=_("Where the files are"))
    page.add(g4)
    from ..settings import config_dir
    from ..storage import data_dir
    for title, path in ((_("Settings"), config_dir()), (_("History, saved items and drafts"), data_dir()),
                        (_("Cache"), net.cache_dir())):
        r = Adw.ActionRow(title=title, subtitle=str(path), subtitle_selectable=True)
        o = Gtk.Button(icon_name="folder-open-symbolic", valign=Gtk.Align.CENTER, tooltip_text=_("Open folder"))
        o.add_css_class("flat")
        o.connect("clicked", lambda _b, p=path: Gtk.FileLauncher.new(Gio.File.new_for_path(str(p)))
                  .launch(w, None, None, None))
        r.add_suffix(o)
        g4.add(r)
    return page
