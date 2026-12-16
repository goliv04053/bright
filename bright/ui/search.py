# SPDX-License-Identifier: GPL-3.0-or-later
"""Archive search (lib/pages/search_query.dart + search.dart)."""
from __future__ import annotations

from html import escape

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, GLib, Gtk, Pango  # noqa: E402

from .. import errors, net  # noqa: E402
from ..models import Thread  # noqa: E402
from ..sites.archives import SearchQuery  # noqa: E402
from ..spans import plain_text  # noqa: E402
from ..util import post_time  # noqa: E402
from . import images, widgets  # noqa: E402
from ..i18n import _, ngettext  # noqa: E402


class ResultRow(Gtk.ListBoxRow):
    def __init__(self, archive, item):
        super().__init__()
        self.item = item
        post = item.op if isinstance(item, Thread) else item
        self.post = post
        box = Gtk.Box(spacing=10, margin_top=8, margin_bottom=8, margin_start=10, margin_end=10)
        if post.attachments:
            pic = Gtk.Picture(content_fit=Gtk.ContentFit.COVER, can_shrink=True, width_request=64,
                              height_request=64, valign=Gtk.Align.START)
            pic.add_css_class("bright-row-thumb")
            pic.set_overflow(Gtk.Overflow.HIDDEN)
            images.set_picture(pic, post.attachments[0].thumbnail_url)
            box.append(pic)
        texts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3, hexpand=True)
        head = [f"<b>/{escape(post.board)}/</b>", escape(post.name or "Anonymous"),
                f"Nº {post.id}", escape(post_time(post.time))]
        if isinstance(item, Thread):
            head.insert(1, '<span foreground="#3584e4">thread</span>')
            if item.title:
                head.insert(2, f"<b>{escape(item.title)}</b>")
        h = Gtk.Label(xalign=0, ellipsize=Pango.EllipsizeMode.END)
        h.set_markup("  ".join(head))
        h.add_css_class("caption")
        texts.append(h)
        body = plain_text(archive.spans(post)).strip()
        b = Gtk.Label(label=body[:400] or _("(no text)"), xalign=0, wrap=True, lines=4,
                      ellipsize=Pango.EllipsizeMode.END, wrap_mode=Pango.WrapMode.WORD_CHAR)
        texts.append(b)
        box.append(texts)
        self.set_child(box)


