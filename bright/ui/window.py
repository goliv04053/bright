# SPDX-License-Identifier: GPL-3.0-or-later
"""Main window: sidebar (boards, watched, saved, history) + tabs, each tab a
navigation stack of catalog/thread pages (lib/pages/tabs.dart)."""
from __future__ import annotations


import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GLib, GObject, Gtk  # noqa: E402

from .. import errors, filters, links, net  # noqa: E402
from ..models import AttachmentType  # noqa: E402
from ..sites import UnsupportedSite, make_site  # noqa: E402
from ..util import fold  # noqa: E402
from .catalog import CatalogPage  # noqa: E402
from .lists import HistoryList, SavedList, WatchedList  # noqa: E402
from .thread import ThreadPage  # noqa: E402
from .viewer import MediaViewer  # noqa: E402
from . import widgets  # noqa: E402
from ..i18n import _  # noqa: E402


class _WindowState(GObject.Object):
    """Window-wide flags that page widgets follow through bindings."""
    narrow = GObject.Property(type=bool, default=False)
    offline = GObject.Property(type=bool, default=False)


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
            tag.add_css_class("bright-nsfw")
            self.add_suffix(tag)
        self.star = Gtk.ToggleButton(icon_name="starred-symbolic" if favorite else "non-starred-symbolic",
                                     active=favorite, valign=Gtk.Align.CENTER,
                                     tooltip_text=_("Add board to favorites"))
        self.star.add_css_class("flat")
        self.star.connect("toggled", lambda b: window.toggle_favorite(board.name))
        self.add_suffix(self.star)


def _empty_page(window):
    tv = Adw.ToolbarView()
    header = Adw.HeaderBar(show_title=False)
    window.decorate_header(header)
    tv.add_top_bar(header)
    tv.set_content(Adw.StatusPage(icon_name="io.github.goliv04053.Bright", title="Bright",
                                  description=_("Pick a board in the sidebar")))
    return Adw.NavigationPage(title=_("New Tab"), tag="empty", child=tv)


