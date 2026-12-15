# SPDX-License-Identifier: GPL-3.0-or-later
"""Board catalog (lib/pages/board.dart): grid of thread cards."""
from __future__ import annotations

from html import escape

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GLib, Gtk, Pango  # noqa: E402

from .. import net  # noqa: E402
from ..spans import plain_text  # noqa: E402
from ..util import relative_time  # noqa: E402
from . import images  # noqa: E402
from .thread import Boxed  # noqa: E402

SORTS = {
    "bump": "Ordem de bump",
    "replies": "Mais respostas",
    "images": "Mais imagens",
    "newest": "Mais novas",
    "oldest": "Mais antigas",
}


class ThreadCard(Gtk.Box):
    def __init__(self):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.add_css_class("card")
        self.add_css_class("chance-card")
        self.set_overflow(Gtk.Overflow.HIDDEN)
        self.set_size_request(190, -1)
        self.overlay = Gtk.Overlay()
        self.pic = Gtk.Picture(content_fit=Gtk.ContentFit.COVER, can_shrink=True, height_request=150)
        self.pic.add_css_class("chance-card-pic")
        self.overlay.set_child(self.pic)
        self.badges = Gtk.Label(halign=Gtk.Align.START, valign=Gtk.Align.START, margin_start=6, margin_top=6)
        self.badges.add_css_class("chance-badge")
        self.overlay.add_overlay(self.badges)
        self.append(self.overlay)
        inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, margin_start=8, margin_end=8,
                        margin_bottom=8)
        self.title = Gtk.Label(xalign=0, wrap=True, wrap_mode=Pango.WrapMode.WORD_CHAR, lines=2,
                               ellipsize=Pango.EllipsizeMode.END)
        self.title.add_css_class("heading")
        self.text = Gtk.Label(xalign=0, yalign=0, wrap=True, wrap_mode=Pango.WrapMode.WORD_CHAR, lines=5,
                              ellipsize=Pango.EllipsizeMode.END, vexpand=True)
        self.text.add_css_class("caption")
        self.meta = Gtk.Label(xalign=0)
        self.meta.add_css_class("caption")
        self.meta.add_css_class("dim-label")
        inner.append(self.title)
        inner.append(self.text)
        inner.append(self.meta)
        self.append(inner)

    def bind(self, site, thread):
        op = thread.op
        a = thread.attachments[0] if thread.attachments else None
        self.pic.set_visible(a is not None)
        if a is not None:
            images.set_picture(self.pic, a.thumbnail_url)
        self.title.set_visible(bool(thread.title))
        self.title.set_label(thread.title or "")
        txt = plain_text(site.spans(op)).strip()
        self.text.set_label(txt)
        self.text.set_visible(bool(txt))
        b = []
        if thread.is_sticky:
            b.append("📌")
        if thread.is_locked:
            b.append("🔒")
        self.badges.set_label(" ".join(b))
        self.badges.set_visible(bool(b))
        page = f" · pág. {thread.current_page}" if thread.current_page else ""
        self.meta.set_markup(f"<b>{thread.reply_count}</b> R · <b>{thread.image_count}</b> I{page} · "
                             f"{escape(relative_time(thread.time))}")


