# SPDX-License-Identifier: GPL-3.0-or-later
"""Reply / new-thread box (Chance's ReplyBox, lib/widgets/reply_box.dart).

Sits at the bottom of a thread or catalog page inside a revealer. Handles the
draft (saved as you type), attachments with spoiler, native posting through
Site.submit_post, captchas (4chan's own one in captcha4.py), and the web-posting fallback.
"""
from __future__ import annotations

from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, GObject, Gtk, Pango  # noqa: E402

from .. import net  # noqa: E402
from ..posting import (CaptchaNeeded, Chan4Captcha, DraftFile, DraftPost, GridCaptcha, ImageCaptcha,  # noqa: E402
                       PostFailed, TextQuestion, WebPostingRequired)
from . import webpost  # noqa: E402
from ..i18n import _, ngettext  # noqa: E402

IMAGE_EXT = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".avif"}


def _human(n: int) -> str:
    from ..util import human_size
    return human_size(n)


class FileChip(Gtk.Box):
    """One attachment: thumbnail, name, size, spoiler toggle and remove button."""

    def __init__(self, composer: "Composer", f: DraftFile):
        super().__init__(spacing=6, margin_end=6)
        self.add_css_class("card")
        self.add_css_class("bright-file-chip")
        self.f = f
        pic = Gtk.Image(icon_name="video-x-generic-symbolic", pixel_size=48)
        if Path(f.path).suffix.lower() in IMAGE_EXT:
            try:
                pic.set_from_paintable(Gdk.Texture.new_from_filename(f.path))
            except GLib.Error:
                pass
        self.append(pic)
        info = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER)
        name = Gtk.Label(label=f.send_name, xalign=0, max_width_chars=18,
                         ellipsize=Pango.EllipsizeMode.MIDDLE)
        info.append(name)
        try:
            size = _human(Path(f.path).stat().st_size)
        except OSError:
            size = _("file is gone")
        lbl = Gtk.Label(label=size, xalign=0)
        lbl.add_css_class("caption")
        lbl.add_css_class("dim-label")
        info.append(lbl)
        self.append(info)
        spoil = Gtk.ToggleButton(icon_name="view-conceal-symbolic", active=f.spoiler, valign=Gtk.Align.CENTER,
                                 tooltip_text=_("Mark as spoiler"))
        spoil.add_css_class("flat")
        spoil.connect("toggled", lambda b: (setattr(f, "spoiler", b.get_active()), composer._changed()))
        self.append(spoil)
        rm = Gtk.Button(icon_name="window-close-symbolic", valign=Gtk.Align.CENTER, tooltip_text=_("Remove"))
        rm.add_css_class("flat")
        rm.add_css_class("circular")
        rm.connect("clicked", lambda *_: composer.remove_file(f))
        self.append(rm)


