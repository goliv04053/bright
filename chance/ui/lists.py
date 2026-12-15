# SPDX-License-Identifier: GPL-3.0-or-later
"""Sidebar lists: watched threads, saved threads/posts and history
(lib/pages/saved.dart, lib/pages/history.dart)."""
from __future__ import annotations

from datetime import datetime, timezone
from html import escape

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gtk, Pango  # noqa: E402

from ..util import fold, relative_time  # noqa: E402
from . import images  # noqa: E402


def _ago(ts: float | None) -> str:
    if not ts:
        return ""
    return relative_time(datetime.fromtimestamp(ts, tz=timezone.utc))


class ThreadRow(Gtk.ListBoxRow):
    def __init__(self, window, st, subtitle: str, *, badge: str = "", on_remove=None, remove_label="Remover"):
        super().__init__()
        self.st = st
        box = Gtk.Box(spacing=10, margin_top=6, margin_bottom=6, margin_start=8, margin_end=4)
        pic = Gtk.Picture(content_fit=Gtk.ContentFit.COVER, can_shrink=True, width_request=44, height_request=44,
                          valign=Gtk.Align.CENTER)
        pic.add_css_class("chance-row-thumb")
        if st.thumb_url:
            images.set_picture(pic, st.thumb_url)
        box.append(pic)
        texts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, hexpand=True, valign=Gtk.Align.CENTER)
        title = st.title or st.excerpt or f"Thread {st.thread_id}"
        t = Gtk.Label(label=title, xalign=0, ellipsize=Pango.EllipsizeMode.END, lines=1)
        if st.dead:
            t.set_markup(f"<s>{escape(title)}</s>")
        texts.append(t)
        sub = Gtk.Label(label=subtitle, xalign=0, ellipsize=Pango.EllipsizeMode.END)
        sub.add_css_class("caption")
        sub.add_css_class("dim-label")
        texts.append(sub)
        box.append(texts)
        if badge:
            b = Gtk.Label(label=badge, valign=Gtk.Align.CENTER)
            b.add_css_class("chance-count")
            box.append(b)
        if on_remove:
            rm = Gtk.Button(icon_name="window-close-symbolic", valign=Gtk.Align.CENTER, tooltip_text=remove_label)
            rm.add_css_class("flat")
            rm.add_css_class("circular")
            rm.connect("clicked", lambda *_: on_remove(st))
            box.append(rm)
        self.set_child(box)


class SideList(Gtk.Box):
    """A searchable list of ThreadRows with an empty state."""

    def __init__(self, window, empty_icon, empty_title, empty_desc):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.window = window
        self.search = Gtk.SearchEntry(placeholder_text="Buscar", margin_start=8, margin_end=8, margin_bottom=6)
        self.search.connect("search-changed", lambda *_: self._search_changed())
        self.append(self.search)
        self.stack = Gtk.Stack(vexpand=True)
        self.listbox = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        self.listbox.add_css_class("navigation-sidebar")
        self.listbox.set_filter_func(self._filter)
        self.listbox.connect("row-activated", self._activated)
        sw = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        sw.set_child(self.listbox)
        self.stack.add_named(sw, "list")
        empty = Adw.StatusPage(icon_name=empty_icon, title=empty_title, description=empty_desc)
        empty.add_css_class("compact")
        self.stack.add_named(empty, "empty")
        none = Adw.StatusPage(icon_name="edit-find-symbolic", title="Nenhum resultado",
                              description="Tente outras palavras")
        none.add_css_class("compact")
        self.stack.add_named(none, "no-results")
        self.append(self.stack)
        self.footer = Gtk.Box(margin_start=8, margin_end=8, margin_top=4, margin_bottom=6)
        self.append(self.footer)

    def _filter(self, row):
        q = fold(self.search.get_text().strip())
        if not q:
            return True
        st = getattr(row, "st", None)
        text = getattr(row, "search_text", None) or \
            " ".join(filter(None, [st.title, st.excerpt, st.board, st.site, str(st.thread_id)]))
        return q in fold(text)

    def _search_changed(self):
        self.listbox.invalidate_filter()
        self._sync_stack()

    def _sync_stack(self):
        rows = []
        child = self.listbox.get_first_child()
        while child is not None:
            if isinstance(child, Gtk.ListBoxRow):
                rows.append(child)
            child = child.get_next_sibling()
        if not rows:
            self.stack.set_visible_child_name("empty")
        elif any(self._filter(r) for r in rows):
            self.stack.set_visible_child_name("list")
        else:
            self.stack.set_visible_child_name("no-results")

    def _activated(self, _lb, row):
        if hasattr(row, "on_activate"):
            row.on_activate()
        else:
            self.window.open_state(row.st)

    def set_rows(self, rows):
        self.listbox.remove_all()
        for r in rows:
            self.listbox.append(r)
        self._sync_stack()

    def board_label(self, key, board):
        site = self.window.site_for(key)
        return site.format_board(board) if site else f"/{board}/"

    def site_label(self, key):
        return self.window.settings["sites"].get(key, {}).get("name", key)


