# SPDX-License-Identifier: GPL-3.0-or-later
"""Board catalog (lib/pages/board.dart): grid of thread cards."""
from __future__ import annotations

from html import escape

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk, Pango  # noqa: E402

from .. import filters, net  # noqa: E402
from ..models import AttachmentType  # noqa: E402
from ..spans import plain_text  # noqa: E402
from ..util import post_time  # noqa: E402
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
        from .. import settings as prefs
        width = int(prefs.get("card_width") or 190)
        self.set_size_request(width, -1)
        self.overlay = Gtk.Overlay()
        self.pic = Gtk.Picture(content_fit=Gtk.ContentFit.COVER, can_shrink=True,
                               height_request=round(width * 150 / 190))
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

    def bind(self, site, thread, fres=None, state=None):
        self.thread = thread
        if fres is not None and fres.highlight is not None:
            self.add_css_class("chance-filtered")
        else:
            self.remove_css_class("chance-filtered")
        op = thread.op
        a = thread.attachments[0] if thread.attachments else None
        link = ""
        if a is not None and not a.thumbnail_url:
            if a.type == AttachmentType.URL:
                link = f"🔗 {escape(a.filename or a.url)} · "
            else:
                link = "🎞 vídeo · " if a.type.is_video else ""
            a = None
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
        if state is not None and state.watched:
            b.append("👁")
        if state is not None and state.saved_at:
            b.append("★")
        self.badges.set_label(" ".join(b))
        self.badges.set_visible(bool(b))
        page = f" · pág. {thread.current_page}" if thread.current_page else ""
        if state is not None and state.post_count and state.opened_at:
            new = max(0, thread.reply_count + 1 - state.post_count)
            if new:
                page += f" · <b>{new} novas</b>"
        self.meta.set_markup(f"{link}<b>{thread.reply_count}</b> R · <b>{thread.image_count}</b> I{page} · "
                             f"{escape(post_time(thread.time))}")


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
        header.set_title_widget(self.title_widget)
        window.decorate_header(header)

        if site.supports_posting:
            new = Gtk.Button(icon_name="document-new-symbolic", tooltip_text="Nova thread (Ctrl+N)")
            new.connect("clicked", lambda *_: self.composer.toggle())
            header.pack_start(new)
        self.search_btn = Gtk.ToggleButton(icon_name="system-search-symbolic", tooltip_text="Buscar (Ctrl+F)")
        header.pack_end(self.search_btn)
        refresh = Gtk.Button(icon_name="view-refresh-symbolic", tooltip_text="Atualizar (F5)")
        refresh.connect("clicked", lambda *_: self.reload())
        header.pack_end(window.wide_only(refresh))

        sort_menu = Gio.Menu()
        sec = Gio.Menu()
        sec.append("Recarregar", "catalog.reload")
        sort_menu.append_section(None, sec)
        sec = Gio.Menu()
        for key, label in SORTS.items():
            sec.append(label, f"catalog.sort::{key}")
        sort_menu.append_section("Ordenar por", sec)
        header.pack_end(Gtk.MenuButton(icon_name="view-more-symbolic", menu_model=sort_menu,
                                       tooltip_text="Menu do catálogo"))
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
        tv.add_top_bar(header)

        self.search_bar = Gtk.SearchBar()
        self.search_entry = Gtk.SearchEntry(placeholder_text="Buscar no catálogo", hexpand=True)
        sbox = Gtk.Box(spacing=6)
        sbox.append(self.search_entry)
        if site.archives:
            arch = Gtk.Button(icon_name="document-open-recent-symbolic",
                              tooltip_text="Buscar nos arquivos (posts antigos e threads apagadas)")
            arch.connect("clicked", lambda *_: self.open_archive_search())
            sbox.append(arch)
        clamp = Adw.Clamp(maximum_size=560, child=sbox)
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
        factory.connect("setup", self._setup_card)
        factory.connect("bind", self._bind_card)
        self.grid = Gtk.GridView(model=Gtk.NoSelection(model=self.store), factory=factory,
                                 max_columns=12, min_columns=1, single_click_activate=True)
        self.grid.add_css_class("chance-catalog")
        self.grid.connect("activate", self._on_activate)
        sw = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        sw.set_child(self.grid)
        self.stack.add_named(sw, "grid")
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
        self.window.toast("Thread criada")
        self.reload()
        self.window.open_thread(self.site, receipt.board, receipt.thread_id)

    def _setup_card(self, _f, item):
        card = ThreadCard()
        click = Gtk.GestureClick(button=0)
        click.connect("pressed", self._card_pressed, card)
        card.add_controller(click)
        item.set_child(card)

    def _bind_card(self, _f, item):
        t = item.get_item().value
        st = self.window.storage.get(self.site.key, self.board, t.id)
        item.get_child().bind(self.site, t, self.filter_results.get(t.id), st)

    def _card_pressed(self, gesture, _n, x, y, card):
        button = gesture.get_current_button()
        if button == 2:
            gesture.set_state(Gtk.EventSequenceState.CLAIMED)
            self.window.open_thread(self.site, self.board, card.thread.id, preview=card.thread, new_tab=True)
        elif button == 3:
            gesture.set_state(Gtk.EventSequenceState.CLAIMED)
            self._card_menu(card, x, y)

    def _card_menu(self, card, x, y):
        t = card.thread
        st = self.window.storage.get(self.site.key, self.board, t.id)
        menu = Gio.Menu()
        menu.append("Abrir em nova aba", "card.new-tab")
        menu.append("Parar de vigiar" if st and st.watched else "Vigiar", "card.watch")
        menu.append("Remover dos salvos" if st and st.saved_at else "Salvar", "card.save")
        menu.append("Esconder thread", "card.hide")
        menu.append("Abrir no navegador", "card.web")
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
                       error=lambda e: self.window.toast(f"Erro: {e}"))

        add("watch", lambda: (self.window.storage.set_watched(self.site, t, False) if st and st.watched
                              else with_full_thread(lambda full: (self.window.storage.set_watched(
                                  self.site, full, True), self.window.toast("Vigiando a thread")))))
        add("save", lambda: (self.window.storage.set_saved(self.site, t, False) if st and st.saved_at
                             else with_full_thread(lambda full: (self.window.storage.set_saved(
                                 self.site, full, True), self.window.toast("Thread salva")))))

        def hide():
            self.window.storage.set_thread_hidden(self.site.key, self.board, t.id, True)
            toast = Adw.Toast(title="Thread escondida", button_label="Desfazer", timeout=5)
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
        if self.window.handle_gateway(exc, self.reload, self.site.name):
            return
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
        # stickies first, as on the sites, then threads pinned by a filter
        items.sort(key=lambda t: (not t.is_sticky, not (self.filter_results.get(t.id) and
                                                       self.filter_results[t.id].top)))
        self.store.splice(0, self.store.get_n_items(), [Boxed(t) for t in items])
        self.stack.set_visible_child_name("grid" if items else "empty")
        sub = self.window.boards_by_name.get(self.board)
        base = f"{sub.title} · {self.site.name}" if sub is not None and sub.title else self.site.name
        if self.hidden_count:
            base += f" · {self.hidden_count} escondidas"
        self.title_widget.set_subtitle(base)

    def _on_activate(self, _grid, pos):
        t = self.store.get_item(pos).value
        self.window.open_thread(self.site, self.board, t.id, preview=t)