class ArchiveSearchPage(Adw.NavigationPage):
    def __init__(self, window, site, board: str | None, text: str = ""):
        super().__init__(title=_("Search the Archives"), tag=f"search-{site.key}")
        self.window = window
        self.site = site
        self.board = board
        self.page = 1
        self.max_page = 1
        self.archive_index = 0

        tv = Adw.ToolbarView()
        header = Adw.HeaderBar()
        self.wtitle = Adw.WindowTitle(title=_("Search the Archives"), subtitle=site.name)
        header.set_title_widget(self.wtitle)
        tv.add_top_bar(header)

        form = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, margin_start=12, margin_end=12,
                       margin_top=6, margin_bottom=6)
        row = Gtk.Box(spacing=6)
        self.entry = Gtk.SearchEntry(placeholder_text=_("Text, or leave it empty and use the filters"), hexpand=True)
        self.entry.set_text(text)
        self.entry.connect("activate", lambda *_: self.search(1))
        row.append(self.entry)
        go = Gtk.Button(label=_("Search"))
        go.add_css_class("suggested-action")
        go.connect("clicked", lambda *_: self.search(1))
        row.append(go)
        form.append(row)
        opts = Gtk.Box(spacing=8)
        self.only_board = Gtk.CheckButton(label=_("Only in {board}").format(board=site.format_board(board)) if board else _("All boards"),
                                          active=bool(board), sensitive=bool(board))
        opts.append(self.only_board)
        self.only_ops = Gtk.CheckButton(label=_("Only threads"))
        opts.append(self.only_ops)
        self.media = Gtk.DropDown.new_from_strings([_("With or without media"), _("Only with media"), _("Only text")])
        opts.append(self.media)
        self.oldest = Gtk.CheckButton(label=_("Oldest first"))
        opts.append(self.oldest)
        names = [a.name for a in site.archives]
        self.archive_dd = Gtk.DropDown.new_from_strings(names or [_("(no archives)")])
        self.archive_dd.set_tooltip_text(_("Archive"))
        opts.append(self.archive_dd)
        form.append(opts)
        tv.add_top_bar(form)

        self.stack = Gtk.Stack()
        self.status = Adw.StatusPage(icon_name="system-search-symbolic", title=_("Archive search"),
                                     description=_("Finds old posts and threads that are already gone from the site"))
        self.stack.add_named(self.status, "status")
        self.stack.add_named(widgets.spinner(), "loading")
        self.list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        self.list.add_css_class("boxed-list")
        self.list.connect("row-activated", self._open)
        sw = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        sw.set_child(Adw.Clamp(maximum_size=900, child=self.list, margin_top=8, margin_bottom=8,
                               margin_start=8, margin_end=8))
        self.stack.add_named(sw, "results")
        tv.set_content(self.stack)

        bottom = Gtk.Box(spacing=6, margin_start=12, margin_end=12, margin_top=4, margin_bottom=4)
        self.prev_btn = Gtk.Button(icon_name="go-previous-symbolic", tooltip_text=_("Previous page"), sensitive=False)
        self.prev_btn.connect("clicked", lambda *_: self.search(self.page - 1))
        self.next_btn = Gtk.Button(icon_name="go-next-symbolic", tooltip_text=_("Next page"), sensitive=False)
        self.next_btn.connect("clicked", lambda *_: self.search(self.page + 1))
        self.info = Gtk.Label(hexpand=True)
        self.info.add_css_class("caption")
        self.info.add_css_class("dim-label")
        for w in (self.prev_btn, self.info, self.next_btn):
            bottom.append(w)
        tv.add_bottom_bar(bottom)
        self.set_child(tv)
        if text:
            GLib.idle_add(lambda: (self.search(1), False)[1])

    @property
    def archive(self):
        i = self.archive_dd.get_selected()
        return self.site.archives[i] if 0 <= i < len(self.site.archives) else None

    def query(self) -> SearchQuery:
        media = self.media.get_selected()
        return SearchQuery(text=self.entry.get_text().strip(),
                           boards=[self.board] if self.board and self.only_board.get_active() else [],
                           only_ops=self.only_ops.get_active(),
                           with_media={0: None, 1: True, 2: False}[media],
                           oldest_first=self.oldest.get_active())

    def search(self, page):
        arch = self.archive
        if arch is None:
            return
        self.stack.set_visible_child_name("loading")
        self.info.set_label(_("Searching…"))
        net.submit(arch.search, self.query(), page, callback=self._done, error=self._fail)

    def _done(self, res):
        self.page, self.max_page = res.page, res.max_page
        while (r := self.list.get_row_at_index(0)) is not None:
            self.list.remove(r)
        for item in res.results:
            self.list.append(ResultRow(res.archive, item))
        if not res.results:
            self.status.set_title(_("Nothing found"))
            self.status.set_description(_("Try other words or another archive"))
            self.stack.set_visible_child_name("status")
        else:
            self.stack.set_visible_child_name("results")
        total = ngettext("{n} result", "{n} results", res.count).format(n=res.count) + " · " if res.count >= 0 else ""
        self.info.set_label(total + _("page {page} of {pages}").format(page=res.page, pages=res.max_page)
                            + f" · {res.archive.name}")
        self.prev_btn.set_sensitive(res.page > 1)
        self.next_btn.set_sensitive(res.page < res.max_page)

    def _fail(self, exc):
        if self.window.handle_gateway(exc, lambda: self.search(self.page), self.archive.name):
            return
        self.status.set_title(_("The search failed"))
        self.status.set_description(errors.describe(exc))
        self.stack.set_visible_child_name("status")
        self.info.set_label("")

    def _open(self, _lb, row):
        p = row.post
        tid = p.thread_id or p.id
        self.window.open_thread(self.site, p.board, tid, None if p.id == tid else p.id)
