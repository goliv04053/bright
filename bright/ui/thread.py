# SPDX-License-Identifier: GPL-3.0-or-later
"""Thread page (lib/pages/thread.dart)."""
from __future__ import annotations

import re

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, GObject, Gtk, Pango  # noqa: E402

from .. import errors, filters, net, tree as treelib  # noqa: E402
from ..models import Thread  # noqa: E402
from ..spans import plain_text  # noqa: E402
from ..util import fold  # noqa: E402
from . import widgets  # noqa: E402
from .post import PostWidget  # noqa: E402
from ..i18n import _, ngettext  # noqa: E402


class Boxed(GObject.Object):
    def __init__(self, value, row=None):
        super().__init__()
        self.value = value
        self.row = row          # tree.Row in tree mode, else None


class ThreadContext:
    """Shared by every PostWidget of one thread page (and its popovers)."""

    def __init__(self, page: "ThreadPage"):
        self.page = page

    @property
    def site(self):
        return self.page.site

    @property
    def thread(self) -> Thread | None:
        return self.page.thread

    def open_attachment(self, attachment):
        self.page.window.open_attachment(attachment, self.page.thread, page=self.page)

    def on_link(self, uri: str, widget: Gtk.Widget):
        if uri.startswith("quote:"):
            board, thread_id, post_id = uri[6:].split("/")
            thread_id, post_id = int(thread_id), int(post_id)
            t = self.thread
            if t is not None and board == t.board and thread_id in (0, t.id):
                post = t.post_by_id(post_id)
                if post is not None:
                    self.popover_posts([post], widget)
                    return
            if thread_id:
                self.page.window.open_thread(self.site, board, thread_id, post_id)
            return
        if uri.startswith("post:"):
            self.page.quote_post(int(uri[5:]), widget)
            return
        Gtk.UriLauncher.new(uri).launch(self.page.window, None, None, None)

    @property
    def first_new_id(self):
        return self.page.first_new_id

    def hidden_reason(self, post):
        page = self.page
        if post.id in page.revealed:
            return None
        if post.id in page.hidden_posts:
            return _("hidden by you")
        r = page.filter_results.get(post.id)
        if r is not None and (r.hide or r.collapse):
            return r.reason
        return None

    @property
    def you_ids(self):
        return self.page.you_ids

    def filter_result(self, post):
        return self.page.filter_results.get(post.id)

    def reveal(self, post):
        self.page.revealed.add(post.id)
        self.page.rebind_post(post.id)

    def toggle_collapse(self, row):
        self.page.toggle_collapse(row.path)

    def post_menu(self, post, widget, x, y):
        self.page.show_post_menu(post, widget, x, y)

    def show_replies(self, post, widget):
        t = self.thread
        if t is None:
            return
        replies = [p for p in (t.post_by_id(i) for i in post.replied_by) if p is not None]
        self.popover_posts(replies, widget)

    def popover_posts(self, posts, widget):
        pop = Gtk.Popover()
        pop.set_parent(widget)
        pop.add_css_class("bright-quote-popover")
        sw = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER,
                                propagate_natural_height=True, max_content_height=520,
                                propagate_natural_width=False)
        sw.set_size_request(min(560, max(320, self.page.get_width() - 80)), -1)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        for i, p in enumerate(posts):
            if i:
                box.append(Gtk.Separator())
            box.append(PostWidget(self, p, in_popover=True))
        sw.set_child(box)
        pop.set_child(sw)
        pop.connect("closed", lambda p: GLib.idle_add(p.unparent))
        pop.popup()


