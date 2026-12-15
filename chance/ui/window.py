# SPDX-License-Identifier: GPL-3.0-or-later
"""Main window: sidebar (boards, watched, saved, history) + tabs, each tab a
navigation stack of catalog/thread pages (lib/pages/tabs.dart)."""
from __future__ import annotations

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GLib, Gtk  # noqa: E402

from .. import filters, net  # noqa: E402
from ..models import AttachmentType  # noqa: E402
from ..sites import UnsupportedSite, make_site  # noqa: E402
from .catalog import CatalogPage  # noqa: E402
from .lists import HistoryList, SavedList, WatchedList  # noqa: E402
from .thread import ThreadPage  # noqa: E402
from .viewer import MediaViewer  # noqa: E402


class BoardRow(Adw.ActionRow):
    def __init__(self, window, board, favorite: bool):
        title = window.site.format_board(board.name) if window.site else f"/{board.name}/"
        super().__init__(title=GLib.markup_escape_text(title),
                         subtitle=GLib.markup_escape_text(board.title if board.title != title else ""),
                         activatable=True)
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


def _empty_page():
    tv = Adw.ToolbarView()
    tv.add_top_bar(Adw.HeaderBar(show_title=False))
    tv.set_content(Adw.StatusPage(icon_name="io.github.goliv04053.Chance", title="Chance",
                                  description="Escolha um board na barra lateral."))
    return Adw.NavigationPage(title="Nova aba", tag="empty", child=tv)


