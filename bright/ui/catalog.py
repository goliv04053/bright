# SPDX-License-Identifier: GPL-3.0-or-later
"""Board catalog (lib/pages/board.dart): thread cards in a grid or a list."""
from __future__ import annotations

from html import escape

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk, Pango  # noqa: E402

from .. import errors, filters, net  # noqa: E402
from ..models import AttachmentType  # noqa: E402
from ..spans import plain_text  # noqa: E402
from ..util import fold, post_time  # noqa: E402
from . import images, widgets  # noqa: E402
from .thread import Boxed  # noqa: E402
from ..i18n import NC_, N_, _, ngettext  # noqa: E402

SORTS = {
    "bump": N_("Bump Order"),
    "replies": N_("Most Replies"),
    "images": N_("Most Images"),
    "newest": N_("Newest"),
    "oldest": N_("Oldest"),
}


# catalogue card badges: key, symbolic icon (None = short text), spoken name
BADGES = (
    ("sticky", "view-pin-symbolic", NC_("thread", "Pinned")),
    ("locked", "changes-prevent-symbolic", NC_("thread", "Locked")),
    ("watched", "alarm-symbolic", NC_("thread", "Watched")),
    ("saved", "starred-symbolic", NC_("thread", "Saved")),
    ("filtered", None, N_("Highlighted by a filter")),
)


