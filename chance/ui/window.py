# SPDX-License-Identifier: GPL-3.0-or-later
"""Main window: board sidebar + navigation stack of catalog/thread pages."""
from __future__ import annotations

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GLib, Gtk  # noqa: E402

from .. import net  # noqa: E402
from ..sites import UnsupportedSite, make_site  # noqa: E402
from .catalog import CatalogPage  # noqa: E402
from .thread import ThreadPage  # noqa: E402
from .viewer import MediaViewer  # noqa: E402


class BoardRow(Adw.ActionRow):
    def __init__(self, window, board, favorite: bool):
        super().__init__(title=f"/{board.name}/", subtitle=board.title, activatable=True)
        self.board = board
        self.set_title_lines(1)
        self.set_subtitle_lines(1)
        if not board.is_worksafe:
            tag = Gtk.Label(label="18+", valign=Gtk.Align.CENTER)
            tag.add_css_class("chance-nsfw")
            self.add_suffix(tag)
        self.star = Gtk.ToggleButton(icon_name="starred-symbolic" if favorite else "non-starred-symbolic",
                                     active=favorite, valign=Gtk.Align.CENTER,
                                     tooltip_text="Favoritar board")
        self.star.add_css_class("flat")
        self.star.connect("toggled", lambda b: window.toggle_favorite(board.name))
        self.add_suffix(self.star)