class ChanceWindow(Adw.ApplicationWindow):
    def __init__(self, app, settings, storage):
        super().__init__(application=app, title="Chance", default_width=1200, default_height=800,
                         width_request=360, height_request=400)
        self.app = app
        self.settings = settings
        self.storage = storage
        self.site = None
        self.boards = []
        self.boards_by_name = {}
        self._site_keys = []
        self._sites_cache = {}
        self._restoring = False
        self.reload_filters()

        self.toasts = Adw.ToastOverlay()
        self.split = Adw.NavigationSplitView(min_sidebar_width=250, max_sidebar_width=330)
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
        sec = Gio.Menu()
        sec.append("Nova aba", "win.new-tab")
        menu.append_section(None, sec)
        sec = Gio.Menu()
        sec.append("Preferências", "app.preferences")
        sec.append("Atalhos de teclado", "app.shortcuts")
        sec.append("Sobre o Chance", "app.about")
        menu.append_section(None, sec)
        side_header.pack_end(Gtk.MenuButton(icon_name="open-menu-symbolic", menu_model=menu,
                                            primary=True, tooltip_text="Menu principal"))
        side_tv.add_top_bar(side_header)

        self.side_views = Adw.ViewStack()
        self.side_views.add_titled_with_icon(self._make_board_panel(), "boards", "Boards", "view-list-symbolic")
        self.watched_list = WatchedList(self)
        self.watched_page = self.side_views.add_titled_with_icon(self.watched_list, "watched", "Vigiadas",
                                                                 "alarm-symbolic")
        self.saved_list = SavedList(self)
        self.side_views.add_titled_with_icon(self.saved_list, "saved", "Salvos", "starred-symbolic")
        self.history_list = HistoryList(self)
        self.side_views.add_titled_with_icon(self.history_list, "history", "Histórico",
                                             "document-open-recent-symbolic")
        side_tv.set_content(self.side_views)
        switcher = Adw.ViewSwitcherBar(stack=self.side_views, reveal=True)
        side_tv.add_bottom_bar(switcher)
        self.split.set_sidebar(Adw.NavigationPage(title="Chance", child=side_tv))

        # --- content: tabs -----------------------------------------------
        self.tab_view = Adw.TabView()
        self.tab_view.connect("notify::selected-page", lambda *_: self._on_tab_switched())
        self.tab_view.connect("page-detached", lambda *_: self.save_tabs())
        self.tab_view.connect("close-page", self._on_close_page)
        tab_bar = Adw.TabBar(view=self.tab_view, autohide=True)
        new_tab = Gtk.Button(icon_name="tab-new-symbolic", tooltip_text="Nova aba (Ctrl+T)")
        new_tab.add_css_class("flat")
        new_tab.connect("clicked", lambda *_: self.new_tab())
        tab_bar.set_end_action_widget(new_tab)
        content_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        content_box.append(tab_bar)
        self.tab_view.set_vexpand(True)
        content_box.append(self.tab_view)
        self.split.set_content(Adw.NavigationPage(title="Chance", child=content_box))

        for name, cb, accel in (
            ("new-tab", lambda *_: self.new_tab(), "<Control>t"),
            ("close-tab", lambda *_: self._close_current_tab(), "<Control>w"),
            ("next-tab", lambda *_: self._cycle_tab(1), "<Control>Page_Down"),
            ("prev-tab", lambda *_: self._cycle_tab(-1), "<Control>Page_Up"),
            ("show-boards", lambda *_: self.show_side("boards"), "<Alt>1"),
            ("show-watched", lambda *_: self.show_side("watched"), "<Alt>2"),
            ("show-saved", lambda *_: self.show_side("saved"), "<Alt>3"),
            ("show-history", lambda *_: self.show_side("history"), "<Alt>4"),
        ):
            act = Gio.SimpleAction.new(name, None)
            act.connect("activate", cb)
            self.add_action(act)
            app.set_accels_for_action(f"win.{name}", [accel])

        storage.connect(self._on_storage_changed)
        self._refresh_lists("all")
        self.reload_sites(open_last_board=False)
        self.restore_tabs()

    # --- sidebar: boards ------------------------------------------------------
    def _make_board_panel(self):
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
        return side_box

    def show_side(self, name):
        self.side_views.set_visible_child_name(name)
        self.split.set_show_content(False)

    # --- sites ----------------------------------------------------------------
    def site_for(self, key):
        """A Site object for a configured site key (cached)."""
        data = self.settings["sites"].get(key)
        if data is None:
            return None
        cached = self._sites_cache.get(key)
        if cached is not None and cached.data == data:
            return cached
        try:
            site = make_site(key, data)
        except UnsupportedSite:
            return None
        self._sites_cache[key] = site
        return site

    def reload_sites(self, open_last_board=True):
        keys = self.settings["site_order"]
        self._site_keys = list(keys)
        with self.site_dd.handler_block(self._site_dd_handler):
            self.site_model.splice(0, self.site_model.get_n_items(),
                                   [self.settings["sites"][k].get("name", k) for k in keys])
            cur = self.settings["current_site"]
            idx = keys.index(cur) if cur in keys else 0
            self.site_dd.set_selected(idx)
        if keys:
            self.select_site(keys[idx], open_last_board=open_last_board)

    def _on_site_selected(self, dd, _pspec):
        i = dd.get_selected()
        if 0 <= i < len(self._site_keys):
            self.select_site(self._site_keys[i])

    def select_site(self, key, open_last_board=True):
        site = self.site_for(key)
        if site is None:
            self.toast(f"Site não suportado: {key}")
            return
        if self.site is not None and self.site.key == key and self.boards:
            return
        self.site = site
        self.settings["current_site"] = key
        self.boards = []
        self.boards_by_name = {}
        self.load_boards(open_last_board)

    def load_boards(self, open_last_board=True):
        site = self.site
        self.side_stack.set_visible_child_name("loading")

        def ok(boards):
            if site is not self.site:
                return
            self.boards = boards
            self.boards_by_name = {b.name: b for b in boards}
            self._fill_boards()
            last = self.settings["current_board"].get(site.key)
            if open_last_board and last and last in self.boards_by_name:
                self.open_board(last)
            else:
                vis = self.nav.get_visible_page()
                if getattr(vis, "site", None) is not None and vis.site.key == site.key:
                    self._select_board_row(vis.board)

        def fail(exc):
            if site is self.site and self.handle_gateway(exc, lambda: self.load_boards(open_last_board), site.name):
                return
            if site is not self.site:
                return
            self.side_error.set_description(str(exc))
            self.side_stack.set_visible_child_name("error")

        net.submit(site.get_boards, callback=ok, error=fail)

    def _fill_boards(self):
        self.board_list.remove_all()
        favs = self.settings.favorites(self.site.key)
        for f in favs:
            b = self.boards_by_name.get(f)
            if b is not None:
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

    def _select_board_row(self, board):
        row = self.board_list.get_first_child()
        while row is not None:
            if isinstance(row, BoardRow) and row.board.name == board:
                self.board_list.select_row(row)
                return
            row = row.get_next_sibling()
        self.board_list.unselect_all()

    # --- filters ----------------------------------------------------------------
    def reload_filters(self):
        self.filters, self.filter_errors = filters.parse(self.settings.data.get("filters", ""))

    def refilter_pages(self):
        self.reload_filters()
        for i in range(self.tab_view.get_n_pages()):
            nav = self.tab_view.get_nth_page(i).get_child()
            page = nav.get_visible_page()
            while page is not None:
                if hasattr(page, "apply_filters"):
                    page.apply_filters()
                page = nav.get_previous_page(page)

    def add_filter(self, line):
        text = self.settings.data.get("filters", "").rstrip("\n")
        self.settings["filters"] = (text + "\n" if text else "") + line + "\n"
        self.refilter_pages()
        if self.filter_errors:
            self.toast(self.filter_errors[-1])
        else:
            self.toast("Filtro adicionado (veja em Preferências > Filtros)")

    # --- tabs -------------------------------------------------------------------
    @property
    def nav(self) -> Adw.NavigationView:
        page = self.tab_view.get_selected_page()
        if page is None:
            page = self.new_tab()
        return page.get_child()

    def new_tab(self, select=True) -> Adw.TabPage:
        nav = Adw.NavigationView()
        nav.add(_empty_page())
        nav.connect("notify::visible-page", self._on_nav_changed)
        page = self.tab_view.append(nav)
        page.set_title("Nova aba")
        if select:
            self.tab_view.set_selected_page(page)
        return page

    def _on_nav_changed(self, nav, _pspec):
        tab = self.tab_view.get_page(nav)
        vis = nav.get_visible_page()
        if tab is not None and vis is not None:
            tab.set_title(vis.get_title() or "Chance")
            tab.set_tooltip(vis.get_title() or "")
        if tab is not None and tab is self.tab_view.get_selected_page():
            self._sync_sidebar_with(vis)
        self.save_tabs()

    def _on_tab_switched(self):
        tab = self.tab_view.get_selected_page()
        if tab is not None:
            self._sync_sidebar_with(tab.get_child().get_visible_page())
        self.save_tabs()

    def _sync_sidebar_with(self, page):
        site = getattr(page, "site", None)
        board = getattr(page, "board", None)
        if site is None:
            self.board_list.unselect_all()
            return
        if self.site is None or site.key != self.site.key:
            if site.key in self._site_keys:
                with self.site_dd.handler_block(self._site_dd_handler):
                    self.site_dd.set_selected(self._site_keys.index(site.key))
                self.site = site
                self.settings["current_site"] = site.key
                self.boards = []
                self.load_boards(open_last_board=False)
            return
        self._select_board_row(board)

    def _on_close_page(self, view, page):
        view.close_page_finish(page, True)
        if view.get_n_pages() == 0:
            GLib.idle_add(lambda: (self.new_tab(), False)[1])
        return True

    def _close_current_tab(self):
        page = self.tab_view.get_selected_page()
        if page is not None:
            self.tab_view.close_page(page)

    def _cycle_tab(self, d):
        n = self.tab_view.get_n_pages()
        if n > 1:
            i = self.tab_view.get_page_position(self.tab_view.get_selected_page())
            self.tab_view.set_selected_page(self.tab_view.get_nth_page((i + d) % n))

    def save_tabs(self):
        if self._restoring:
            return
        tabs = []
        for i in range(self.tab_view.get_n_pages()):
            nav = self.tab_view.get_nth_page(i).get_child()
            vis = nav.get_visible_page()
            entry = {}
            if isinstance(vis, CatalogPage):
                entry = {"site": vis.site.key, "board": vis.board}
            elif isinstance(vis, ThreadPage):
                prev = nav.get_previous_page(vis)
                entry = {"site": vis.site.key, "board": vis.board, "thread": vis.thread_id,
                         "has_catalog": isinstance(prev, CatalogPage) and prev.board == vis.board}
            tabs.append(entry)
        sel = self.tab_view.get_selected_page()
        self.storage.set_value("tabs", {"tabs": tabs,
                                        "selected": self.tab_view.get_page_position(sel) if sel else 0})

    def restore_tabs(self):
        saved = self.storage.get_value("tabs") or {}
        tabs = saved.get("tabs") or [{}]
        self._restoring = True
        try:
            for entry in tabs:
                tab = self.new_tab(select=True)
                site = self.site_for(entry["site"]) if entry.get("site") else None
                if site is None:
                    continue
                pages = []
                if entry.get("board") and (entry.get("thread") is None or entry.get("has_catalog")):
                    pages.append(CatalogPage(self, site, entry["board"]))
                if entry.get("thread"):
                    st = self.storage.get(site.key, entry["board"], entry["thread"])
                    pages.append(ThreadPage(self, site, entry["board"], entry["thread"],
                                            preview=st.snapshot if st else None))
                if pages:
                    tab.get_child().replace(pages)
            n = self.tab_view.get_n_pages()
            if n:
                self.tab_view.set_selected_page(self.tab_view.get_nth_page(min(saved.get("selected", 0), n - 1)))
        finally:
            self._restoring = False
        self._on_tab_switched()

    # --- navigation -------------------------------------------------------------
    def handle_gateway(self, exc, retry, site_name="") -> bool:
        """If exc is a browser check, open it in the in-app browser and retry
        afterwards. Returns True when it took care of the error."""
        if not isinstance(exc, net.GatewayRequired):
            return False
        from . import webpost
        if not webpost.available():
            Gtk.UriLauncher.new(exc.page).launch(self, None, None, None)
            self.toast("O site pede verificação no navegador; instale o webkitgtk6.0 para fazer isso no app")
            return False
        if getattr(self, "_gateway_open", False):
            return True
        self._gateway_open = True

        def done():
            self._gateway_open = False
            retry()
        win = webpost.GatewayWindow(self, exc.page, site_name, done)
        win.connect("close-request", lambda *_: setattr(self, "_gateway_open", False) or False)
        win.present()
        return True

    def open_board(self, board, site=None, new_tab=False):
        site = site or self.site
        self.settings["current_board"][site.key] = board
        self.settings.save()
        tab = self.new_tab() if new_tab else None
        page = CatalogPage(self, site, board)
        (tab.get_child() if tab else self.nav).replace([page])
        self._select_board_row(board)

    def open_thread(self, site, board, thread_id, post_id=None, preview=None, new_tab=False):
        if new_tab:
            tab = self.new_tab()
            tab.get_child().replace([ThreadPage(self, site, board, thread_id, highlight=post_id,
                                                preview=preview)])
            self.split.set_show_content(True)
            return
        nav = self.nav
        tag = f"thread-{site.key}-{board}-{thread_id}"
        existing = nav.find_page(tag)
        if existing is not None:
            nav.pop_to_page(existing)
            if post_id:
                existing.scroll_to_post(post_id)
        else:
            page = ThreadPage(self, site, board, thread_id, highlight=post_id, preview=preview)
            if isinstance(nav.get_visible_page(), (CatalogPage, ThreadPage)):
                nav.push(page)
            else:
                nav.replace([page])
        self.split.set_show_content(True)

    def open_thread_by_key(self, site_key, board, thread_id, post_id=None, new_tab=False):
        site = self.site_for(site_key)
        if site is None:
            self.toast("Esse site não está mais configurado")
            return
        st = self.storage.get(site_key, board, thread_id)
        preview = st.snapshot if st else None
        self.open_thread(site, board, thread_id, post_id, preview=preview, new_tab=new_tab)

    def open_state(self, st, new_tab=False):
        self.open_thread_by_key(st.site, st.board, st.thread_id, new_tab=new_tab)

    def open_attachment(self, attachment, thread=None, page=None, grid=False):
        if attachment is not None and attachment.type == AttachmentType.URL:
            Gtk.UriLauncher.new(attachment.url).launch(self, None, None, None)
            return
        items = [attachment] if attachment is not None else []
        owner = {}
        if thread is not None:
            items = []
            for p in thread.posts:
                for a in p.attachments:
                    if a.type == AttachmentType.URL:
                        continue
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
        """Called by ThreadPage after each successful load."""
        self.storage.thread_opened(site, thread)

    # --- local data changes ----------------------------------------------------
    def _on_storage_changed(self, what):
        GLib.idle_add(lambda: (self._refresh_lists(what), False)[1])

    def _refresh_lists(self, what):
        if what in ("all", "watch", "history", "saved"):
            self.watched_list.refresh()
            n = self.storage.total_unseen()
            self.watched_page.set_badge_number(n)
            self.watched_page.set_needs_attention(n > 0)
        if what in ("all", "saved"):
            self.saved_list.refresh()
        if what in ("all", "history"):
            self.history_list.refresh()
        if what in ("watch", "saved", "hidden"):
            for i in range(self.tab_view.get_n_pages()):
                p = self.tab_view.get_nth_page(i).get_child().get_visible_page()
                if hasattr(p, "on_storage_changed"):
                    p.on_storage_changed(what)

    def toast(self, text):
        self.toasts.add_toast(Adw.Toast(title=GLib.markup_escape_text(text), timeout=3))