class ThreadCard(Gtk.Box):
    """A catalogue thread: a card in the grid, or a row (row=True) in the
    list view, which shows a small square thumbnail and more text per line."""

    def __init__(self, row: bool = False):
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL if row else Gtk.Orientation.VERTICAL,
                         spacing=12 if row else 4)
        self.row = row
        self.add_css_class("bright-card")
        if row:
            self.add_css_class("bright-card-row")
            for side in ("top", "bottom"):
                getattr(self, f"set_margin_{side}")(6)
            self.set_margin_start(12)
            self.set_margin_end(12)
        else:
            self.add_css_class("card")
            self.set_overflow(Gtk.Overflow.HIDDEN)
            from .. import settings as prefs
            width = int(prefs.get("card_width") or 190)
            self.set_size_request(width, -1)
        self.overlay = Gtk.Overlay()
        if row:
            self.pic = Gtk.Picture(content_fit=Gtk.ContentFit.COVER, can_shrink=True, valign=Gtk.Align.START)
            self.pic.set_size_request(80, 80)
            self.overlay.set_valign(Gtk.Align.START)
            self.overlay.set_overflow(Gtk.Overflow.HIDDEN)
            self.overlay.add_css_class("bright-row-thumb")
        else:
            self.pic = Gtk.Picture(content_fit=Gtk.ContentFit.COVER, can_shrink=True,
                                   height_request=round(width * 150 / 190))
        self.pic.add_css_class("bright-card-pic")
        self.overlay.set_child(self.pic)
        self.badges = Gtk.Box(spacing=4, halign=Gtk.Align.START, valign=Gtk.Align.START,
                              margin_start=6, margin_top=6)
        self.badges.add_css_class("bright-badge")
        self.badge_items = {}
        for key, icon, text in BADGES:
            text = _(text)
            if icon:
                w = Gtk.Image(icon_name=icon, pixel_size=12, tooltip_text=text)
            else:
                # translators: short badge on a catalogue card highlighted by a filter
                w = Gtk.Label(label=_("filter"), tooltip_text=text)
            w.update_property([Gtk.AccessibleProperty.LABEL], [text])
            w.set_visible(False)
            self.badges.append(w)
            self.badge_items[key] = w
        self.overlay.add_overlay(self.badges)
        if row:
            # a fixed 80×80 square whatever the image's own size
            box = Adw.Clamp(maximum_size=80, tightening_threshold=80, valign=Gtk.Align.START,
                            child=Adw.Clamp(maximum_size=80, tightening_threshold=80,
                                            orientation=Gtk.Orientation.VERTICAL, child=self.overlay))
            box.set_size_request(80, 80)
            self.append(box)
        else:
            self.append(self.overlay)
        if row:
            inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, hexpand=True)
        else:
            inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, margin_start=8, margin_end=8,
                            margin_bottom=8)
        self.title = Gtk.Label(xalign=0, wrap=True, wrap_mode=Pango.WrapMode.WORD_CHAR,
                               lines=1 if row else 2, ellipsize=Pango.EllipsizeMode.END)
        self.title.add_css_class("heading")
        self.text = Gtk.Label(xalign=0, yalign=0, wrap=True, wrap_mode=Pango.WrapMode.WORD_CHAR,
                              lines=3 if row else 5, ellipsize=Pango.EllipsizeMode.END, vexpand=not row)
        self.text.add_css_class("caption")
        self.meta = Gtk.Label(xalign=0, hexpand=True, ellipsize=Pango.EllipsizeMode.END)
        self.meta.add_css_class("caption")
        self.meta_icon = Gtk.Image(pixel_size=12, visible=False)
        meta_row = Gtk.Box(spacing=4)
        meta_row.add_css_class("dim-label")
        meta_row.append(self.meta_icon)
        meta_row.append(self.meta)
        inner.append(self.title)
        inner.append(self.text)
        inner.append(meta_row)
        self.append(inner)

    def bind(self, site, thread, fres=None, state=None):
        self.thread = thread
        if fres is not None and fres.highlight is not None:
            self.add_css_class("bright-filtered")
        else:
            self.remove_css_class("bright-filtered")
        op = thread.op
        a = thread.attachments[0] if thread.attachments else None
        link = ""
        icon = None
        if a is not None and not a.thumbnail_url:
            if a.type == AttachmentType.URL:
                icon = "insert-link-symbolic"
                link = f"{escape(a.filename or a.url)} · "
            elif a.type.is_video:
                icon = "video-x-generic-symbolic"
                link = _("video") + " · "
            a = None
        self.meta_icon.set_visible(icon is not None)
        if icon:
            self.meta_icon.set_from_icon_name(icon)
        # rows keep the square so titles line up; it stays empty without media
        self.overlay.set_visible(a is not None or self.row or any(
            (thread.is_sticky, thread.is_locked, state is not None and (state.watched or state.saved_at))))
        self.pic.set_visible(a is not None or self.row)
        if a is not None:
            images.set_picture(self.pic, a.thumbnail_url)
        else:
            self.pic._want_url = None
            self.pic.set_paintable(None)
        self.title.set_visible(bool(thread.title))
        self.title.set_label(thread.title or "")
        txt = plain_text(site.spans(op)).strip()
        self.text.set_label(txt)
        self.text.set_visible(bool(txt))
        on = {
            "sticky": thread.is_sticky,
            "locked": thread.is_locked,
            "watched": bool(state is not None and state.watched),
            "saved": bool(state is not None and state.saved_at),
            "filtered": fres is not None and fres.highlight is not None,
        }
        for key, w in self.badge_items.items():
            w.set_visible(on[key])
        self.badges.set_visible(any(on.values()))
        page = " · " + _("p. {page}").format(page=thread.current_page) if thread.current_page else ""
        if state is not None and state.post_count and state.opened_at:
            new = max(0, thread.reply_count + 1 - state.post_count)
            if new:
                page += " · <b>" + ngettext("{n} new", "{n} new", new).format(n=new) + "</b>"
        self.meta.set_markup(f"{link}<b>{thread.reply_count}</b> R · <b>{thread.image_count}</b> I{page} · "
                             f"{escape(post_time(thread.time))}")
        replies = ngettext("{n} reply", "{n} replies", thread.reply_count).format(n=thread.reply_count)
        imgs = ngettext("{n} image", "{n} images", thread.image_count).format(n=thread.image_count)
        self.meta.set_tooltip_text(f"{replies}, {imgs}")
        name = thread.title or " ".join(txt.split())[:80] or _("Thread {id}").format(id=thread.id)
        extra = [_(text) for key, _icon, text in BADGES if on[key]]
        self.accessible_text = ", ".join([name, replies, imgs] + extra)
        self.update_property([Gtk.AccessibleProperty.LABEL], [self.accessible_text])


