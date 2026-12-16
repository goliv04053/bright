# SPDX-License-Identifier: GPL-3.0-or-later
"""Quick board switcher (Ctrl+K), after Chance's board switcher.

A search dialog over the boards of every configured site. Results update as you
type and forgive small typos; Enter opens the selected board, Ctrl+Enter opens it
in a new tab. Board lists of other sites come from a cache that is refreshed in
the background, so results can keep arriving while the dialog is open.
"""
from __future__ import annotations

import re

from gi.repository import Adw, GLib, Gdk, Gtk

from .. import net
from ..boardindex import Entry, rank
from ..i18n import _
from ..models import Board
from .widgets import spinner

SEARCH_DELAY_MS = 350
_VALID_NAME = re.compile(r"^[A-Za-z0-9_]{2,40}$")


class _Row(Gtk.ListBoxRow):
    def __init__(self, window, entry: Entry, show_site: bool):
        super().__init__()
        self.entry = entry
        site = window.site_for(entry.site_key)
        board = entry.board
        name = site.format_board(board.name) if site else f"/{board.name}/"
        row = Adw.ActionRow(activatable=False, title_lines=1, subtitle_lines=1)
        row.set_title(GLib.markup_escape_text(name))
        if entry.synthetic:
            subtitle = _("Open this board")
        else:
            subtitle = board.title if board.title and board.title != name else ""
        if show_site:
            subtitle = f"{subtitle} · {entry.site_name}" if subtitle else entry.site_name
        row.set_subtitle(GLib.markup_escape_text(subtitle))
        if not board.is_worksafe:
            tag = Gtk.Label(label="18+", valign=Gtk.Align.CENTER)
            tag.add_css_class("bright-nsfw")
            row.add_suffix(tag)
        if entry.favorite is not None:
            star = Gtk.Image(icon_name="starred-symbolic", tooltip_text=_("Favorite"))
            star.update_property([Gtk.AccessibleProperty.LABEL], [_("Favorite")])
            row.add_suffix(star)
        self.set_child(row)
        label = f"{name}, {subtitle}" if subtitle else name
        self.update_property([Gtk.AccessibleProperty.LABEL], [label])