class WatchedList(SideList):
    def __init__(self, window):
        super().__init__(window, "alarm-symbolic", "Nenhuma thread vigiada",
                         "Use o botão do olho numa thread para ser avisado de respostas novas.")
        check = Gtk.Button(label="Verificar agora", hexpand=True)
        check.connect("clicked", lambda *_: window.app.watcher.check_now())
        self.footer.append(check)

    def refresh(self):
        s = self.window.storage
        rows = []
        for st in s.watched():
            parts = [self.board_label(st.site, st.board), self.site_label(st.site)]
            if st.dead:
                parts.append("morta")
            rows.append(ThreadRow(self.window, st, " · ".join(parts),
                                  badge=str(st.unseen) if st.unseen else "",
                                  on_remove=self._unwatch, remove_label="Parar de vigiar"))
        self.set_rows(rows)

    def _unwatch(self, st):
        self.window.unwatch(st.site, st.board, st.thread_id)


class SavedList(SideList):
    def __init__(self, window):
        super().__init__(window, "starred-symbolic", "Nada salvo ainda",
                         "Salve threads pela estrela no topo da thread e posts pelo menu do post. "
                         "Threads salvas continuam legíveis mesmo depois de apagadas no site.")

    def refresh(self):
        s = self.window.storage
        rows = []
        for st in s.saved_threads():
            rows.append(ThreadRow(self.window, st, f"{self.board_label(st.site, st.board)} · {self.site_label(st.site)} · "
                                                   f"salva {_ago(st.saved_at)}",
                                  on_remove=self._unsave, remove_label="Remover dos salvos"))
        posts = s.saved_posts()
        if posts:
            for site_key, post, saved_at in posts:
                row = Gtk.ListBoxRow()
                box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, margin_top=6, margin_bottom=6,
                              margin_start=10, margin_end=10)
                from ..spans import make_spans, plain_text
                text = plain_text(make_spans(post.text, post.board, post.thread_id, post.span_format)).strip()
                lbl = Gtk.Label(label=text or "(sem texto)", xalign=0, wrap=True, lines=3,
                                ellipsize=Pango.EllipsizeMode.END)
                sub = Gtk.Label(label=f"Post {post.id} · /{post.board}/ · {self.site_label(site_key)}", xalign=0)
                sub.add_css_class("caption")
                sub.add_css_class("dim-label")
                box.append(lbl)
                box.append(sub)
                row.set_child(box)
                row.search_text = text + f" {post.id} {post.board}"
                row.on_activate = (lambda sk=site_key, p=post:
                                   self.window.open_thread_by_key(sk, p.board, p.thread_id, p.id))
                rows.append(row)
        self.set_rows(rows)

    def _unsave(self, st):
        self.window.unsave(st.site, st.board, st.thread_id)


class HistoryList(SideList):
    def __init__(self, window):
        super().__init__(window, "document-open-recent-symbolic", "Histórico vazio",
                         "As threads que você abrir aparecem aqui.")
        clear = Gtk.Button(label="Limpar histórico", hexpand=True)
        clear.add_css_class("destructive-action")
        clear.connect("clicked", self._clear)
        self.footer.append(clear)

    def refresh(self):
        s = self.window.storage
        rows = [ThreadRow(self.window, st, f"{self.board_label(st.site, st.board)} · {self.site_label(st.site)} · {_ago(st.opened_at)}",
                          on_remove=self._remove,
                          remove_label="Tirar do histórico")
                for st in s.history()]
        self.set_rows(rows)

    def _remove(self, st):
        s = self.window.storage
        s.remove_from_history(st.site, st.board, st.thread_id)
        key = [(st.site, st.board, st.thread_id)]
        self.window.undo_toast("Thread tirada do histórico", lambda: s.restore_history(key))

    def _clear(self, *_):
        s = self.window.storage
        keys = s.clear_history()
        if keys:
            self.window.undo_toast("Histórico limpo", lambda: s.restore_history(keys))