class BrightWindow(Adw.ApplicationWindow):
    def __init__(self, app, settings, storage):
        super().__init__(application=app, title="Bright",
                         default_width=max(360, int(settings["window_width"])),
                         default_height=max(294, int(settings["window_height"])),
                         width_request=360, height_request=294)
        if settings["window_maximized"]:
            self.maximize()
        self.connect("close-request", self._save_window_state)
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
        # Overlay split view: the sidebar can be hidden (F9) on wide windows and
        # slides over the content on narrow ones.
        self.split = Adw.OverlaySplitView(min_sidebar_width=250, max_sidebar_width=330,
                                          show_sidebar=bool(settings["sidebar_visible"]))
        self.split.connect("notify::show-sidebar", self._on_sidebar_toggled)
        self.toasts.set_child(self.split)
        self.set_content(self.toasts)
        self.state = _WindowState()
        net.on_offline_changed(lambda v: self.state.set_property("offline", v))
        monitor = Gio.NetworkMonitor.get_default()
        monitor.connect("notify::network-available",
                        lambda m, _p: self.state.set_property("offline", not m.get_network_available()))

        bp = Adw.Breakpoint.new(Adw.BreakpointCondition.parse("max-width: 720sp"))
        bp.add_setter(self.split, "collapsed", True)
        bp.add_setter(self.split, "show-sidebar", False)
        bp.connect("apply", lambda *_: self._set_narrow(True))
        bp.connect("unapply", lambda *_: self._set_narrow(False))
        self.add_breakpoint(bp)

        # --- sidebar ------------------------------------------------------
        side_tv = Adw.ToolbarView()
        side_header = Adw.HeaderBar()
        self.site_model = Gtk.StringList()
        self.site_dd = Gtk.DropDown(model=self.site_model, tooltip_text=_("Switch site"))
        self.site_dd.add_css_class("flat")
        self._site_dd_handler = self.site_dd.connect("notify::selected", self._on_site_selected)
        side_header.set_title_widget(self.site_dd)
        menu = Gio.Menu()
        sec = Gio.Menu()
        sec.append(_("New Tab"), "win.new-tab")
        sec.append(_("Go to Board…"), "win.switch-board")
        sec.append(_("Open Address…"), "win.open-location")
        menu.append_section(None, sec)
        sec = Gio.Menu()
        sec.append(_("Preferences"), "app.preferences")
        sec.append(_("Keyboard Shortcuts"), "app.shortcuts")
        sec.append(_("About Bright"), "app.about")
        menu.append_section(None, sec)
        side_header.pack_end(Gtk.MenuButton(icon_name="open-menu-symbolic", menu_model=menu,
                                            primary=True, tooltip_text=_("Main Menu")))
        side_tv.add_top_bar(side_header)

        self.side_views = Adw.ViewStack()
        self.side_views.add_titled_with_icon(self._make_board_panel(), "boards", _("Boards"), "view-list-symbolic")
        self.watched_list = WatchedList(self)
        self.watched_page = self.side_views.add_titled_with_icon(self.watched_list, "watched", _("Watched"),
                                                                 "alarm-symbolic")
        self.saved_list = SavedList(self)
        self.side_views.add_titled_with_icon(self.saved_list, "saved", _("Saved"), "starred-symbolic")
        self.history_list = HistoryList(self)
        self.side_views.add_titled_with_icon(self.history_list, "history", _("History"),
                                             "document-open-recent-symbolic")
        side_tv.set_content(self.side_views)
        switcher = Adw.ViewSwitcherBar(stack=self.side_views, reveal=True)
        side_tv.add_bottom_bar(switcher)
        self.split.set_sidebar(side_tv)

        # --- content: tabs -----------------------------------------------
        self.tab_view = Adw.TabView()
        self.tab_view.connect("notify::selected-page", lambda *_: self._on_tab_switched())
        self.tab_view.connect("page-detached", lambda *_: self.save_tabs())
        self.tab_view.connect("close-page", self._on_close_page)
        self.tab_view.connect("setup-menu", self._on_tab_menu)
        self.tab_view.connect("notify::selected-page", self._on_tab_selected_attention)
        # Context menu of each tab (HIG: Close is always the last item)
        self._menu_tab = None
        self._tab_menu = Gio.Menu()
        self.tab_view.set_menu_model(self._tab_menu)
        tab_group = Gio.SimpleActionGroup()
        for name, cb in (("pin", self._tab_pin), ("duplicate", self._tab_duplicate),
                         ("reload", self._tab_reload), ("close", self._tab_close)):
            act = Gio.SimpleAction.new(name, None)
            act.connect("activate", cb)
            tab_group.add_action(act)
        self.tab_actions = tab_group
        self.insert_action_group("tab", tab_group)
        self.tab_bar = Adw.TabBar(view=self.tab_view, autohide=True)
        new_tab = Gtk.Button(icon_name="tab-new-symbolic", tooltip_text=_("New Tab"))
        new_tab.add_css_class("flat")
        new_tab.connect("clicked", lambda *_: self.new_tab())
        self.tab_bar.set_end_action_widget(new_tab)
        content_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        content_box.append(self.tab_bar)
        self.tab_view.set_vexpand(True)
        content_box.append(self.tab_view)
        # Tab grid for narrow windows, opened by the tab button in the header
        self.tab_overview = Adw.TabOverview(view=self.tab_view, child=content_box, enable_new_tab=True)
        self.tab_overview.connect("create-tab", lambda *_: self.new_tab())
        self.split.set_content(self.tab_overview)

        # Tab shortcuts (Ctrl+Tab, Ctrl+Page Up/Down, Ctrl+Home/End, Alt+1…9)
        # come from Adw.TabView itself.
        for name, cb, accels in (
            ("new-tab", lambda *_args: self.new_tab(), ["<Control>t"]),
            ("close-tab", lambda *_args: self._close_current_tab(), ["<Control>w"]),
            ("toggle-sidebar", lambda *_args: self.split.set_show_sidebar(not self.split.get_show_sidebar()), ["F9"]),
            ("open-location", lambda *_args: self.ask_location(), ["<Control>l"]),
            ("switch-board", lambda *_args: self.show_board_switcher(), ["<Control>k"]),
            ("show-boards", lambda *_args: self.show_side("boards"), ["<Control>1"]),
            ("show-watched", lambda *_args: self.show_side("watched"), ["<Control>2"]),
            ("show-saved", lambda *_args: self.show_side("saved"), ["<Control>3"]),
            ("show-history", lambda *_args: self.show_side("history"), ["<Control>4"]),
        ):
            act = Gio.SimpleAction.new(name, None)
            act.connect("activate", cb)
            self.add_action(act)
            app.set_accels_for_action(f"win.{name}", accels)

        storage.connect(self._on_storage_changed)
        self._refresh_lists("all")
        self.reload_sites(open_last_board=False)
        self.restore_tabs()

    # --- sidebar: boards ------------------------------------------------------
    def _make_board_panel(self):
        side_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.board_search = Gtk.SearchEntry(placeholder_text=_("Filter boards…"), margin_start=8, margin_end=8,
                                            margin_top=4, margin_bottom=8)
        self.board_search.connect("search-changed", lambda *_: self._board_search_changed())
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
        self.side_stack.add_named(widgets.spinner(24), "loading")
        none = Adw.StatusPage(icon_name="edit-find-symbolic", title=_("No boards found"),
                              description=_("Try another name"))
        none.add_css_class("compact")
        self.side_stack.add_named(none, "no-results")
        self.side_error = Adw.StatusPage(icon_name="network-error-symbolic", title=_("No boards"))
        self.side_error.add_css_class("compact")
        retry = Gtk.Button(label=_("Try Again"), halign=Gtk.Align.CENTER)
        retry.add_css_class("pill")
        retry.connect("clicked", lambda *_: self.load_boards())
        self.side_error.set_child(retry)
        self.side_stack.add_named(self.side_error, "error")
        side_box.append(self.side_stack)
        return side_box

    def show_side(self, name):
        self.side_views.set_visible_child_name(name)
        self.split.set_show_sidebar(True)

    def show_content(self):
        """After picking something in the sidebar: on narrow windows the
        sidebar covers the content, so get it out of the way."""
        if self.split.get_collapsed():
            self.split.set_show_sidebar(False)

    # --- window state, sidebar toggle and tab overview button ------------------
    def _save_window_state(self, *_):
        maximized = self.is_maximized()
        self.settings.data["window_maximized"] = maximized
        if not maximized:
            w, h = self.get_default_size()
            self.settings.data["window_width"] = w
            self.settings.data["window_height"] = h
        self.settings.save()
        return False

    def _on_sidebar_toggled(self, *_):
        if not self.split.get_collapsed():
            self.settings["sidebar_visible"] = self.split.get_show_sidebar()

    def decorate_header(self, header: Adw.HeaderBar):
        """Add the sidebar toggle (start) and, on narrow windows, the tab
        overview button (end) to a page's header bar."""
        toggle = Gtk.ToggleButton(icon_name="sidebar-show-symbolic", tooltip_text=_("Sidebar"))
        self.split.bind_property("show-sidebar", toggle, "active",
                                 GObject.BindingFlags.BIDIRECTIONAL | GObject.BindingFlags.SYNC_CREATE)
        header.pack_start(toggle)
        tabs = Adw.TabButton(view=self.tab_view, action_name="overview.open", tooltip_text=_("Show tabs"))
        self.state.bind_property("narrow", tabs, "visible", GObject.BindingFlags.SYNC_CREATE)
        header.pack_end(tabs)

    def wide_only(self, widget):
        """Hide a secondary header button on narrow windows (it must also be
        reachable from a menu or a shortcut)."""
        self.state.bind_property("narrow", widget, "visible",
                                 GObject.BindingFlags.SYNC_CREATE | GObject.BindingFlags.INVERT_BOOLEAN)
        return widget

    def _set_narrow(self, narrow):
        self.state.narrow = narrow
        self.tab_bar.set_visible(not narrow)

    # --- open a pasted address (Ctrl+L) ------------------------------------------
    def ask_location(self):
        dlg = Adw.AlertDialog(heading=_("Open Address"),
                              body=_("Paste the address of a board or a thread from one of your sites"))
        entry = Gtk.Entry(placeholder_text="https://…", activates_default=True)
        clip = self.get_clipboard()

        def got_text(cb, res):
            try:
                text = cb.read_text_finish(res)
            except GLib.Error:
                return
            if text and "://" in text and not entry.get_text():
                entry.set_text(text.strip())
                entry.select_region(0, -1)
        clip.read_text_async(None, got_text)
        dlg.set_extra_child(entry)
        dlg.add_response("cancel", _("Cancel"))
        dlg.add_response("open", _("Open"))
        dlg.set_response_appearance("open", Adw.ResponseAppearance.SUGGESTED)
        dlg.set_default_response("open")
        dlg.set_close_response("cancel")
        dlg.connect("response", lambda d, r: r == "open" and self.open_location(entry.get_text()))
        dlg.present(self)
        entry.grab_focus()

    def open_location(self, url, new_tab=False) -> bool:
        url = (url or "").strip()
        if not url:
            return False
        sites = [s for s in (self.site_for(k) for k in self._site_keys) if s is not None]
        target = links.resolve(url, sites)
        if target is None:
            if "://" in url or "." in url.split("/")[0]:
                Gtk.UriLauncher.new(url if "://" in url else "https://" + url).launch(self, None, None, None)
                self.toast(_("That address is not from any of your sites, so it was opened in the browser"))
            else:
                self.toast(_("That doesn't look like an address"))
            return False
        if target.thread_id is not None:
            self.open_thread(target.site, target.board, target.thread_id, target.post_id, new_tab=new_tab)
        else:
            tab = self.new_tab() if new_tab else None
            (tab.get_child() if tab else self.nav).replace([CatalogPage(self, target.site, target.board)])
            self.show_content()
        return True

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
            self.toast(_("Site not supported: {site}").format(site=key))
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
            self.storage.cache_boards(site.key, boards)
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
            from .. import errors
            self.side_error.set_description(errors.describe(exc))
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
        self._board_search_changed()

    def _board_search_changed(self):
        self.board_list.invalidate_filter()
        if self.side_stack.get_visible_child_name() not in ("list", "no-results"):
            return
        row = self.board_list.get_first_child()
        found = False
        while row is not None:
            if isinstance(row, Gtk.ListBoxRow) and self._filter_board(row):
                found = True
                break
            row = row.get_next_sibling()
        self.side_stack.set_visible_child_name("list" if found else "no-results")

    def _filter_board(self, row):
        q = fold(self.board_search.get_text().strip()).strip("/")
        if not q:
            return True
        return q in fold(row.board.name) or q in fold(row.board.title)

    def _board_header(self, row, before):
        sec = getattr(row, "_section", "all")
        if before is None or getattr(before, "_section", "all") != sec:
            if sec == "fav":
                lbl = Gtk.Label(label=_("Favorites"), xalign=0, margin_start=12, margin_top=6, margin_bottom=2)
            elif before is not None:
                lbl = Gtk.Label(label=_("All boards"), xalign=0, margin_start=12, margin_top=12, margin_bottom=2)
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
        self.show_content()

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
            self.toast(_("Filter added (see Preferences > Filters)"))

    # --- tabs -------------------------------------------------------------------
    @property
    def nav(self) -> Adw.NavigationView:
        page = self.tab_view.get_selected_page()
        if page is None:
            page = self.new_tab()
        return page.get_child()

    def new_tab(self, select=True) -> Adw.TabPage:
        nav = Adw.NavigationView()
        nav.add(_empty_page(self))
        nav.connect("notify::visible-page", self._on_nav_changed)
        page = self.tab_view.append(nav)
        page.set_title(_("New Tab"))
        if select:
            self.tab_view.set_selected_page(page)
        return page

    def _on_nav_changed(self, nav, _pspec):
        tab = self.tab_view.get_page(nav)
        vis = nav.get_visible_page()
        if tab is not None and vis is not None:
            self._sync_tab_title(tab, vis)
            if not getattr(vis, "_bright_title_hooked", False):
                vis._bright_title_hooked = True
                vis.connect("notify::title", lambda p, _ps: self._title_changed(p))
        if tab is not None and tab is self.tab_view.get_selected_page():
            self._sync_sidebar_with(vis)
        self.save_tabs()

    def _sync_tab_title(self, tab, page):
        title = page.get_title() or "Bright"
        tab.set_title(title)
        tab.set_tooltip(GLib.markup_escape_text(title))
        # pinned tabs show only an icon
        icon = None
        if tab.get_pinned():
            icon = ("view-grid-symbolic" if isinstance(page, CatalogPage) else
                    "text-x-generic-symbolic" if isinstance(page, ThreadPage) else "tab-new-symbolic")
        tab.set_icon(Gio.ThemedIcon.new(icon) if icon else None)

    def _title_changed(self, page):
        tab = self.tab_for(page)
        if tab is not None and tab.get_child().get_visible_page() is page:
            self._sync_tab_title(tab, page)

    def tab_for(self, page):
        """The tab that holds a catalog/thread page, or None."""
        nav = page.get_ancestor(Adw.NavigationView) if page is not None else None
        return self.tab_view.get_page(nav) if nav is not None else None

    def set_page_loading(self, page, loading: bool):
        tab = self.tab_for(page)
        if tab is not None:
            tab.set_loading(loading)

    def page_has_news(self, page):
        """A page in a background tab got new posts: mark the tab."""
        tab = self.tab_for(page)
        if tab is not None and tab is not self.tab_view.get_selected_page():
            tab.set_needs_attention(True)

    def _on_tab_selected_attention(self, *_):
        tab = self.tab_view.get_selected_page()
        if tab is not None:
            tab.set_needs_attention(False)

    # --- tab context menu ---------------------------------------------------------
    def _on_tab_menu(self, view, tab):
        self._menu_tab = tab
        if tab is None:
            return
        self._tab_menu.remove_all()
        sec = Gio.Menu()
        sec.append(_("Unpin") if tab.get_pinned() else _("Pin"), "tab.pin")
        sec.append(_("Duplicate"), "tab.duplicate")
        sec.append(_("Reload"), "tab.reload")
        self._tab_menu.append_section(None, sec)
        sec = Gio.Menu()
        sec.append(_("Close"), "tab.close")
        self._tab_menu.append_section(None, sec)

    def _tab_pin(self, *_):
        tab = self._menu_tab
        if tab is not None:
            self.tab_view.set_page_pinned(tab, not tab.get_pinned())
            self._sync_tab_title(tab, tab.get_child().get_visible_page())
            self.save_tabs()

    def _tab_entry(self, tab):
        nav = tab.get_child()
        vis = nav.get_visible_page()
        if isinstance(vis, CatalogPage):
            return {"site": vis.site.key, "board": vis.board}
        if isinstance(vis, ThreadPage):
            prev = nav.get_previous_page(vis)
            return {"site": vis.site.key, "board": vis.board, "thread": vis.thread_id,
                    "has_catalog": isinstance(prev, CatalogPage) and prev.board == vis.board}
        return {}

    def _open_entry(self, tab, entry):
        site = self.site_for(entry["site"]) if entry.get("site") else None
        if site is None:
            return
        pages = []
        if entry.get("board") and (entry.get("thread") is None or entry.get("has_catalog")):
            pages.append(CatalogPage(self, site, entry["board"]))
        if entry.get("thread"):
            st = self.storage.get(site.key, entry["board"], entry["thread"])
            pages.append(ThreadPage(self, site, entry["board"], entry["thread"],
                                    preview=st.snapshot if st else None))
        if pages:
            tab.get_child().replace(pages)

    def _tab_duplicate(self, *_):
        tab = self._menu_tab
        if tab is None:
            return
        entry = self._tab_entry(tab)
        new = self.new_tab(select=True)
        pos = self.tab_view.get_page_position(tab)
        if not tab.get_pinned():
            self.tab_view.reorder_page(new, pos + 1)
        self._open_entry(new, entry)

    def _tab_reload(self, *_):
        tab = self._menu_tab
        if tab is not None:
            vis = tab.get_child().get_visible_page()
            if hasattr(vis, "reload"):
                vis.reload()

    def _tab_close(self, *_):
        if self._menu_tab is not None:
            self.tab_view.close_page(self._menu_tab)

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

    def save_tabs(self):
        if self._restoring:
            return
        tabs = []
        for i in range(self.tab_view.get_n_pages()):
            tab = self.tab_view.get_nth_page(i)
            entry = self._tab_entry(tab)
            if tab.get_pinned():
                entry["pinned"] = True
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
                if entry.get("pinned"):
                    self.tab_view.set_page_pinned(tab, True)
                self._open_entry(tab, entry)
                self._sync_tab_title(tab, tab.get_child().get_visible_page())
            n = self.tab_view.get_n_pages()
            if n:
                self.tab_view.set_selected_page(self.tab_view.get_nth_page(min(saved.get("selected", 0), n - 1)))
        finally:
            self._restoring = False
        self._on_tab_switched()

    # --- navigation -------------------------------------------------------------
    def page_banners(self, tv, retry):
        """Banners under a page's header bar: no connection (shared by every
        page) and the site's browser check. Returns the browser-check banner."""
        offline = Adw.Banner(title=_("No internet connection"), button_label=_("Try Again"))
        offline.connect("button-clicked", lambda *_: retry())
        self.state.bind_property("offline", offline, "revealed", GObject.BindingFlags.SYNC_CREATE)
        tv.add_top_bar(offline)
        gate = Adw.Banner(button_label=_("Verify"))
        gate.pending = None

        def verify(b):
            b.set_revealed(False)
            if b.pending is not None:
                exc, again, name = b.pending
                b.pending = None
                self.open_gateway(exc, again, name, banner=b)
        gate.connect("button-clicked", verify)
        tv.add_top_bar(gate)
        return gate

    def handle_gateway(self, exc, retry, site_name="", banner=None) -> bool:
        """If exc is a browser check, deal with it and return True.

        The check is first passed in the background (clearance.py). If it wants
        a click: with a banner (pages that refresh on their own) the banner
        offers Verify, so no window pops up unexpectedly (HIG Dialogs); without
        one the request came from the user, so the check opens in a window."""
        if not isinstance(exc, net.GatewayRequired):
            return False
        from . import clearance, webpost
        if not webpost.available():
            if banner is not None:
                self._gate_needs_user(banner, exc, retry, site_name)
                return True
            Gtk.UriLauncher.new(exc.page).launch(self, None, None, None)
            self.toast(_("The site asks for a browser check; install WebKitGTK 6.0 to do it inside the app"))
            return False
        if banner is not None and banner.pending is not None and banner.get_revealed():
            return True                        # already waiting for Verify
        cl = self.clearance
        manual = False
        if cl.recently_cleared(exc.url):
            # The site took the check but not the app's own requests: ask
            # through the browser that passed it from now on.
            if cl.quick_retry(exc.url):
                retry()
                return True
            manual = True                      # it keeps asking: let the user see the check

        def done(result):
            if result == clearance.OK:
                if banner is not None:
                    banner.set_revealed(False)
                retry()
            elif result == clearance.BLOCKED:
                if banner is not None:
                    banner.set_revealed(False)
                self.toast(_("{site} blocked this connection").format(site=site_name or _("The site")))
            elif banner is not None:
                self._gate_needs_user(banner, exc, retry, site_name)
        if manual and banner is not None:
            self._gate_needs_user(banner, exc, retry, site_name)
            return True
        # While the check runs, the page's own spinner is the only feedback:
        # it lasts seconds, and banners and toasts are not for short-lived
        # states (HIG Banners, Toasts).
        cl.start(exc, site_name, interactive=banner is None, on_done=done, show_now=manual)
        return True

    @property
    def clearance(self):
        if getattr(self, "_clearance", None) is None:
            from .clearance import Clearance
            self._clearance = Clearance(self)
        return self._clearance

    def _gate_needs_user(self, banner, exc, retry, site_name):
        banner.set_title(_("{site} asks for a browser check").format(site=site_name or _("The site")))
        banner.set_button_label(_("Verify"))
        banner.pending = (exc, retry, site_name)
        banner.set_revealed(True)

    def open_gateway(self, exc, retry, site_name="", banner=None) -> bool:
        """The user pressed Verify: show the check right away. If it is closed
        without passing, the banner offers Verify again."""
        from . import clearance, webpost
        if not webpost.available():
            Gtk.UriLauncher.new(exc.page).launch(self, None, None, None)
            self.toast(_("The site asks for a browser check; install WebKitGTK 6.0 to do it inside the app"))
            return False

        def done(result):
            if result == clearance.OK:
                retry()
            elif result == clearance.BLOCKED:
                self.toast(_("{site} blocked this connection").format(site=site_name or _("The site")))
            elif banner is not None:
                self._gate_needs_user(banner, exc, retry, site_name)
        self.clearance.start(exc, site_name, interactive=True, on_done=done, show_now=True)
        return True

    def open_board(self, board, site=None, new_tab=False):
        site = site or self.site
        self.settings["current_board"][site.key] = board
        self.settings.save()
        self.storage.board_opened(site.key, board)
        tab = self.new_tab() if new_tab else None
        page = CatalogPage(self, site, board)
        (tab.get_child() if tab else self.nav).replace([page])
        self._select_board_row(board)

    def show_board_switcher(self):
        from .switcher import BoardSwitcher
        BoardSwitcher(self).present(self)

    def go_to_board(self, site_key, board, new_tab=False):
        """Open a board of any configured site, switching the sidebar to that site."""
        if self.site is None or self.site.key != site_key:
            if site_key in self._site_keys:
                with self.site_dd.handler_block(self._site_dd_handler):
                    self.site_dd.set_selected(self._site_keys.index(site_key))
            self.select_site(site_key, open_last_board=False)
        site = self.site_for(site_key)
        if site is None:
            return
        self.open_board(board, site, new_tab=new_tab)
        self.show_content()

    def open_thread(self, site, board, thread_id, post_id=None, preview=None, new_tab=False):
        if new_tab:
            tab = self.new_tab()
            tab.get_child().replace([ThreadPage(self, site, board, thread_id, highlight=post_id,
                                                preview=preview)])
            self.show_content()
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
        self.show_content()

    def open_thread_by_key(self, site_key, board, thread_id, post_id=None, new_tab=False):
        site = self.site_for(site_key)
        if site is None:
            self.toast(_("That site is no longer set up"))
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
            self.toast(_("This thread has no media"))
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
        # the watcher's notification is out of date once nothing is left unseen
        if self.storage.total_unseen() == 0:
            self.app.withdraw_notification("bright-watcher")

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

    def undo_toast(self, text, undo):
        """Toast with an Undo button, used instead of asking for confirmation
        (HIG: let people undo instead of confirming)."""
        toast = Adw.Toast(title=GLib.markup_escape_text(text), button_label=_("Undo"), timeout=6)
        toast.connect("button-clicked", lambda *_: undo())
        self.toasts.add_toast(toast)

    def unwatch(self, site_key, board, thread_id):
        st = self.storage.get(site_key, board, thread_id)
        if st is None or not st.watched:
            return
        self.storage._upsert(site_key, board, thread_id, watched=0)
        self.storage._changed("watch")
        self.undo_toast(_("Stopped watching the thread"), lambda: self.storage.restore_state(st, "watch"))

    def _with_thread(self, site_key, board, thread_id, fn):
        site = self.site_for(site_key)
        if site is None:
            self.toast(_("That site is no longer set up"))
            return
        net.submit(site.get_thread, board, thread_id, callback=lambda t: fn(site, t),
                   error=lambda e: self.toast(errors.describe(e)))

    def toggle_watch(self, site_key, board, thread_id):
        st = self.storage.get(site_key, board, thread_id)
        if st is not None and st.watched:
            self.unwatch(site_key, board, thread_id)
            return
        self._with_thread(site_key, board, thread_id, lambda site, t: (
            self.storage.set_watched(site, t, True), self.toast(_("Watching the thread"))))

    def toggle_save(self, site_key, board, thread_id):
        st = self.storage.get(site_key, board, thread_id)
        if st is not None and st.saved_at:
            self.unsave(site_key, board, thread_id)
            return
        self._with_thread(site_key, board, thread_id, lambda site, t: (
            self.storage.set_saved(site, t, True), self.toast(_("Thread saved"))))

    def open_state_in_browser(self, st):
        site = self.site_for(st.site)
        if site is not None:
            Gtk.UriLauncher.new(site.web_url(st.board, st.thread_id)).launch(self, None, None, None)

    def unsave(self, site_key, board, thread_id):
        st = self.storage.get(site_key, board, thread_id)
        if st is None or not st.saved_at:
            return
        self.storage._upsert(site_key, board, thread_id, saved_at=None, data=None)
        self.storage._changed("saved")
        self.undo_toast(_("Thread removed from saved"), lambda: self.storage.restore_state(st, "saved"))