class BoardSwitcher(Adw.Dialog):
    def __init__(self, window):
        super().__init__(title=_("Go to Board"), content_width=460, content_height=560)
        self.window = window
        self._entries: dict[str, list[Entry]] = {}   # per site key
        self._found: dict[tuple[str, str], list[Board]] = {}  # (site, query) -> search results
        self._search_id = 0
        self._loading = 0

        tv = Adw.ToolbarView()
        header = Adw.HeaderBar()
        self.entry = Gtk.SearchEntry(placeholder_text=_("Search boards on all sites"), hexpand=True)
        self.entry.update_property([Gtk.AccessibleProperty.LABEL], [_("Search boards")])
        header.set_title_widget(self.entry)
        tv.add_top_bar(header)

        self.list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.BROWSE)
        self.list.add_css_class("navigation-sidebar")
        self.list.connect("row-activated", lambda _l, row: self._open(row.entry, False))
        scroller = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True, child=self.list)
        self.stack = Gtk.Stack()
        self.stack.add_named(scroller, "list")
        self.stack.add_named(Adw.StatusPage(icon_name="edit-find-symbolic", title=_("No Boards Found"),
                                            description=_("Try a different search")), "empty")
        self.stack.add_named(Adw.StatusPage(icon_name="view-list-symbolic", title=_("Go to Board"),
                                            description=_("Type the name or title of a board on any of "
                                                          "your sites")), "hint")
        tv.set_content(self.stack)
        self.spinner = spinner(16)
        self.spinner.set_visible(False)
        self.spinner.set_tooltip_text(_("Loading boards…"))
        header.pack_end(self.spinner)
        self.set_child(tv)

        self.entry.connect("search-changed", lambda *_: self._refresh())
        self.entry.connect("activate", lambda *_: self._activate_selected(False))
        self.entry.connect("stop-search", lambda *_: self.close())
        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", self._on_key)
        self.entry.add_controller(keys)
        self.set_focus(self.entry)

        self._load_sites()
        self._refresh()

    # --- data -------------------------------------------------------------
    def _site_keys(self):
        return [k for k in self.window.settings["site_order"] if self.window.site_for(k) is not None]

    def _load_sites(self):
        w = self.window
        uses = w.storage.board_uses()
        self._uses = uses
        site_use = {}
        for (site, _b), n in uses.items():
            site_use[site] = site_use.get(site, 0) + n
        keys = self._site_keys()
        current = w.site.key if w.site else None
        others = sorted((k for k in keys if k != current), key=lambda k: (-site_use.get(k, 0), keys.index(k)))
        self._site_rank = {k: i + 1 for i, k in enumerate(others)}
        if current:
            self._site_rank[current] = 0
        self._show_site = len(keys) > 1
        for key in keys:
            if key == current and w.boards:
                self._set_boards(key, w.boards)
                continue
            cached = w.storage.cached_boards(key)
            if cached:
                self._set_boards(key, cached)
            if not cached or key != current:
                self._fetch(key, quiet=bool(cached))

    def _fetch(self, key, quiet):
        site = self.window.site_for(key)
        self._busy(1)

        def ok(boards):
            self._busy(-1)
            self.window.storage.cache_boards(key, boards)
            self._set_boards(key, boards)
            self._refresh()

        def fail(_exc):
            self._busy(-1)

        net.submit(site.get_boards, callback=ok, error=fail)

    def _busy(self, delta):
        self._loading += delta
        self.spinner.set_visible(self._loading > 0)

    def _entry(self, key, board, synthetic=False):
        w = self.window
        favs = w.settings.favorites(key)
        site = w.site_for(key)
        return Entry(site_key=key, site_name=site.name, board=board,
                     favorite=favs.index(board.name) if board.name in favs else None,
                     uses=self._uses.get((key, board.name), 0), site_rank=self._site_rank.get(key, 99),
                     synthetic=synthetic)

    def _set_boards(self, key, boards):
        show_nsfw = self.window.settings["show_nsfw_boards"]
        favs = set(self.window.settings.favorites(key))
        self._entries[key] = [self._entry(key, b) for b in boards
                              if b.is_worksafe or show_nsfw or b.name in favs]

    def _candidates(self, query):
        out = [e for entries in self._entries.values() for e in entries]
        q = query.strip().strip("/")
        for key in self._site_keys():
            site = self.window.site_for(key)
            if not site.allows_any_board:
                continue
            known = {e.board.name.lower() for e in self._entries.get(key, [])}
            for b in self._found.get((key, q.lower()), []):
                if b.name.lower() not in known:
                    known.add(b.name.lower())
                    out.append(self._entry(key, b))
            # Boards seen before (favorites, history) even if no list has them
            seen = self.window.settings.favorites(key) + [n for (s, n) in self._uses if s == key]
            for name in seen:
                if name.lower() not in known:
                    known.add(name.lower())
                    out.append(self._entry(key, Board(name=name, title="")))
            if q and _VALID_NAME.match(q) and q.lower() not in known:
                out.append(self._entry(key, Board(name=q, title=""), synthetic=True))
        return out

    # --- results ----------------------------------------------------------
    def _refresh(self):
        query = self.entry.get_text()
        results = rank(self._candidates(query), query)
        self.list.remove_all()
        for e in results:
            self.list.append(_Row(self.window, e, self._show_site))
        first = self.list.get_row_at_index(0)
        if first is not None:
            self.list.select_row(first)
            self.stack.set_visible_child_name("list")
        else:
            self.stack.set_visible_child_name("empty" if query.strip() else "hint")
        self._schedule_search(query.strip().strip("/"))

    def _schedule_search(self, q):
        """Ask sites that open any board (Reddit) for matching boards, once the
        typing pauses."""
        if self._search_id:
            GLib.source_remove(self._search_id)
            self._search_id = 0
        if len(q) < 2:
            return
        keys = [k for k in self._site_keys() if self.window.site_for(k).allows_any_board
                and (k, q.lower()) not in self._found]
        if not keys:
            return

        def run():
            self._search_id = 0
            for key in keys:
                self._search(key, q)
            return False
        self._search_id = GLib.timeout_add(SEARCH_DELAY_MS, run)

    def _search(self, key, q):
        site = self.window.site_for(key)
        self._busy(1)

        def ok(boards):
            self._busy(-1)
            self._found[(key, q.lower())] = boards
            if self.entry.get_text().strip().strip("/").lower() == q.lower():
                self._refresh()

        def fail(_exc):
            self._busy(-1)
            self._found[(key, q.lower())] = []

        net.submit(site.search_boards, q, callback=ok, error=fail)

    # --- keys and opening ---------------------------------------------------
    def _move(self, step):
        row = self.list.get_selected_row()
        i = (row.get_index() if row else -1) + step
        target = self.list.get_row_at_index(max(0, i))
        if target is not None:
            self.list.select_row(target)
            target.grab_focus()
            self.entry.grab_focus_without_selecting()

    def _on_key(self, _ctl, keyval, _code, state):
        if keyval in (Gdk.KEY_Down, Gdk.KEY_KP_Down):
            self._move(1)
            return True
        if keyval in (Gdk.KEY_Up, Gdk.KEY_KP_Up):
            self._move(-1)
            return True
        if keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter) and state & (Gdk.ModifierType.CONTROL_MASK |
                                                                      Gdk.ModifierType.ALT_MASK):
            self._activate_selected(True)
            return True
        return False

    def _activate_selected(self, new_tab):
        row = self.list.get_selected_row()
        if row is not None:
            self._open(row.entry, new_tab)

    def _open(self, entry: Entry, new_tab: bool):
        w = self.window
        self.close()
        w.go_to_board(entry.site_key, entry.board.name, new_tab=new_tab)