class ThreadPage(Adw.NavigationPage):
    def __init__(self, window, site, board: str, thread_id: int, highlight: int | None = None,
                 preview: Thread | None = None):
        super().__init__(title=f"{site.format_board(board)} {thread_id}", tag=f"thread-{site.key}-{board}-{thread_id}")
        self.window = window
        self.site = site
        self.board = board
        self.thread_id = thread_id
        self.highlight = highlight
        self.thread: Thread | None = None
        self.full_loaded = False
        self.offline = False
        self.revealed: set[int] = set()
        self.hidden_posts: set[int] = set()
        self.filter_results = {}
        self.first_new_id = None
        st = window.storage.get(site.key, board, thread_id)
        self.prior_seen = st.last_seen_post if st else None
        self._auto_timer = None
        self._auto_reload = False
        self.ctx = ThreadContext(self)
        # Tree layout (Chance's tree mode), remembered per thread
        self._tree_key = f"tree:{site.key}/{board}/{thread_id}"
        tstate = window.storage.get_value(self._tree_key) or {}
        self.use_tree = site.has_comment_tree or tstate.get("tree", window.settings["thread_layout"] == "tree")
        self.collapsed: set[tuple[int, ...]] = {tuple(c) for c in tstate.get("collapsed", [])}
        self._collapse_initialised = "collapsed" in tstate
        self.tree_boundary = None
        self.tree = None

        tv = Adw.ToolbarView()
        header = Adw.HeaderBar()
        self.title_widget = Adw.WindowTitle(title=self.get_title(), subtitle=site.name)
        header.set_title_widget(self.title_widget)
        window.decorate_header(header)
        refresh = Gtk.Button(icon_name="view-refresh-symbolic", tooltip_text=_("Refresh (F5)"))
        refresh.connect("clicked", lambda *_: self.reload())
        header.pack_end(window.wide_only(refresh))
        menu = Gio.Menu()
        sec = Gio.Menu()
        if not site.has_comment_tree:
            sec.append(_("Show as Tree"), "thread.tree")
            menu.append_section(None, sec)
            sec = Gio.Menu()
        sec.append(_("Search in Thread"), "thread.search")
        sec.append(_("Reload"), "thread.reload")
        sec.append(_("Save or Remove From Saved"), "thread.save")
        menu.append_section(None, sec)
        sec = Gio.Menu()
        sec.append(_("Open in Browser"), "thread.open-web")
        sec.append(_("Copy Link"), "thread.copy-link")
        sec.append(_("Go to the End"), "thread.bottom")
        menu.append_section(None, sec)
        header.pack_end(Gtk.MenuButton(icon_name="view-more-symbolic", menu_model=menu,
                                       tooltip_text=_("Thread menu")))
        self.save_btn = Gtk.ToggleButton(icon_name="non-starred-symbolic", tooltip_text=_("Save thread (Ctrl+D)"))
        self._save_handler = self.save_btn.connect("toggled", self._on_save_toggled)
        header.pack_end(window.wide_only(self.save_btn))
        self.search_btn = Gtk.ToggleButton(icon_name="system-search-symbolic", tooltip_text=_("Search in thread (Ctrl+F)"))
        header.pack_start(window.wide_only(self.search_btn))
        self.watch_btn = Gtk.ToggleButton(icon_name="alarm-symbolic", tooltip_text=_("Watch thread"))
        self._watch_handler = self.watch_btn.connect("toggled", self._on_watch_toggled)
        header.pack_end(self.watch_btn)
        self.composer = None
        tv.add_top_bar(header)
        self.gate_banner = window.page_banners(tv, lambda: self.reload())
        self.state_banner = Adw.Banner()
        tv.add_top_bar(self.state_banner)
        tv.add_top_bar(self._build_search())
        self.you_ids = window.storage.you_ids(site.key, board, thread_id)

        group = Gio.SimpleActionGroup()
        for name, cb in (("reply", lambda *_args: self.composer and self.composer.toggle()),
                         ("open-web", self._open_web), ("copy-link", self._copy_link),
                         ("bottom", self._bottom), ("reload", lambda *_args: self.reload()),
                         ("media", lambda *_args: self._media()),
                         ("search", lambda *_args: self.start_search()),
                         ("find-next", lambda *_args: self.find_step(1)),
                         ("find-previous", lambda *_args: self.find_step(-1)),
                         ("save", lambda *_args: self.save_btn.set_active(not self.save_btn.get_active()))):
            act = Gio.SimpleAction.new(name, None)
            act.connect("activate", cb)
            group.add_action(act)
        tree_act = Gio.SimpleAction.new_stateful("tree", None, GLib.Variant.new_boolean(self.use_tree))
        tree_act.connect("change-state", self._on_tree_toggled)
        group.add_action(tree_act)
        self.insert_action_group("thread", group)
        sc = Gtk.ShortcutController()
        sc.add_shortcut(Gtk.Shortcut.new(Gtk.ShortcutTrigger.parse_string("F5"),
                                         Gtk.NamedAction.new("thread.reload")))
        sc.add_shortcut(Gtk.Shortcut.new(Gtk.ShortcutTrigger.parse_string("<Control>r"),
                                         Gtk.NamedAction.new("thread.reload")))
        sc.add_shortcut(Gtk.Shortcut.new(Gtk.ShortcutTrigger.parse_string("<Shift><Control>m"),
                                         Gtk.NamedAction.new("thread.media")))
        sc.add_shortcut(Gtk.Shortcut.new(Gtk.ShortcutTrigger.parse_string("<Control>d"),
                                         Gtk.NamedAction.new("thread.save")))
        sc.add_shortcut(Gtk.Shortcut.new(Gtk.ShortcutTrigger.parse_string("<Control>e"),
                                         Gtk.NamedAction.new("thread.reply")))
        sc.add_shortcut(Gtk.Shortcut.new(Gtk.ShortcutTrigger.parse_string("<Control>f"),
                                         Gtk.NamedAction.new("thread.search")))
        sc.add_shortcut(Gtk.Shortcut.new(Gtk.ShortcutTrigger.parse_string("<Control>g"),
                                         Gtk.NamedAction.new("thread.find-next")))
        sc.add_shortcut(Gtk.Shortcut.new(Gtk.ShortcutTrigger.parse_string("<Shift><Control>g"),
                                         Gtk.NamedAction.new("thread.find-previous")))
        self.add_controller(sc)
        widgets.add_text_zoom(self, window.app)

        self.stack = Gtk.Stack()
        self.spinner = widgets.spinner()
        self.stack.add_named(self.spinner, "loading")
        self.error = widgets.error_page(_("Could not open the thread"), self.reload, lambda: self.window)
        self.stack.add_named(self.error, "error")

        self.store = Gio.ListStore(item_type=Boxed)
        factory = Gtk.SignalListItemFactory()
        factory.connect("setup", self._setup)
        factory.connect("bind", self._bind)
        self.list = Gtk.ListView(model=Gtk.NoSelection(model=self.store), factory=factory)
        self.list.add_css_class("bright-thread")
        self.list.set_show_separators(True)
        self.list.update_property([Gtk.AccessibleProperty.LABEL], [_("Thread posts")])
        menu_keys = Gtk.ShortcutController()
        for trig in ("<Shift>F10", "Menu"):
            menu_keys.add_shortcut(Gtk.Shortcut.new(Gtk.ShortcutTrigger.parse_string(trig),
                                                    Gtk.CallbackAction.new(self._menu_key)))
        self.list.add_controller(menu_keys)
        self.scroller = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        self.scroller.set_child(Adw.ClampScrollable(maximum_size=1100, tightening_threshold=900,
                                                    child=self.list))
        self.stack.add_named(self.scroller, "posts")

        self.status = Gtk.Label(xalign=1)
        self.status.add_css_class("caption")
        self.status.add_css_class("dim-label")
        self.status.set_ellipsize(Pango.EllipsizeMode.END)
        bottom = Gtk.Box(margin_start=12, margin_end=12, margin_top=4, margin_bottom=4, spacing=8)
        if site.supports_posting:
            reply = Gtk.Button(tooltip_text=_("Reply (Ctrl+E)"))
            reply.set_child(Adw.ButtonContent(icon_name="mail-reply-sender-symbolic", label=_("Reply")))
            reply.add_css_class("flat")
            reply.connect("clicked", lambda *_: self.composer.toggle())
            bottom.append(reply)
            self.reply_btn = reply
        bottom.append(self.status)
        self.status.set_hexpand(True)
        media = Gtk.Button(tooltip_text=_("Thread media (Shift+Ctrl+M)"))
        media.set_child(Adw.ButtonContent(icon_name="view-grid-symbolic", label=_("Media")))
        media.add_css_class("flat")
        media.connect("clicked", lambda *_: self._media())
        bottom.append(media)
        if site.supports_posting:
            from .composer import Composer
            self.composer = Composer(window, site, board, thread_id, self._posted)
            tv.add_bottom_bar(self.composer.revealer)
            if self.composer.has_draft():
                self.composer.revealer.set_reveal_child(True)
        tv.add_bottom_bar(bottom)

        tv.set_content(self.stack)
        self.set_child(tv)
        self.hidden_posts = window.storage.hidden_posts(site.key, board, thread_id)
        self._sync_toggles()
        self.connect("shown", lambda *_: self._start_auto())
        self.connect("hiding", lambda *_: self._stop_auto())
        if preview is not None:
            self.thread = preview
            self.site.finish_thread(preview)
            self._fill(preview)
        self.reload()

    # --- list items ------------------------------------------------------
    def _setup(self, _f, item):
        item.set_child(PostWidget(self.ctx))

    def _bind(self, _f, item):
        w: PostWidget = item.get_child()
        boxed = item.get_item()
        post = boxed.value
        w.bind(post, boxed.row)
        if self.highlight == post.id:
            w.add_css_class("bright-highlight")
        else:
            w.remove_css_class("bright-highlight")

    # --- loading ---------------------------------------------------------
    def reload(self, auto=False):
        self._auto_reload = auto
        if self.thread is None:
            self.stack.set_visible_child_name("loading")
        self.status.set_label(_("Updating…"))
        self.window.set_page_loading(self, True)
        if self.thread is not None and self.thread.archive_name:
            net.submit(self.site.get_archived_thread, self.board, self.thread_id,
                       callback=self._loaded_archive, error=self._failed)
            return
        net.submit(self.site.get_thread, self.board, self.thread_id,
                   callback=self._loaded, error=self._failed)

    def _loaded(self, thread: Thread):
        self.window.set_page_loading(self, False)
        old = len(self.thread.posts) if (self.thread and self.full_loaded) else 0
        first = not self.full_loaded
        self.full_loaded = True
        self.offline = False
        # Tree mode: replies that arrive by the automatic refresh wait below the tree;
        # a manual refresh sorts them in (Chance: "New posts inserted at bottom")
        if self._auto_reload and self.thread is not None and self.window.settings["tree_new_at_bottom"]:
            if self.tree_boundary is None:
                self.tree_boundary = max((p.id for p in self.thread.posts), default=None)
        else:
            self.tree_boundary = None
        self.thread = thread
        if first and self.prior_seen and not self.highlight:
            new = [p for p in thread.posts if p.id > self.prior_seen]
            if new:
                self.first_new_id = new[0].id
        self._fill(thread)
        new = len(thread.posts) - old
        if old and new > 0:
            self.window.page_has_news(self)
        self.status.set_label(ngettext("{n} reply", "{n} replies", thread.reply_count).format(n=thread.reply_count)
                              + " · " + ngettext("{n} image", "{n} images", thread.image_count).format(
                                  n=thread.image_count)
                              + (" · " + ngettext("{n} new", "{n} new", new).format(n=new)
                                 if old and new > 0 else ""))
        target = self.highlight if first and self.highlight else (self.first_new_id if first else None)
        if getattr(self, "pending_scroll", None) and thread.post_by_id(self.pending_scroll) is not None:
            target, self.pending_scroll = self.pending_scroll, None
        if target:
            i = self._reveal(target)
            if i is not None:
                GLib.idle_add(lambda i=i: (self._scroll_index(i), False)[1])
        self.window.on_thread_seen(self.site, thread)
        self._sync_toggles()
        self._sync_state_banner(thread)

    def _loaded_archive(self, thread):
        thread.is_archived = True
        self.offline = True
        self._stop_auto()
        self._loaded(thread)
        if getattr(self, "reply_btn", None) is not None:
            self.reply_btn.set_visible(False)     # the thread is gone from the site
        self.title_widget.set_subtitle(_("{site} · archive {archive}").format(site=self.site.name, archive=thread.archive_name))
        self._sync_state_banner(thread)

    def _compute_filters(self, thread):
        fl = self.window.filters
        self.filter_results = {}
        if not fl:
            return
        for p in thread.posts:
            r = filters.match_post(fl, self.site, p, thread.id)
            if r is not None:
                self.filter_results[p.id] = r
        # hideReplies: also hide posts that quote a hidden post
        hidden_ids = {pid for pid, r in self.filter_results.items() if r.hide and r.hide_replies}
        if hidden_ids:
            for p in thread.posts:
                if p.id not in self.filter_results and hidden_ids & set(p.quotes):
                    self.filter_results[p.id] = filters.FilterResult(hide=True, reason=_("reply to a filtered post"))

    def apply_filters(self):
        if self.thread is not None:
            self._fill(self.thread)

    def rebind_post(self, post_id):
        if self.thread is None:
            return
        for i in range(self.store.get_n_items()):
            b = self.store.get_item(i)
            if b.value.id == post_id:
                self.store.splice(i, 1, [Boxed(b.value, b.row)])

    # --- tree layout ---------------------------------------------------------
    def _rows(self, thread):
        if not self.use_tree:
            return [Boxed(p) for p in thread.posts]
        s = self.window.settings
        self.tree = treelib.build(thread, replies_to_op_top_level=s["tree_replies_to_op_top_level"],
                                  boundary=self.tree_boundary)
        if not self._collapse_initialised:
            self._collapse_initialised = True
            if s["tree_hide_nested"] and not self.site.has_comment_tree:
                self.collapsed = treelib.initially_collapsed(self.tree)
        extra = [p for p in thread.posts if p.id <= 0]   # page markers of forum threads
        return [Boxed(r.post, r) for r in treelib.rows(self.tree, self.collapsed)] + [Boxed(p) for p in extra]

    def _save_tree_state(self):
        self.window.storage.set_value(self._tree_key, {"tree": self.use_tree,
                                                       "collapsed": [list(c) for c in sorted(self.collapsed)]})

    def _on_tree_toggled(self, action, value):
        action.set_state(value)
        self.use_tree = value.get_boolean()
        self._save_tree_state()
        if self.thread is not None:
            self._fill(self.thread)

    def toggle_collapse(self, path):
        """Collapse or expand the replies under one post of the tree."""
        idx = None
        for i in range(self.store.get_n_items()):
            row = self.store.get_item(i).row
            if row is not None and row.path == path:
                idx = i
                break
        if idx is None or self.tree is None:
            return
        row = self.store.get_item(idx).row
        if path in self.collapsed:
            self.collapsed.discard(path)
            kids = [Boxed(r.post, r) for r in treelib.rows(self.tree, self.collapsed, start=path)]
            row.collapsed = False
            self.store.splice(idx, 1, [Boxed(row.post, row)] + kids)
        else:
            self.collapsed.add(path)
            n = 0
            while idx + 1 + n < self.store.get_n_items():
                r = self.store.get_item(idx + 1 + n).row
                if r is None or r.path[:len(path)] != path:
                    break
                n += 1
            row.collapsed = True
            self.store.splice(idx, 1 + n, [Boxed(row.post, row)])
        self._save_tree_state()

    def _store_index(self, post_id):
        for i in range(self.store.get_n_items()):
            if self.store.get_item(i).value.id == post_id:
                return i
        return None

    def _reveal(self, post_id):
        """The row of post_id, expanding the branches that hide it in tree mode."""
        i = self._store_index(post_id)
        if i is not None or not self.use_tree or self.tree is None:
            return i
        for r in treelib.rows(self.tree):
            if r.post.id == post_id:
                before = set(self.collapsed)
                self.collapsed -= {r.path[:k] for k in range(1, len(r.path))}
                if self.collapsed != before:
                    self._save_tree_state()
                    self._fill(self.thread)
                return self._store_index(post_id)
        return None

    def _fill(self, thread: Thread):
        self._compute_filters(thread)
        title = thread.title or self._op_excerpt(thread)
        if title:
            self.title_widget.set_title(title)
            self.set_title(title)
        n = self.store.get_n_items()
        items = self._rows(thread)
        self.store.splice(0, n, items)
        self.stack.set_visible_child_name("posts")
        if hasattr(self, "search_entry") and self.search_entry.get_text().strip():
            # keep the current match after a refresh, and count new posts
            current = self.matches[self.match_index] if 0 <= self.match_index < len(self.matches) else None
            q = fold(self.search_entry.get_text().strip())
            self.matches = [p.id for p in thread.posts if q in self._post_text(p)]
            self.match_index = self.matches.index(current) if current in self.matches else -1
            self._sync_matches_ui()

    def _op_excerpt(self, thread):
        """Threads without a subject are named by the start of the OP's text
        (the most useful part first, as the tab title gets cut)."""
        if not thread.posts:
            return ""
        try:
            text = plain_text(self.site.spans(thread.op))
        except Exception:
            return ""
        text = " ".join(text.split())
        return text[:60].rstrip() + ("…" if len(text) > 60 else "")

    def _failed(self, exc):
        self.window.set_page_loading(self, False)
        if self.window.handle_gateway(exc, self.reload, self.site.name, banner=self.gate_banner):
            self.status.set_label("")
            return
        if isinstance(exc, net.HTTPError) and exc.status == 404 and not getattr(self, "_archive_tried", False) \
                and self.site.archives:
            self._archive_tried = True
            self.status.set_label(_("The thread is gone from the site; searching the archives…"))
            net.submit(self.site.get_archived_thread, self.board, self.thread_id,
                       callback=self._loaded_archive, error=self._failed)
            return
        if isinstance(exc, net.HTTPError) and exc.status == 404:
            if self.window.storage.get(self.site.key, self.board, self.thread_id):
                self.window.storage.mark_dead(self.site.key, self.board, self.thread_id)
            self._stop_auto()
            if self.thread is not None:
                self.offline = True
                self._show_state(_("The thread was deleted on the site; this is the saved copy"))
                self.status.set_label("")
                return
            self.error.set_title(_("The thread no longer exists"))
        if self.thread is None:
            self.error.show_error(exc)
            self.stack.set_visible_child_name("error")
            self.status.set_label("")
            return
        if errors.is_offline(exc):
            self.status.set_label("")     # the "no connection" banner says it
            return
        self.status.set_label(_("Could not refresh: {error}").format(error=errors.describe(exc)))

    def _show_state(self, text):
        """Banner for a lasting state of the thread (HIG Banners)."""
        self.state_banner.set_title(text)
        self.state_banner.set_revealed(bool(text))

    def _sync_state_banner(self, thread):
        if self.offline and thread.archive_name:
            self._show_state(_("The thread is gone from the site; this is the copy from the {archive} archive").format(archive=thread.archive_name))
        elif thread.is_archived:
            self._show_state(_("Archived thread; read only"))
        elif thread.is_locked:
            self._show_state(_("Locked thread; replies are closed"))
        else:
            self._show_state("")

    # --- saved / watched ------------------------------------------------
    def _sync_toggles(self):
        st = self.window.storage.get(self.site.key, self.board, self.thread_id)
        saved = bool(st and st.saved_at)
        watched = bool(st and st.watched)
        with self.save_btn.handler_block(self._save_handler):
            self.save_btn.set_active(saved)
        with self.watch_btn.handler_block(self._watch_handler):
            self.watch_btn.set_active(watched)
        self.save_btn.set_icon_name("starred-symbolic" if saved else "non-starred-symbolic")
        self.save_btn.set_tooltip_text(_("Remove from saved (Ctrl+D)") if saved else _("Save thread (Ctrl+D)"))
        self.watch_btn.set_tooltip_text(_("Stop Watching") if watched else _("Watch thread"))
        enabled = self.thread is not None
        self.save_btn.set_sensitive(enabled)
        self.watch_btn.set_sensitive(enabled and not self.offline)

    def _on_save_toggled(self, btn):
        if self.thread is None:
            return
        on = btn.get_active()
        if on:
            self.window.storage.set_saved(self.site, self.thread, True)
            self.window.toast(_("Thread saved"))
        else:
            self.window.unsave(self.site.key, self.board, self.thread_id)
        self._sync_toggles()

    def _on_watch_toggled(self, btn):
        if self.thread is None:
            return
        on = btn.get_active()
        if on:
            self.window.storage.set_watched(self.site, self.thread, True)
            self.window.toast(_("Watching the thread"))
        else:
            self.window.unwatch(self.site.key, self.board, self.thread_id)
        self._sync_toggles()

    def on_storage_changed(self, what):
        if what in ("watch", "saved"):
            self._sync_toggles()
        elif what == "you":
            new = self.window.storage.you_ids(self.site.key, self.board, self.thread_id)
            if new != self.you_ids:
                self.you_ids = new
                self.apply_filters()
        elif what == "hidden":
            new = self.window.storage.hidden_posts(self.site.key, self.board, self.thread_id)
            if new != self.hidden_posts:
                self.hidden_posts = new
                self.apply_filters()

    # --- auto update ----------------------------------------------------
    def _start_auto(self):
        self._stop_auto()
        secs = int(self.window.settings.data.get("thread_autoupdate_seconds", 60))
        if secs > 0 and not self.offline:
            self._auto_timer = GLib.timeout_add_seconds(secs, self._auto_tick)

    def _stop_auto(self):
        if self._auto_timer:
            GLib.source_remove(self._auto_timer)
            self._auto_timer = None

    def _auto_tick(self):
        if self.offline or self.thread is None or self.thread.is_archived:
            self._auto_timer = None
            return False
        self.reload(auto=True)
        return True

    # --- post menu ------------------------------------------------------
    def show_post_menu(self, post, widget, x, y):
        storage = self.window.storage
        menu = Gio.Menu()
        sec = Gio.Menu()
        if self.composer is not None:
            sec.append(_("Reply"), "post.reply")
            sel = self._selected_text(widget)
            if sel:
                sec.append(_("Quote the Selected Text"), "post.quote-sel")
        if post.id in self.you_ids and hasattr(self.site, "delete_post"):
            sec.append(_("Delete My Post…"), "post.delete")
        if sec.get_n_items():
            menu.append_section(None, sec)
        sec = Gio.Menu()
        sec.append(_("Copy Text"), "post.copy-text")
        sec.append(_("Copy Link"), "post.copy-link")
        sec.append(_("Open in Browser"), "post.open-web")
        menu.append_section(None, sec)
        sec = Gio.Menu()
        saved = storage.is_post_saved(self.site.key, post.board, post.id)
        sec.append(_("Remove From Saved") if saved else _("Save Post"), "post.save")
        sec.append(_("Hide Post"), "post.hide")
        menu.append_section(None, sec)
        sec = Gio.Menu()
        if post.poster_id:
            sec.append(_("Filter ID {id}").format(id=post.poster_id), "post.filter-id")
            sec.append(_("Highlight ID {id}").format(id=post.poster_id), "post.highlight-id")
        if post.trip:
            sec.append(_("Filter Trip {trip}").format(trip=post.trip), "post.filter-trip")
        if post.attachments and post.attachments[0].md5:
            sec.append(_("Filter This Image (md5)"), "post.filter-md5")
        if sec.get_n_items():
            menu.append_section(_("Filters"), sec)

        group = Gio.SimpleActionGroup()

        def add(name, cb):
            a = Gio.SimpleAction.new(name, None)
            a.connect("activate", lambda *_: cb())
            group.add_action(a)

        add("reply", lambda: self.composer.insert_quote(post.id))
        add("quote-sel", lambda: self.composer.insert_quote(post.id, self._selected_text(widget)))
        add("delete", lambda: self._delete_post(post))
        add("copy-text", lambda: self._clip(plain_text(self.site.spans(post)), _("Text copied")))
        add("copy-link", lambda: self.copy_post_link(post.id))
        add("open-web", lambda: Gtk.UriLauncher.new(self.site.web_url(post.board, post.thread_id, post.id))
            .launch(self.window, None, None, None))

        def toggle_save():
            storage.set_post_saved(self.site.key, post, not saved)
            self.window.toast(_("Post removed from saved") if saved else _("Post saved"))
        add("save", toggle_save)

        def hide():
            self.revealed.discard(post.id)
            storage.set_post_hidden(self.site.key, post.board, post.thread_id, post.id, True)
            self.hidden_posts.add(post.id)
            self.rebind_post(post.id)
            toast = Adw.Toast(title=_("Post hidden"), button_label=_("Undo"), timeout=5)
            toast.connect("button-clicked", lambda *_: (
                storage.set_post_hidden(self.site.key, post.board, post.thread_id, post.id, False),
                self.hidden_posts.discard(post.id), self.rebind_post(post.id)))
            self.window.toasts.add_toast(toast)
        add("hide", hide)
        esc = lambda s: re.escape(s).replace("/", "\\/")  # noqa: E731
        add("filter-id", lambda: self.window.add_filter(f"ID {post.poster_id}/^{esc(post.poster_id)}$/;"
                                                        f"type:posterID;boards:{self.site.key}/{post.board}"))
        add("highlight-id", lambda: self.window.add_filter(f"ID {post.poster_id}/^{esc(post.poster_id)}$/;"
                                                           f"type:posterID;highlight;"
                                                           f"boards:{self.site.key}/{post.board}"))
        add("filter-trip", lambda: self.window.add_filter(f"Trip/^{esc(post.trip or '')}$/;type:trip"))
        add("filter-md5", lambda: self.window.add_filter(
            _("Image") + f"/^{esc(post.attachments[0].md5)}$/;type:md5"))

        pop = Gtk.PopoverMenu.new_from_model(menu)
        pop.insert_action_group("post", group)
        pop.set_parent(widget)
        rect = Gdk.Rectangle()
        rect.x, rect.y, rect.width, rect.height = int(x), int(y), 1, 1
        pop.set_pointing_to(rect)
        pop.set_has_arrow(False)
        pop.connect("closed", lambda p: GLib.idle_add(p.unparent))
        pop.popup()

    # --- posting ---------------------------------------------------------
    @staticmethod
    def _selected_text(widget):
        body = getattr(widget, "body", None)
        if body is None:
            return None
        ok, start, end = body.get_selection_bounds()
        if not ok or start == end:
            return None
        return body.get_text()[start:end]

    def quote_post(self, post_id, widget=None):
        """Clicking "Nº" quotes the post in the reply box, like Chance."""
        if self.composer is None:
            self.copy_post_link(post_id)
            return
        w = widget
        while w is not None and not hasattr(w, "body"):
            w = w.get_parent()
        self.composer.insert_quote(post_id, self._selected_text(w) if w else None)

    def _posted(self, receipt):
        self.you_ids.add(receipt.post_id)
        self.highlight = receipt.post_id
        self.window.toast(_("Post sent"))
        if self.window.settings.data.get("watch_on_post", True) and self.thread is not None:
            st = self.window.storage.get(self.site.key, self.board, self.thread_id)
            if not (st and st.watched):
                self.window.storage.set_watched(self.site, self.thread, True)
        self.pending_scroll = receipt.post_id
        self.reload()

    def _delete_post(self, post):
        dlg = Adw.AlertDialog(heading=_("Delete Your Post?"), body=_("Post No. {id} will be deleted from the site").format(id=post.id))
        dlg.add_response("cancel", _("Cancel"))
        dlg.set_close_response("cancel")
        if post.attachments:
            dlg.add_response("file", _("Only the File"))
        dlg.add_response("delete", _("Delete"))
        dlg.set_response_appearance("delete", Adw.ResponseAppearance.DESTRUCTIVE)

        def done(_d, resp):
            if resp not in ("delete", "file"):
                return
            pw = self.window.storage.you_password(self.site.key, post.board, post.id)
            net.submit(self.site.delete_post, post.board, post.thread_id, post.id, pw, resp == "file",
                       callback=lambda _r: (self.window.toast(_("Post deleted")), self.reload()),
                       error=lambda e: self.window.toast(_("Could not delete: {error}").format(error=errors.describe(e))))
        dlg.connect("response", done)
        dlg.present(self.window)

    # --- actions ---------------------------------------------------------
    def _open_web(self, *_):
        Gtk.UriLauncher.new(self.site.web_url(self.board, self.thread_id)).launch(self.window, None, None, None)

    def _copy_link(self, *_):
        self._clip(self.site.web_url(self.board, self.thread_id))

    def copy_post_link(self, post_id):
        self._clip(self.site.web_url(self.board, self.thread_id, post_id))

    def _clip(self, text, msg=_("Link copied")):
        Gdk.Display.get_default().get_clipboard().set(text)
        self.window.toast(msg)

    def _menu_key(self, *_):
        row = self.list.get_focus_child()
        w = row.get_first_child() if row is not None else None
        if isinstance(w, PostWidget):
            w.open_menu_from_keyboard()
            return True
        return False

    # --- search inside the thread ----------------------------------------------
    def _build_search(self):
        self.matches: list[int] = []
        self.match_index = -1
        self.search_bar = Gtk.SearchBar()
        self.search_entry = Gtk.SearchEntry(placeholder_text=_("Search in thread…"), hexpand=True)
        self.search_entry.update_property([Gtk.AccessibleProperty.LABEL], [_("Search in Thread")])
        self.match_label = Gtk.Label(width_chars=8)
        self.match_label.add_css_class("dim-label")
        self.match_label.add_css_class("numeric")
        prev = Gtk.Button(icon_name="go-up-symbolic", tooltip_text=_("Previous (Shift+Ctrl+G)"))
        prev.connect("clicked", lambda *_: self.find_step(-1))
        nxt = Gtk.Button(icon_name="go-down-symbolic", tooltip_text=_("Next (Ctrl+G)"))
        nxt.connect("clicked", lambda *_: self.find_step(1))
        self.find_buttons = (prev, nxt)
        nav = Gtk.Box()
        nav.add_css_class("linked")
        nav.append(prev)
        nav.append(nxt)
        box = Gtk.Box(spacing=6)
        box.append(self.search_entry)
        box.append(self.match_label)
        box.append(nav)
        self.search_bar.set_child(Adw.Clamp(maximum_size=560, child=box))
        self.search_bar.connect_entry(self.search_entry)
        self.search_btn.bind_property("active", self.search_bar, "search-mode-enabled",
                                      GObject.BindingFlags.BIDIRECTIONAL)
        self.search_entry.connect("search-changed", lambda *_: self._search_changed())
        self.search_entry.connect("activate", lambda *_: self.find_step(1))
        self.search_entry.connect("next-match", lambda *_: self.find_step(1))
        self.search_entry.connect("previous-match", lambda *_: self.find_step(-1))
        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", self._search_key)
        self.search_entry.add_controller(keys)
        self.search_bar.connect("notify::search-mode-enabled", self._search_mode_changed)
        self._sync_matches_ui()
        return self.search_bar

    def _search_key(self, _ctl, keyval, _code, state):
        if keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter) and state & Gdk.ModifierType.SHIFT_MASK:
            self.find_step(-1)
            return True
        return False

    def _search_mode_changed(self, *_):
        if not self.search_bar.get_search_mode():
            self.search_entry.set_text("")

    def start_search(self):
        self.search_bar.set_search_mode(True)
        self.search_entry.grab_focus()
        self.search_entry.select_region(0, -1)

    def _post_text(self, post):
        cached = getattr(post, "_bright_fold", None)
        if cached is not None:
            return cached
        try:
            body = plain_text(self.site.spans(post))
        except Exception:
            body = post.text or ""
        text = fold(" ".join(filter(None, [post.name, post.poster_id, str(post.id),
                                           getattr(post, "subject", None) or "", body])))
        try:
            post._bright_fold = text
        except AttributeError:
            pass
        return text

    def _search_changed(self):
        q = fold(self.search_entry.get_text().strip())
        self.matches = []
        if q and self.thread is not None:
            self.matches = [p.id for p in self.thread.posts if q in self._post_text(p)]
        self.match_index = -1
        if self.matches:
            self.find_step(1)
        else:
            self._sync_matches_ui()

    def find_step(self, delta):
        if not self.matches:
            if self.search_entry.get_text().strip() and not self.search_bar.get_search_mode():
                self.search_bar.set_search_mode(True)
            return
        self.match_index = (self.match_index + delta) % len(self.matches)
        self.scroll_to_post(self.matches[self.match_index])
        self._sync_matches_ui()

    def _sync_matches_ui(self):
        q = self.search_entry.get_text().strip()
        if not q:
            text = ""
        elif not self.matches:
            text = _("None")
        else:
            text = _("{current} of {total}").format(current=self.match_index + 1, total=len(self.matches))
        self.match_label.set_label(text)
        for b in self.find_buttons:
            b.set_sensitive(len(self.matches) > 1)
        if q and not self.matches:
            self.search_entry.add_css_class("error")
        else:
            self.search_entry.remove_css_class("error")

    def _media(self):
        if self.thread is not None:
            self.window.open_attachment(None, self.thread, page=self, grid=True)

    def scroll_to_post(self, post_id):
        if self.thread is None:
            return
        i = self._reveal(post_id)
        if i is None:
            return
        old = self.highlight
        self.highlight = post_id
        # re-emit so the rows rebind with the new highlight
        if old is not None and old != post_id:
            self.rebind_post(old)
        self.rebind_post(post_id)
        self._scroll_index(i)

    def _scroll_index(self, i):
        # ListView estimates heights of rows it has not measured yet, so scroll
        # again once the rows around the target have been laid out.
        self.list.scroll_to(i, Gtk.ListScrollFlags.FOCUS, None)
        GLib.timeout_add(80, lambda: (self.list.scroll_to(i, Gtk.ListScrollFlags.FOCUS, None), False)[1])
        GLib.timeout_add(250, lambda: (self.list.scroll_to(i, Gtk.ListScrollFlags.FOCUS, None), False)[1])

    def _bottom(self, *_):
        n = self.store.get_n_items()
        if n:
            self.list.scroll_to(n - 1, Gtk.ListScrollFlags.NONE, None)
