# SPDX-License-Identifier: GPL-3.0-or-later
"""Thread page (lib/pages/thread.dart)."""
from __future__ import annotations

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, GObject, Gtk  # noqa: E402

from .. import net  # noqa: E402
from ..models import Thread  # noqa: E402
from .post import PostWidget  # noqa: E402


class Boxed(GObject.Object):
    def __init__(self, value):
        super().__init__()
        self.value = value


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
            self.page.copy_post_link(int(uri[5:]))
            return
        Gtk.UriLauncher.new(uri).launch(self.page.window, None, None, None)

    def show_replies(self, post, widget):
        t = self.thread
        if t is None:
            return
        replies = [p for p in (t.post_by_id(i) for i in post.replied_by) if p is not None]
        self.popover_posts(replies, widget)

    def popover_posts(self, posts, widget):
        pop = Gtk.Popover()
        pop.set_parent(widget)
        pop.add_css_class("chance-quote-popover")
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
        self.ctx = ThreadContext(self)

        tv = Adw.ToolbarView()
        header = Adw.HeaderBar()
        self.title_widget = Adw.WindowTitle(title=self.get_title(), subtitle=site.name)
        header.set_title_widget(self.title_widget)
        refresh = Gtk.Button(icon_name="view-refresh-symbolic", tooltip_text="Atualizar (F5)")
        refresh.connect("clicked", lambda *_: self.reload())
        header.pack_end(refresh)
        menu = Gio.Menu()
        menu.append("Abrir no navegador", "thread.open-web")
        menu.append("Copiar link", "thread.copy-link")
        menu.append("Ir para o fim", "thread.bottom")
        header.pack_end(Gtk.MenuButton(icon_name="view-more-symbolic", menu_model=menu,
                                       tooltip_text="Mais opções"))
        media = Gtk.Button(icon_name="view-grid-symbolic", tooltip_text="Mídia da thread (Ctrl+G)")
        media.connect("clicked", lambda *_: self._media())
        header.pack_end(media)
        tv.add_top_bar(header)

        group = Gio.SimpleActionGroup()
        for name, cb in (("open-web", self._open_web), ("copy-link", self._copy_link),
                         ("bottom", self._bottom), ("reload", lambda *_: self.reload()),
                         ("media", lambda *_: self._media())):
            act = Gio.SimpleAction.new(name, None)
            act.connect("activate", cb)
            group.add_action(act)
        self.insert_action_group("thread", group)
        sc = Gtk.ShortcutController()
        sc.add_shortcut(Gtk.Shortcut.new(Gtk.ShortcutTrigger.parse_string("F5"),
                                         Gtk.NamedAction.new("thread.reload")))
        sc.add_shortcut(Gtk.Shortcut.new(Gtk.ShortcutTrigger.parse_string("<Control>r"),
                                         Gtk.NamedAction.new("thread.reload")))
        sc.add_shortcut(Gtk.Shortcut.new(Gtk.ShortcutTrigger.parse_string("<Control>g"),
                                         Gtk.NamedAction.new("thread.media")))
        self.add_controller(sc)

        self.stack = Gtk.Stack()
        self.spinner = Gtk.Spinner(spinning=True, halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER,
                                   width_request=32, height_request=32)
        self.stack.add_named(self.spinner, "loading")
        self.error = Adw.StatusPage(icon_name="dialog-error-symbolic", title="Não foi possível abrir a thread")
        retry = Gtk.Button(label="Tentar de novo", halign=Gtk.Align.CENTER)
        retry.add_css_class("pill")
        retry.add_css_class("suggested-action")
        retry.connect("clicked", lambda *_: self.reload())
        self.error.set_child(retry)
        self.stack.add_named(self.error, "error")

        self.store = Gio.ListStore(item_type=Boxed)
        factory = Gtk.SignalListItemFactory()
        factory.connect("setup", self._setup)
        factory.connect("bind", self._bind)
        self.list = Gtk.ListView(model=Gtk.NoSelection(model=self.store), factory=factory)
        self.list.add_css_class("chance-thread")
        self.list.set_show_separators(True)
        self.scroller = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        self.scroller.set_child(Adw.ClampScrollable(maximum_size=1100, tightening_threshold=900,
                                                    child=self.list))
        self.stack.add_named(self.scroller, "posts")

        self.status = Gtk.Label(xalign=1)
        self.status.add_css_class("caption")
        self.status.add_css_class("dim-label")
        bottom = Gtk.Box(margin_start=12, margin_end=12, margin_top=4, margin_bottom=4)
        bottom.append(self.status)
        self.status.set_hexpand(True)
        tv.add_bottom_bar(bottom)

        tv.set_content(self.stack)
        self.set_child(tv)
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
        post = item.get_item().value
        w.bind(post)
        if self.highlight == post.id:
            w.add_css_class("chance-highlight")
        else:
            w.remove_css_class("chance-highlight")

    # --- loading ---------------------------------------------------------
    def reload(self):
        if self.thread is None:
            self.stack.set_visible_child_name("loading")
        self.status.set_label("Atualizando…")
        net.submit(self.site.get_thread, self.board, self.thread_id,
                   callback=self._loaded, error=self._failed)

    def _loaded(self, thread: Thread):
        old = len(self.thread.posts) if (self.thread and self.full_loaded) else 0
        self.full_loaded = True
        first = self.thread is None or self.store.get_n_items() <= 1
        self.thread = thread
        self._fill(thread)
        new = len(thread.posts) - old
        self.status.set_label(f"{thread.reply_count} respostas · {thread.image_count} imagens"
                              + (f" · {new} novas" if old and new > 0 else ""))
        if first and self.highlight:
            for i, p in enumerate(thread.posts):
                if p.id == self.highlight:
                    GLib.idle_add(lambda i=i: (self._scroll_index(i), False)[1])
                    break
        self.window.on_thread_seen(self.site, thread)

    def _fill(self, thread: Thread):
        if thread.title:
            self.title_widget.set_title(thread.title)
        n = self.store.get_n_items()
        items = [Boxed(p) for p in thread.posts]
        self.store.splice(0, n, items)
        self.stack.set_visible_child_name("posts")

    def _failed(self, exc):
        if isinstance(exc, net.HTTPError) and exc.status == 404:
            msg = "A thread não existe mais (404)."
        else:
            msg = str(exc)
        if self.thread is None:
            self.error.set_description(msg)
            self.stack.set_visible_child_name("error")
        self.status.set_label(f"Erro: {msg}")

    # --- actions ---------------------------------------------------------
    def _open_web(self, *_):
        Gtk.UriLauncher.new(self.site.web_url(self.board, self.thread_id)).launch(self.window, None, None, None)

    def _copy_link(self, *_):
        self._clip(self.site.web_url(self.board, self.thread_id))

    def copy_post_link(self, post_id):
        self._clip(self.site.web_url(self.board, self.thread_id, post_id))

    def _clip(self, text):
        Gdk.Display.get_default().get_clipboard().set(text)
        self.window.toast("Link copiado")

    def _media(self):
        if self.thread is not None:
            self.window.open_attachment(None, self.thread, page=self, grid=True)

    def scroll_to_post(self, post_id):
        if self.thread is None:
            return
        ids = [p.id for p in self.thread.posts]
        if post_id not in ids:
            return
        old = self.highlight
        self.highlight = post_id
        i = ids.index(post_id)
        # re-emit so the rows rebind with the new highlight
        if old in ids:
            j = ids.index(old)
            self.store.splice(j, 1, [Boxed(self.thread.posts[j])])
        self.store.splice(i, 1, [Boxed(self.thread.posts[i])])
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