class CatalogPage(Adw.NavigationPage):
    def __init__(self, window, site, board: str):
        super().__init__(title=site.format_board(board), tag=f"catalog-{site.key}-{board}")
        self.window = window
        self.site = site
        self.board = board
        self.threads = []
        self.filter_results = {}
        self.hidden_count = 0
        self.sort = window.settings["catalog_sort"]

        tv = Adw.ToolbarView()
        header = Adw.HeaderBar()
        self.title_widget = Adw.WindowTitle(title=site.format_board(board), subtitle=site.name)
        b = window.boards_by_name.get(board)
        if b is not None and b.title:
            self.title_widget.set_subtitle(f"{b.title} · {site.name}")
        # Like Chance, the board's name in the header opens the board switcher
        title_btn = Gtk.Button(child=self.title_widget, action_name="win.switch-board",
                               tooltip_text=_("Go to Board (Ctrl+K)"))
        title_btn.add_css_class("flat")
        header.set_title_widget(title_btn)
        window.decorate_header(header)

        if site.supports_posting:
            new = Gtk.Button(icon_name="document-new-symbolic", tooltip_text=_("New thread (Ctrl+N)"))
            new.connect("clicked", lambda *_: self.composer.toggle())
            header.pack_start(new)
        self.search_btn = Gtk.ToggleButton(icon_name="system-search-symbolic", tooltip_text=_("Search (Ctrl+F)"))
        header.pack_end(self.search_btn)
        refresh = Gtk.Button(icon_name="view-refresh-symbolic", tooltip_text=_("Refresh (F5)"))
        refresh.connect("clicked", lambda *_: self.reload())
        header.pack_end(window.wide_only(refresh))

        sort_menu = Gio.Menu()
        sec = Gio.Menu()
        sec.append(_("Reload"), "catalog.reload")
        sort_menu.append_section(None, sec)
        sec = Gio.Menu()
        for key, label in SORTS.items():
            label = _(label)
            sec.append(label, f"catalog.sort::{key}")
        sort_menu.append_section(_("Sort By"), sec)
        sec = Gio.Menu()
        sec.append(_("Grid"), "catalog.view::grid")
        sec.append(_("List"), "catalog.view::list")
        sort_menu.append_section(_("Show As"), sec)
        header.pack_end(Gtk.MenuButton(icon_name="view-more-symbolic", menu_model=sort_menu,
                                       tooltip_text=_("Catalog menu")))
        group = Gio.SimpleActionGroup()
        sort_act = Gio.SimpleAction.new_stateful("sort", GLib.VariantType.new("s"), GLib.Variant("s", self.sort))
        sort_act.connect("activate", self._on_sort)
        group.add_action(sort_act)
        self.view_mode = window.settings["catalog_view"] if window.settings["catalog_view"] in ("grid", "list") \
            else "grid"
        view_act = Gio.SimpleAction.new_stateful("view", GLib.VariantType.new("s"), GLib.Variant("s", self.view_mode))
        view_act.connect("activate", self._on_view)
        group.add_action(view_act)
        reload_act = Gio.SimpleAction.new("reload", None)
        reload_act.connect("activate", lambda *_: self.reload())
        group.add_action(reload_act)
        search_act = Gio.SimpleAction.new("search", None)
        search_act.connect("activate", lambda *_: self.search_btn.set_active(True))
        group.add_action(search_act)
        new_act = Gio.SimpleAction.new("new-thread", None)
        new_act.connect("activate", lambda *_: self.composer and self.composer.toggle())
        group.add_action(new_act)
        self.insert_action_group("catalog", group)
        sc = Gtk.ShortcutController()
        for trig, act in (("F5", "catalog.reload"), ("<Control>r", "catalog.reload"),
                          ("<Control>f", "catalog.search"), ("<Control>n", "catalog.new-thread")):
            sc.add_shortcut(Gtk.Shortcut.new(Gtk.ShortcutTrigger.parse_string(trig),
                                             Gtk.NamedAction.new(act)))
        self.add_controller(sc)
        widgets.add_text_zoom(self, window.app)
        tv.add_top_bar(header)
        self.gate_banner = window.page_banners(tv, lambda: self.reload())

        self.search_bar = Gtk.SearchBar()
        self.search_entry = Gtk.SearchEntry(placeholder_text=_("Search the catalog…"), hexpand=True)
        sbox = Gtk.Box(spacing=6)
        sbox.append(self.search_entry)
        if site.archives:
            arch = Gtk.Button(icon_name="document-open-recent-symbolic",
                              tooltip_text=_("Search the archives (old posts and deleted threads)"))
            arch.connect("clicked", lambda *_: self.open_archive_search())
            sbox.append(arch)
        clamp = Adw.Clamp(maximum_size=560, child=sbox)
        self.search_bar.set_child(clamp)
        self.search_bar.connect_entry(self.search_entry)
        # type anywhere in the catalogue to start searching
        self.search_bar.set_key_capture_widget(self)
        self.search_btn.bind_property("active", self.search_bar, "search-mode-enabled",
                                      gi.repository.GObject.BindingFlags.BIDIRECTIONAL)
        self.search_entry.connect("search-changed", lambda *_: self._refilter())
        tv.add_top_bar(self.search_bar)

        self.stack = Gtk.Stack()
        self.stack.add_named(widgets.spinner(), "loading")
        self.error = widgets.error_page(_("Could not open the catalog"), self.reload, lambda: self.window)
        self.stack.add_named(self.error, "error")
        self.stack.add_named(Adw.StatusPage(icon_name="system-search-symbolic", title=_("No threads found")),
                             "empty")

        self.store = Gio.ListStore(item_type=Boxed)
        factory = Gtk.SignalListItemFactory()
        factory.connect("setup", self._setup_card, False)
        factory.connect("bind", self._bind_card)
        self.grid = Gtk.GridView(model=Gtk.NoSelection(model=self.store), factory=factory,
                                 max_columns=12, min_columns=1, single_click_activate=True)
        self.grid.add_css_class("bright-catalog")
        self.grid.update_property([Gtk.AccessibleProperty.LABEL], [_("Catalog threads")])
        menu_keys = Gtk.ShortcutController()
        for trig in ("<Shift>F10", "Menu"):
            menu_keys.add_shortcut(Gtk.Shortcut.new(Gtk.ShortcutTrigger.parse_string(trig),
                                                    Gtk.CallbackAction.new(self._menu_key)))
        self.grid.add_controller(menu_keys)
        self.grid.connect("activate", self._on_activate)
        sw = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        sw.set_child(self.grid)
        self.stack.add_named(sw, "grid")

        # the same threads as a list: more text per line (HIG Grid Views)
        lfactory = Gtk.SignalListItemFactory()
        lfactory.connect("setup", self._setup_card, True)
        lfactory.connect("bind", self._bind_card)
        self.listview = Gtk.ListView(model=Gtk.NoSelection(model=self.store), factory=lfactory,
                                     single_click_activate=True, show_separators=True)
        self.listview.add_css_class("bright-catalog-list")
        self.listview.update_property([Gtk.AccessibleProperty.LABEL], [_("Catalog threads")])
        list_keys = Gtk.ShortcutController()
        for trig in ("<Shift>F10", "Menu"):
            list_keys.add_shortcut(Gtk.Shortcut.new(Gtk.ShortcutTrigger.parse_string(trig),
                                                    Gtk.CallbackAction.new(self._menu_key)))
        self.listview.add_controller(list_keys)
        self.listview.connect("activate", self._on_activate)
        lsw = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        lsw.set_child(Adw.ClampScrollable(maximum_size=1000, tightening_threshold=800, child=self.listview))
        self.stack.add_named(lsw, "list")
        tv.set_content(self.stack)
        self.composer = None
        if site.supports_posting:
            from .composer import Composer
            self.composer = Composer(window, site, board, None, self._posted)
            tv.add_bottom_bar(self.composer.revealer)
            if self.composer.has_draft():
                self.composer.revealer.set_reveal_child(True)
        self.set_child(tv)
        self.reload()

    def open_archive_search(self):
        from .search import ArchiveSearchPage
        self.window.nav.push(ArchiveSearchPage(self.window, self.site, self.board, self.search_entry.get_text()))

    def _posted(self, receipt):
        self.window.toast(_("Thread created"))
        self.reload()
        self.window.open_thread(self.site, receipt.board, receipt.thread_id)

    def _setup_card(self, _f, item, row):
        card = ThreadCard(row=row)
        click = Gtk.GestureClick(button=0)
        click.connect("pressed", self._card_pressed, card)
        card.add_controller(click)
        item.set_child(card)

    def _bind_card(self, _f, item):
        t = item.get_item().value
        st = self.window.storage.get(self.site.key, self.board, t.id)
        card = item.get_child()
        card.bind(self.site, t, self.filter_results.get(t.id), st)
        if hasattr(item, "set_accessible_label"):
            item.set_accessible_label(card.accessible_text)

    def _card_pressed(self, gesture, _n, x, y, card):
        button = gesture.get_current_button()
        if button == 2:
            gesture.set_state(Gtk.EventSequenceState.CLAIMED)
            self.window.open_thread(self.site, self.board, card.thread.id, preview=card.thread, new_tab=True)
        elif button == 3:
            gesture.set_state(Gtk.EventSequenceState.CLAIMED)
            self._card_menu(card, x, y)

    @property
    def view(self):
        return self.listview if self.view_mode == "list" else self.grid

    def _on_view(self, act, value):
        act.set_state(value)
        self.view_mode = value.get_string()
        self.window.settings["catalog_view"] = self.view_mode
        if self.stack.get_visible_child_name() in ("grid", "list"):
            self.stack.set_visible_child_name(self.view_mode)

    def _menu_key(self, *_):
        cell = self.view.get_focus_child()
        card = cell.get_first_child() if cell is not None else None
        if isinstance(card, ThreadCard) and getattr(card, "thread", None) is not None:
            self._card_menu(card, card.get_width() / 2, 24)
            return True
        return False

    def _card_menu(self, card, x, y):
        t = card.thread
        st = self.window.storage.get(self.site.key, self.board, t.id)
        menu = Gio.Menu()
        menu.append(_("Open in New Tab"), "card.new-tab")
        menu.append(_("Stop Watching") if st and st.watched else _("Watch"), "card.watch")
        menu.append(_("Remove From Saved") if st and st.saved_at else _("Save"), "card.save")
        menu.append(_("Hide Thread"), "card.hide")
        menu.append(_("Open in Browser"), "card.web")
        group = Gio.SimpleActionGroup()

        def add(name, cb):
            a = Gio.SimpleAction.new(name, None)
            a.connect("activate", lambda *_: cb())
            group.add_action(a)

        add("new-tab", lambda: self.window.open_thread(self.site, self.board, t.id, preview=t, new_tab=True))
        add("web", lambda: Gtk.UriLauncher.new(self.site.web_url(self.board, t.id)).launch(self.window, None,
                                                                                          None, None))

        def with_full_thread(fn):
            net.submit(self.site.get_thread, self.board, t.id, callback=fn,
                       error=lambda e: self.window.toast(errors.describe(e)))

        add("watch", lambda: (self.window.unwatch(self.site.key, self.board, t.id) if st and st.watched
                              else with_full_thread(lambda full: (self.window.storage.set_watched(
                                  self.site, full, True), self.window.toast(_("Watching the thread"))))))
        add("save", lambda: (self.window.unsave(self.site.key, self.board, t.id) if st and st.saved_at
                             else with_full_thread(lambda full: (self.window.storage.set_saved(
                                 self.site, full, True), self.window.toast(_("Thread saved"))))))

        def hide():
            self.window.storage.set_thread_hidden(self.site.key, self.board, t.id, True)
            toast = Adw.Toast(title=_("Thread hidden"), button_label=_("Undo"), timeout=5)
            toast.connect("button-clicked", lambda *_: self.window.storage.set_thread_hidden(
                self.site.key, self.board, t.id, False))
            self.window.toasts.add_toast(toast)
        add("hide", hide)

        pop = Gtk.PopoverMenu.new_from_model(menu)
        pop.insert_action_group("card", group)
        pop.set_parent(card)
        rect = Gdk.Rectangle()
        rect.x, rect.y, rect.width, rect.height = int(x), int(y), 1, 1
        pop.set_pointing_to(rect)
        pop.set_has_arrow(False)
        pop.connect("closed", lambda p: GLib.idle_add(p.unparent))
        pop.popup()

    def on_storage_changed(self, what):
        if what in ("hidden",):
            self._refilter()
        elif what in ("watch", "saved"):
            self.store.items_changed(0, self.store.get_n_items(), self.store.get_n_items())

    def apply_filters(self):
        self._refilter()

    def reload(self):
        if not self.threads:
            self.stack.set_visible_child_name("loading")
        self.window.set_page_loading(self, True)
        net.submit(self.site.get_catalog, self.board, callback=self._loaded, error=self._failed)

    def _loaded(self, threads):
        self.window.set_page_loading(self, False)
        self.threads = threads
        self._refilter()

    def _failed(self, exc):
        self.window.set_page_loading(self, False)
        if self.window.handle_gateway(exc, self.reload, self.site.name, banner=self.gate_banner):
            return
        self.error.show_error(exc)
        if not self.threads:
            self.stack.set_visible_child_name("error")
        elif not errors.is_offline(exc):      # offline: the banner already says it
            self.window.toast(_("Could not refresh: {error}").format(error=errors.describe(exc)))

    def _on_sort(self, act, value):
        act.set_state(value)
        self.sort = value.get_string()
        self.window.settings["catalog_sort"] = self.sort
        self._refilter()

    def _refilter(self):
        q = fold(self.search_entry.get_text().strip())
        hidden = self.window.storage.hidden_threads(self.site.key, self.board)
        fl = self.window.filters
        self.filter_results = {}
        items = []
        for t in self.threads:
            r = filters.match_thread(fl, self.site, t) if fl else None
            if r is not None:
                self.filter_results[t.id] = r
            if t.id in hidden or (r is not None and r.hide):
                continue
            items.append(t)
        self.hidden_count = len(self.threads) - len(items)
        if q:
            items = [t for t in items if q in fold(t.title)
                     or q in fold(plain_text(self.site.spans(t.op)))]
        key = {
            "replies": lambda t: -t.reply_count,
            "images": lambda t: -t.image_count,
            "newest": lambda t: -t.id,
            "oldest": lambda t: t.id,
        }.get(self.sort)
        if key is not None:
            items.sort(key=key)
        # stickies first, as on the sites, then threads pinned by a filter
        items.sort(key=lambda t: (not t.is_sticky, not (self.filter_results.get(t.id) and
                                                       self.filter_results[t.id].top)))
        self.store.splice(0, self.store.get_n_items(), [Boxed(t) for t in items])
        self.stack.set_visible_child_name(self.view_mode if items else "empty")
        sub = self.window.boards_by_name.get(self.board)
        base = f"{sub.title} · {self.site.name}" if sub is not None and sub.title else self.site.name
        if self.hidden_count:
            base += " · " + ngettext("{n} hidden", "{n} hidden", self.hidden_count).format(n=self.hidden_count)
        self.title_widget.set_subtitle(base)

    def _on_activate(self, _grid, pos):
        t = self.store.get_item(pos).value
        self.window.open_thread(self.site, self.board, t.id, preview=t)