class CatalogPage(Adw.NavigationPage):
    def __init__(self, window, site, board: str):
        super().__init__(title=site.format_board(board), tag=f"catalog-{site.key}-{board}")
        self.window = window
        self.site = site
        self.board = board
        self.threads = []
        self.sort = window.settings["catalog_sort"]

        tv = Adw.ToolbarView()
        header = Adw.HeaderBar()
        self.title_widget = Adw.WindowTitle(title=site.format_board(board), subtitle=site.name)
        b = window.boards_by_name.get(board)
        if b is not None and b.title:
            self.title_widget.set_subtitle(f"{b.title} · {site.name}")
        header.set_title_widget(self.title_widget)

        self.search_btn = Gtk.ToggleButton(icon_name="system-search-symbolic", tooltip_text="Buscar (Ctrl+F)")
        header.pack_end(self.search_btn)
        refresh = Gtk.Button(icon_name="view-refresh-symbolic", tooltip_text="Atualizar (F5)")
        refresh.connect("clicked", lambda *_: self.reload())
        header.pack_end(refresh)

        sort_menu = Gio.Menu()
        for key, label in SORTS.items():
            sort_menu.append(label, f"catalog.sort::{key}")
        header.pack_end(Gtk.MenuButton(icon_name="view-sort-descending-symbolic", menu_model=sort_menu,
                                       tooltip_text="Ordenar"))
        group = Gio.SimpleActionGroup()
        sort_act = Gio.SimpleAction.new_stateful("sort", GLib.VariantType.new("s"), GLib.Variant("s", self.sort))
        sort_act.connect("activate", self._on_sort)
        group.add_action(sort_act)
        reload_act = Gio.SimpleAction.new("reload", None)
        reload_act.connect("activate", lambda *_: self.reload())
        group.add_action(reload_act)
        search_act = Gio.SimpleAction.new("search", None)
        search_act.connect("activate", lambda *_: self.search_btn.set_active(True))
        group.add_action(search_act)
        self.insert_action_group("catalog", group)
        sc = Gtk.ShortcutController()
        for trig, act in (("F5", "catalog.reload"), ("<Control>r", "catalog.reload"),
                          ("<Control>f", "catalog.search")):
            sc.add_shortcut(Gtk.Shortcut.new(Gtk.ShortcutTrigger.parse_string(trig),
                                             Gtk.NamedAction.new(act)))
        self.add_controller(sc)
        tv.add_top_bar(header)

        self.search_bar = Gtk.SearchBar()
        self.search_entry = Gtk.SearchEntry(placeholder_text="Buscar no catálogo", hexpand=True)
        clamp = Adw.Clamp(maximum_size=500, child=self.search_entry)
        self.search_bar.set_child(clamp)
        self.search_bar.connect_entry(self.search_entry)
        self.search_btn.bind_property("active", self.search_bar, "search-mode-enabled",
                                      gi.repository.GObject.BindingFlags.BIDIRECTIONAL)
        self.search_entry.connect("search-changed", lambda *_: self._refilter())
        tv.add_top_bar(self.search_bar)

        self.stack = Gtk.Stack()
        self.stack.add_named(Gtk.Spinner(spinning=True, halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER,
                                         width_request=32, height_request=32), "loading")
        self.error = Adw.StatusPage(icon_name="dialog-error-symbolic", title="Não foi possível abrir o catálogo")
        retry = Gtk.Button(label="Tentar de novo", halign=Gtk.Align.CENTER)
        retry.add_css_class("pill")
        retry.add_css_class("suggested-action")
        retry.connect("clicked", lambda *_: self.reload())
        self.error.set_child(retry)
        self.stack.add_named(self.error, "error")
        self.stack.add_named(Adw.StatusPage(icon_name="system-search-symbolic", title="Nenhuma thread encontrada"),
                             "empty")

        self.store = Gio.ListStore(item_type=Boxed)
        factory = Gtk.SignalListItemFactory()
        factory.connect("setup", lambda _f, item: item.set_child(ThreadCard()))
        factory.connect("bind", lambda _f, item: item.get_child().bind(self.site, item.get_item().value))
        self.grid = Gtk.GridView(model=Gtk.NoSelection(model=self.store), factory=factory,
                                 max_columns=12, min_columns=1, single_click_activate=True)
        self.grid.add_css_class("chance-catalog")
        self.grid.connect("activate", self._on_activate)
        sw = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        sw.set_child(self.grid)
        self.stack.add_named(sw, "grid")
        tv.set_content(self.stack)
        self.set_child(tv)
        self.reload()

    def reload(self):
        if not self.threads:
            self.stack.set_visible_child_name("loading")
        net.submit(self.site.get_catalog, self.board, callback=self._loaded, error=self._failed)

    def _loaded(self, threads):
        self.threads = threads
        self._refilter()

    def _failed(self, exc):
        self.error.set_description(str(exc))
        if not self.threads:
            self.stack.set_visible_child_name("error")
        else:
            self.window.toast(f"Erro ao atualizar: {exc}")

    def _on_sort(self, act, value):
        act.set_state(value)
        self.sort = value.get_string()
        self.window.settings["catalog_sort"] = self.sort
        self._refilter()

    def _refilter(self):
        q = self.search_entry.get_text().strip().lower()
        items = list(self.threads)
        if q:
            items = [t for t in items if q in (t.title or "").lower()
                     or q in plain_text(self.site.spans(t.op)).lower()]
        key = {
            "replies": lambda t: -t.reply_count,
            "images": lambda t: -t.image_count,
            "newest": lambda t: -t.id,
            "oldest": lambda t: t.id,
        }.get(self.sort)
        if key is not None:
            items.sort(key=key)
        # stickies first, as on the sites
        items.sort(key=lambda t: not t.is_sticky)
        self.store.splice(0, self.store.get_n_items(), [Boxed(t) for t in items])
        self.stack.set_visible_child_name("grid" if items else "empty")

    def _on_activate(self, _grid, pos):
        t = self.store.get_item(pos).value
        self.window.open_thread(self.site, self.board, t.id, preview=t)