class Composer(Gtk.Box):
    """`on_posted(receipt)` is called on the main thread after a successful post."""

    def __init__(self, window, site, board: str, thread_id: int | None, on_posted):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=6,
                         margin_start=8, margin_end=8, margin_top=6, margin_bottom=6)
        self.add_css_class("bright-composer")
        self.window = window
        self.site = site
        self.board = board
        self.thread_id = thread_id
        self.on_posted = on_posted
        self.files: list[DraftFile] = []
        self.sending = False
        self._save_timer = None
        self._loading = False
        b = window.boards_by_name.get(board) if hasattr(window, "boards_by_name") else None
        self.max_files = (b.files_per_post if b and b.files_per_post else None) or \
            getattr(site, "files_per_post", None) or 1
        self.max_size = (b.max_image_size_bytes if b else None) or getattr(site, "max_upload", None)

        # --- error banner -------------------------------------------------
        self.error = Gtk.Label(xalign=0, wrap=True, visible=False, selectable=True)
        self.error.add_css_class("error")
        self.append(self.error)

        # --- name / options / subject ---------------------------------------
        self.options_box = Gtk.Box(spacing=6, visible=thread_id is None)
        self.name = Gtk.Entry(placeholder_text=_("Name (Anonymous)"), hexpand=True, width_chars=6)
        self.name.set_text(window.settings.data.get("post_name", ""))
        self.opts = Gtk.Entry(placeholder_text=_("Options (sage…)"), hexpand=True, width_chars=6)
        self.subject = Gtk.Entry(placeholder_text=_("Subject"), hexpand=True, width_chars=6,
                                 visible=thread_id is None)
        for e in (self.name, self.opts, self.subject):
            self.options_box.append(e)
            e.connect("changed", lambda *_: self._changed())
        self.append(self.options_box)

        # --- text ------------------------------------------------------------
        self.text = Gtk.TextView(wrap_mode=Gtk.WrapMode.WORD_CHAR, accepts_tab=False,
                                 top_margin=8, bottom_margin=8, left_margin=8, right_margin=8)
        self.text.add_css_class("bright-composer-text")
        self.text.get_buffer().connect("changed", lambda *_: self._changed())
        self.text.update_property([Gtk.AccessibleProperty.LABEL], [_("Post text")])
        sw = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, propagate_natural_height=True,
                                min_content_height=72, max_content_height=260)
        sw.set_child(self.text)
        sw.add_css_class("card")
        self.append(sw)

        # --- files -------------------------------------------------------------
        self.files_box = Gtk.Box(visible=False)
        files_sw = Gtk.ScrolledWindow(vscrollbar_policy=Gtk.PolicyType.NEVER, propagate_natural_height=True)
        files_sw.set_child(self.files_box)
        self.append(files_sw)

        # --- bottom row ----------------------------------------------------------
        row = Gtk.Box(spacing=6)
        attach = Gtk.Button(icon_name="mail-attachment-symbolic", tooltip_text=_("Attach a file"))
        attach.add_css_class("flat")
        attach.connect("clicked", lambda *_: self.pick_files())
        row.append(attach)
        self.more = Gtk.ToggleButton(icon_name="document-properties-symbolic",
                                     tooltip_text=_("Name and options"), active=thread_id is None)
        self.more.add_css_class("flat")
        self.more.bind_property("active", self.options_box, "visible",
                                GObject.BindingFlags.SYNC_CREATE)
        row.append(self.more)
        self.count = Gtk.Label(hexpand=True, xalign=0, ellipsize=Pango.EllipsizeMode.END)
        self.count.add_css_class("caption")
        self.count.add_css_class("dim-label")
        row.append(self.count)
        self.spinner = Gtk.Spinner()
        row.append(self.spinner)
        close = Gtk.Button(icon_name="go-down-symbolic", tooltip_text=_("Close (Esc). The draft is kept"))
        close.add_css_class("flat")
        close.connect("clicked", lambda *_: self.hide())
        row.append(close)
        self.send_btn = Gtk.Button(label=_("Reply") if thread_id else _("Create Thread"),
                                   tooltip_text=_("Send (Ctrl+Enter)"))
        self.send_btn.add_css_class("suggested-action")
        self.send_btn.connect("clicked", lambda *_: self.send())
        row.append(self.send_btn)
        self.append(row)

        sc = Gtk.ShortcutController(scope=Gtk.ShortcutScope.LOCAL)
        sc.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        for trig in ("<Control>Return", "<Control>KP_Enter"):
            sc.add_shortcut(Gtk.Shortcut.new(Gtk.ShortcutTrigger.parse_string(trig),
                                             Gtk.CallbackAction.new(lambda *_: (self.send(), True)[1])))
        sc.add_shortcut(Gtk.Shortcut.new(Gtk.ShortcutTrigger.parse_string("Escape"),
                                         Gtk.CallbackAction.new(lambda *_: (self.hide(), True)[1])))
        self.add_controller(sc)

        drop = Gtk.DropTarget.new(Gdk.FileList, Gdk.DragAction.COPY)
        drop.connect("drop", self._on_drop)
        self.add_controller(drop)

        self.revealer = Gtk.Revealer(transition_type=Gtk.RevealerTransitionType.SLIDE_UP, child=self)
        self.revealer.add_css_class("bright-composer-revealer")
        self._load_draft()
        self._update_count()

    # --- showing / hiding ---------------------------------------------------
    @property
    def shown(self) -> bool:
        return self.revealer.get_reveal_child()

    def show(self):
        self.revealer.set_reveal_child(True)
        GLib.idle_add(lambda: (self.text.grab_focus(), False)[1])

    def hide(self):
        self._save_now()
        self.revealer.set_reveal_child(False)

    def toggle(self):
        self.hide() if self.shown else self.show()

    # --- text helpers --------------------------------------------------------
    def get_text(self) -> str:
        buf = self.text.get_buffer()
        return buf.get_text(buf.get_start_iter(), buf.get_end_iter(), False)

    def set_text(self, s: str):
        self.text.get_buffer().set_text(s)

    def insert_quote(self, post_id: int, selected: str | None = None):
        """Tapping a post number in Chance adds >>id to the reply."""
        buf = self.text.get_buffer()
        cur = self.get_text()
        add = f">>{post_id}\n"
        if selected:
            add += "".join(f">{line}\n" for line in selected.strip().splitlines())
        if cur and not cur.endswith("\n"):
            add = "\n" + add
        buf.insert(buf.get_end_iter(), add)
        self.show()
        GLib.idle_add(lambda: (buf.place_cursor(buf.get_end_iter()), False)[1])

    # --- files -----------------------------------------------------------------
    def pick_files(self):
        dlg = Gtk.FileDialog(title=_("Attach a file"), modal=True)
        flt = Gtk.FileFilter(name=_("Images and videos"))
        for m in ("image/*", "video/webm", "video/mp4", "audio/mpeg", "application/pdf"):
            flt.add_mime_type(m)
        filters = Gio.ListStore(item_type=Gtk.FileFilter)
        filters.append(flt)
        dlg.set_filters(filters)
        if self.max_files > 1:
            dlg.open_multiple(self.window, None, self._picked_many)
        else:
            dlg.open(self.window, None, self._picked_one)

    def _picked_one(self, dlg, res):
        try:
            f = dlg.open_finish(res)
        except GLib.Error:
            return
        if f and f.get_path():
            self.add_files([f.get_path()])

    def _picked_many(self, dlg, res):
        try:
            lst = dlg.open_multiple_finish(res)
        except GLib.Error:
            return
        self.add_files([lst.get_item(i).get_path() for i in range(lst.get_n_items()) if lst.get_item(i).get_path()])

    def _on_drop(self, _t, value, _x, _y):
        paths = [f.get_path() for f in value.get_files() if f.get_path()]
        self.add_files(paths)
        return bool(paths)

    def add_files(self, paths):
        msgs = []
        for p in paths:
            if self.max_files == 1:
                self.files.clear()
            elif len(self.files) >= self.max_files:
                msgs.append(ngettext("This board takes at most {n} file per post", "This board takes at most {n} files per post", self.max_files).format(n=self.max_files))
                break
            try:
                size = Path(p).stat().st_size
            except OSError:
                continue
            if self.max_size and size > self.max_size:
                msgs.append(_("{file} is {size}; the limit is {limit}").format(file=Path(p).name, size=_human(size), limit=_human(self.max_size)))
                continue
            self.files.append(DraftFile(p))
        self._rebuild_files()
        self._changed()
        self._error(" ".join(msgs) if msgs else None)
        if paths:
            self.show()

    def remove_file(self, f):
        self.files = [x for x in self.files if x is not f]
        self._rebuild_files()
        self._changed()

    def _rebuild_files(self):
        while (c := self.files_box.get_first_child()) is not None:
            self.files_box.remove(c)
        for f in self.files:
            self.files_box.append(FileChip(self, f))
        self.files_box.set_visible(bool(self.files))

    # --- draft -------------------------------------------------------------------
    def draft(self) -> DraftPost:
        return DraftPost(board=self.board, thread_id=self.thread_id, text=self.get_text(),
                         name=self.name.get_text().strip(), options=self.opts.get_text().strip(),
                         subject=self.subject.get_text().strip() if self.thread_id is None else "",
                         files=list(self.files))

    def _load_draft(self):
        d = self.window.storage.load_draft(self.site.key, self.board, self.thread_id)
        if d is None:
            return
        self._loading = True
        self.set_text(d.text)
        if d.subject:
            self.subject.set_text(d.subject)
        if d.options:
            self.opts.set_text(d.options)
        self.files = [f for f in d.files if Path(f.path).exists()]
        self._rebuild_files()
        self._loading = False

    def has_draft(self) -> bool:
        return bool(self.get_text().strip() or self.files)

    def _changed(self):
        self._update_count()
        if self._loading:
            return
        if self._save_timer:
            GLib.source_remove(self._save_timer)
        self._save_timer = GLib.timeout_add(800, self._save_now)

    def _save_now(self):
        if self._save_timer:
            GLib.source_remove(self._save_timer)
            self._save_timer = None
        self.window.storage.save_draft(self.site.key, self.draft())
        return False

    def _update_count(self):
        n = len(self.get_text())
        parts = [ngettext("{n} character", "{n} characters", n).format(n=n)] if n else []
        if self.files:
            parts.append(ngettext("{n} attachment", "{n} attachments", len(self.files)).format(n=len(self.files)))
        self.count.set_label(" · ".join(parts))

    # --- sending -------------------------------------------------------------------
    def _error(self, msg):
        self.error.set_label(msg or "")
        self.error.set_visible(bool(msg))

    def _busy(self, on: bool):
        self.sending = on
        self.spinner.set_spinning(on)
        self.send_btn.set_sensitive(not on)
        self.text.set_editable(not on)

    def send(self, answers=None):
        if self.sending:
            return
        d = self.draft()
        if not d.text.strip() and not d.files:
            self._error(_("Write something or attach a file"))
            return
        self._error(None)
        self._busy(True)
        name = self.name.get_text().strip()
        if name != self.window.settings.data.get("post_name", ""):
            self.window.settings["post_name"] = name
        net.submit(self.site.submit_post, d, answers or {},
                   callback=self._sent, error=lambda e: self._send_failed(e, d, answers or {}))

    def _sent(self, receipt):
        self._busy(False)
        self.window.storage.add_you(self.site.key, receipt)
        self.window.storage.clear_draft(self.site.key, self.board, self.thread_id)
        self._loading = True
        self.set_text("")
        self.subject.set_text("")
        self.files = []
        self._rebuild_files()
        self._loading = False
        self._update_count()
        self.revealer.set_reveal_child(False)
        self.on_posted(receipt)

    def _send_failed(self, exc, draft, answers):
        self._busy(False)
        if isinstance(exc, CaptchaNeeded) and isinstance(exc.request, Chan4Captcha):
            from .captcha4 import Captcha4Dialog
            self._busy(True)             # until the first captcha arrives
            self._captcha_dialog = Captcha4Dialog(
                self.window, self.site, exc.request,
                on_solved=lambda more: self.send({**answers, **more}),
                on_web=lambda reason: self._web_post(draft, reason),
                on_ready=lambda: self._busy(False))
            self._captcha_dialog.present_for(self.window)
        elif isinstance(exc, CaptchaNeeded) and isinstance(exc.request, TextQuestion):
            self._ask_question(exc.request, answers)
        elif isinstance(exc, CaptchaNeeded) and isinstance(exc.request, (ImageCaptcha, GridCaptcha)):
            self._ask_image(exc.request, answers)
        elif isinstance(exc, WebPostingRequired):
            self._web_post(draft, exc.reason)
        elif isinstance(exc, PostFailed):
            self._error(str(exc))
        else:
            from ..errors import describe
            self._error(_("Could not send: {error}").format(error=describe(exc)))

    def _ask_question(self, q: TextQuestion, answers):
        dlg = Adw.AlertDialog(heading=_("Anti-spam question"), body=q.question)
        entry = Gtk.Entry(activates_default=True)
        dlg.set_extra_child(entry)
        dlg.add_response("cancel", _("Cancel"))
        dlg.set_close_response("cancel")
        dlg.add_response("send", _("Send"))
        dlg.set_response_appearance("send", Adw.ResponseAppearance.SUGGESTED)
        dlg.set_default_response("send")

        def done(_d, resp):
            if resp == "send" and entry.get_text().strip():
                self.send({**answers, q.field: entry.get_text().strip()})
        dlg.connect("response", done)
        dlg.present(self.window)
        GLib.idle_add(lambda: (entry.grab_focus(), False)[1])

    def _ask_image(self, req, answers):
        """Text-in-image captcha, or jschan's grid (click the matching cells)."""
        grid_mode = isinstance(req, GridCaptcha)
        dlg = Adw.AlertDialog(heading=_("Captcha"), body=req.question)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        stack = Gtk.Stack(height_request=280 if grid_mode else 90)
        stack.add_named(Gtk.Spinner(spinning=True, halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER), "wait")
        pic = Gtk.Picture(can_shrink=True, content_fit=Gtk.ContentFit.FILL if grid_mode else Gtk.ContentFit.CONTAIN)
        cells = []
        if grid_mode:
            overlay = Gtk.Overlay(halign=Gtk.Align.CENTER, width_request=280, height_request=280)
            overlay.set_child(pic)
            grid = Gtk.Grid(row_homogeneous=True, column_homogeneous=True)
            for i in range(req.size * req.size):
                b = Gtk.ToggleButton()
                b.add_css_class("bright-captcha-cell")
                b.set_tooltip_text(_("Square {n}").format(n=i + 1))
                grid.attach(b, i % req.size, i // req.size, 1, 1)
                cells.append(b)
            overlay.add_overlay(grid)
            stack.add_named(overlay, "image")
        else:
            stack.add_named(pic, "image")
        err = Gtk.Label(wrap=True)
        err.add_css_class("error")
        stack.add_named(err, "error")
        box.append(stack)
        row = Gtk.Box(spacing=6, halign=Gtk.Align.FILL)
        entry = Gtk.Entry(activates_default=True, hexpand=True, visible=not grid_mode)
        row.append(entry)
        again = Gtk.Button(icon_name="view-refresh-symbolic", tooltip_text=_("Another Captcha"),
                           hexpand=grid_mode, halign=Gtk.Align.END if grid_mode else Gtk.Align.FILL)
        row.append(again)
        box.append(row)
        dlg.set_extra_child(box)
        dlg.add_response("cancel", _("Cancel"))
        dlg.set_close_response("cancel")
        dlg.add_response("send", _("Send"))
        dlg.set_response_appearance("send", Adw.ResponseAppearance.SUGGESTED)
        dlg.set_default_response("send")
        extra = {}

        def got(result):
            data, fields = result
            extra.clear()
            extra.update(fields)
            try:
                pic.set_paintable(Gdk.Texture.new_from_bytes(GLib.Bytes.new(data)))
                stack.set_visible_child_name("image")
            except GLib.Error as e:
                err.set_label(_("Invalid image: {error}").format(error=e.message))
                stack.set_visible_child_name("error")
            entry.grab_focus()

        def failed(e):
            err.set_label(_("Could not get the captcha: {error}").format(error=e))
            stack.set_visible_child_name("error")

        def load(*_):
            stack.set_visible_child_name("wait")
            entry.set_text("")
            for c in cells:
                c.set_active(False)
            net.submit(req.fetch, callback=got, error=failed)

        again.connect("clicked", load)

        def done(_d, resp):
            if resp != "send":
                return
            if grid_mode:
                value = [i for i, c in enumerate(cells) if c.get_active()]
            else:
                value = entry.get_text().strip()
                if not value:
                    return
            self.send({**answers, **extra, req.field: value})
        dlg.connect("response", done)
        dlg.present(self.window)
        load()
        self._captcha_dialog = (dlg, cells, entry)

    def _web_post(self, draft, reason):
        if not webpost.available():
            Gdk.Display.get_default().get_clipboard().set(draft.text)
            Gtk.UriLauncher.new(self.site.web_post_url(draft)).launch(self.window, None, None, None)
            self._error(_("{reason}. The page was opened in the browser and your reply was copied; paste it "
                          "there. (Install the webkitgtk6.0 package to post without leaving the app.)").format(
                              reason=reason))
            return

        def ok(thread_id, post_id):
            from ..posting import PostReceipt
            self._sent(PostReceipt(draft.board, thread_id or draft.thread_id or post_id, post_id))

        webpost.WebPostWindow(self.window, self.site, draft, reason, ok).present()