class ChanceWindow(Adw.ApplicationWindow):
    def __init__(self, app, settings):
        super().__init__(application=app, title="Chance", default_width=1200, default_height=800,
                         width_request=360, height_request=400)
        self.settings = settings
        self.site = None
        self.boards = []
        self.boards_by_name = {}

        self.toasts = Adw.ToastOverlay()
        self.split = Adw.NavigationSplitView(min_sidebar_width=240, max_sidebar_width=320)
        self.toasts.set_child(self.split)
        self.set_content(self.toasts)

        bp = Adw.Breakpoint.new(Adw.BreakpointCondition.parse("max-width: 720sp"))
        bp.add_setter(self.split, "collapsed", True)
        self.add_breakpoint(bp)

        # --- sidebar ------------------------------------------------------
        side_tv = Adw.ToolbarView()
        side_header = Adw.HeaderBar()
        self.site_model = Gtk.StringList()
        self.site_dd = Gtk.DropDown(model=self.site_model, tooltip_text="Trocar de site")
        self.site_dd.add_css_class("flat")
        self._site_dd_handler = self.site_dd.connect("notify::selected", self._on_site_selected)
        side_header.set_title_widget(self.site_dd)
        menu = Gio.Menu()
        menu.append("Gerenciar sites", "app.preferences")
        menu.append("Atalhos de teclado", "win.show-help-overlay")
        menu.append("Sobre o Chance", "app.about")
        side_header.pack_end(Gtk.MenuButton(icon_name="open-menu-symbolic", menu_model=menu,
                                            primary=True, tooltip_text="Menu principal"))
        side_tv.add_top_bar(side_header)

        side_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.board_search = Gtk.SearchEntry(placeholder_text="Filtrar boards", margin_start=8, margin_end=8,
                                            margin_top=4, margin_bottom=8)
        self.board_search.connect("search-changed", lambda *_: self.board_list.invalidate_filter())
        side_box.append(self.board_search)
        self.board_list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.SINGLE)
        self.board_list.add_css_class("navigation-sidebar")
        self.board_list.set_filter_func(self._filter_board)
        self.board_list.set_header_func(self._board_header)
        self.board_list.connect("row-activated", self._on_board_activated)
        self.side_stack = Gtk.Stack()
        sw = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True)
        sw.set_child(self.board_list)
        self.side_stack.add_named(sw, "list")
        self.side_stack.add_named(Gtk.Spinner(spinning=True, halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER,
                                              width_request=24, height_request=24), "loading")
        self.side_error = Adw.StatusPage(icon_name="network-error-symbolic", title="Sem boards")
        self.side_error.add_css_class("compact")
        retry = Gtk.Button(label="Tentar de novo", halign=Gtk.Align.CENTER)
        retry.add_css_class("pill")
        retry.connect("clicked", lambda *_: self.load_boards())
        self.side_error.set_child(retry)
        self.side_stack.add_named(self.side_error, "error")
        side_box.append(self.side_stack)
        side_tv.set_content(side_box)
        self.split.set_sidebar(Adw.NavigationPage(title="Boards", child=side_tv))

        # --- content ------------------------------------------------------
        self.nav = Adw.NavigationView()
        empty_tv = Adw.ToolbarView()
        empty_tv.add_top_bar(Adw.HeaderBar(show_title=False))
        empty_tv.set_content(Adw.StatusPage(icon_name="io.github.goliv04053.Chance",
                                            title="Chance",
                                            description="Escolha um board na barra lateral."))
        self.nav.add(Adw.NavigationPage(title="Chance", tag="empty", child=empty_tv))
        self.split.set_content(Adw.NavigationPage(title="Chance", child=self.nav))

        self.reload_sites()

    # --- sites -------------------------------------------------------------
    def reload_sites(self):
        keys = self.settings["site_order"]
        self._site_keys = list(keys)
        with self.site_dd.handler_block(self._site_dd_handler):
            self.site_model.splice(0, self.site_model.get_n_items(),
                                   [self.settings["sites"][k].get("name", k) for k in keys])
            cur = self.settings["current_site"]
            idx = keys.index(cur) if cur in keys else 0
            self.site_dd.set_selected(idx)
        if keys:
            self.select_site(keys[idx])

    def _on_site_selected(self, dd, _pspec):
        i = dd.get_selected()
        if 0 <= i < len(self._site_keys):
            self.select_site(self._site_keys[i])

    def select_site(self, key):
        try:
            site = make_site(key, self.settings["sites"][key])
        except (UnsupportedSite, KeyError) as e:
            self.toast(str(e))
            return
        if self.site is not None and self.site.key == key and self.boards:
            return
        self.site = site
        self.settings["current_site"] = key
        self.boards = []
        self.boards_by_name = {}
        self.load_boards()

    def load_boards(self):
        site = self.site
        self.side_stack.set_visible_child_name("loading")

        def ok(boards):
            if site is not self.site:
                return
            self.boards = boards
            self.boards_by_name = {b.name: b for b in boards}
            self._fill_boards()
            last = self.settings["current_board"].get(site.key)
            if last and last in self.boards_by_name:
                self.open_board(last)

        def fail(exc):
            if site is not self.site:
                return
            self.side_error.set_description(str(exc))
            self.side_stack.set_visible_child_name("error")

        net.submit(site.get_boards, callback=ok, error=fail)

    def _fill_boards(self):
        self.board_list.remove_all()
        favs = self.settings.favorites(self.site.key)
        fav_boards = [self.boards_by_name[f] for f in favs if f in self.boards_by_name]
        for b in fav_boards:
            row = BoardRow(self, b, True)
            row._section = "fav"
            self.board_list.append(row)
        for b in self.boards:
            if b.name in favs:
                continue
            if not b.is_worksafe and not self.settings["show_nsfw_boards"]:
                continue
            row = BoardRow(self, b, False)
            row._section = "all"
            self.board_list.append(row)
        self.side_stack.set_visible_child_name("list")

    def _filter_board(self, row):
        q = self.board_search.get_text().strip().lower().strip("/")
        if not q:
            return True
        return q in row.board.name.lower() or q in (row.board.title or "").lower()

    def _board_header(self, row, before):
        sec = getattr(row, "_section", "all")
        if before is None or getattr(before, "_section", "all") != sec:
            if sec == "fav":
                lbl = Gtk.Label(label="Favoritos", xalign=0, margin_start=12, margin_top=6, margin_bottom=2)
            elif before is not None:
                lbl = Gtk.Label(label="Todos os boards", xalign=0, margin_start=12, margin_top=12, margin_bottom=2)
            else:
                row.set_header(None)
                return
            lbl.add_css_class("heading")
            lbl.add_css_class("dim-label")
            row.set_header(lbl)
        else:
            row.set_header(None)

    def _on_board_activated(self, _lb, row):
        self.open_board(row.board.name)
        self.split.set_show_content(True)

    def toggle_favorite(self, board):
        self.settings.toggle_favorite(self.site.key, board)
        GLib.idle_add(lambda: (self._fill_boards(), False)[1])

    # --- navigation --------------------------------------------------------
    def open_board(self, board):
        self.settings["current_board"][self.site.key] = board
        self.settings.save()
        page = CatalogPage(self, self.site, board)
        self.nav.replace([page])
        row = self.board_list.get_first_child()
        while row is not None:
            if isinstance(row, BoardRow) and row.board.name == board:
                self.board_list.select_row(row)
                break
            row = row.get_next_sibling()

    def open_thread(self, site, board, thread_id, post_id=None, preview=None):
        tag = f"thread-{site.key}-{board}-{thread_id}"
        existing = self.nav.find_page(tag)
        if existing is not None:
            self.nav.pop_to_page(existing)
            return
        self.nav.push(ThreadPage(self, site, board, thread_id, highlight=post_id, preview=preview))
        self.split.set_show_content(True)

    def open_attachment(self, attachment, thread=None, page=None, grid=False):
        items = [attachment] if attachment is not None else []
        owner = {}
        if thread is not None:
            items = []
            for p in thread.posts:
                for a in p.attachments:
                    items.append(a)
                    owner[id(a)] = p.id
            if attachment is not None and attachment not in items:
                items = [attachment]
        if not items:
            self.toast("Esta thread não tem mídia")
            return

        def goto(a):
            if page is not None and id(a) in owner:
                page.scroll_to_post(owner[id(a)])

        index = items.index(attachment) if attachment is not None else 0
        viewer = MediaViewer(self, items, index, on_goto_post=goto if page is not None else None)
        if grid:
            viewer.grid_btn.set_active(True)
        viewer.present()

    def on_thread_seen(self, site, thread):
        """Hook for history / watcher (phase 3)."""

    def toast(self, text):
        self.toasts.add_toast(Adw.Toast(title=GLib.markup_escape_text(text), timeout=3))
