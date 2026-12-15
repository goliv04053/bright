# SPDX-License-Identifier: GPL-3.0-or-later
"""Simple media viewer (the full gallery from lib/pages/gallery.dart comes in phase 2)."""
from __future__ import annotations

import shutil
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk  # noqa: E402

from .. import net  # noqa: E402
from ..models import AttachmentType  # noqa: E402
from . import images  # noqa: E402


def _download(url: str, ext: str) -> str:
    net.cached_bytes(url)
    src = net.cached_path(url)
    dst = src.with_name(src.name + ext)
    if not dst.exists():
        try:
            dst.hardlink_to(src)
        except OSError:
            shutil.copyfile(src, dst)
    return str(dst)


class MediaViewer(Adw.Window):
    def __init__(self, parent, attachments, index: int):
        super().__init__(transient_for=parent, modal=False, default_width=1000, default_height=750)
        self.attachments = attachments
        self.index = index

        tv = Adw.ToolbarView()
        header = Adw.HeaderBar()
        self.wtitle = Adw.WindowTitle()
        header.set_title_widget(self.wtitle)
        prev_btn = Gtk.Button(icon_name="go-previous-symbolic", tooltip_text="Anterior (←)")
        prev_btn.connect("clicked", lambda *_: self.go(-1))
        next_btn = Gtk.Button(icon_name="go-next-symbolic", tooltip_text="Próxima (→)")
        next_btn.connect("clicked", lambda *_: self.go(1))
        header.pack_start(prev_btn)
        header.pack_start(next_btn)
        save = Gtk.Button(icon_name="document-save-symbolic", tooltip_text="Salvar (Ctrl+S)")
        save.connect("clicked", lambda *_: self.save())
        header.pack_end(save)
        web = Gtk.Button(icon_name="web-browser-symbolic", tooltip_text="Abrir no navegador")
        web.connect("clicked", lambda *_: Gtk.UriLauncher.new(self.current.url).launch(self, None, None, None))
        header.pack_end(web)
        tv.add_top_bar(header)

        self.stack = Gtk.Stack()
        self.stack.add_css_class("chance-viewer-stage")
        self.pic = Gtk.Picture(content_fit=Gtk.ContentFit.CONTAIN, can_shrink=True)
        self.stack.add_named(self.pic, "image")
        self.video = Gtk.Video(autoplay=True, loop=True)
        self.stack.add_named(self.video, "video")
        self.spinner = Gtk.Spinner(spinning=True, width_request=32, height_request=32,
                                   halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
        self.stack.add_named(self.spinner, "loading")
        self.err = Adw.StatusPage(icon_name="image-missing-symbolic", title="Não foi possível abrir")
        self.stack.add_named(self.err, "error")
        tv.set_content(self.stack)
        self.set_content(tv)

        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", self._key)
        self.add_controller(keys)
        self.connect("close-request", self._on_close)
        self.show_current()

    @property
    def current(self):
        return self.attachments[self.index]

    def _key(self, _c, keyval, _code, state):
        if keyval in (Gdk.KEY_Left, Gdk.KEY_Up, Gdk.KEY_Page_Up):
            self.go(-1)
        elif keyval in (Gdk.KEY_Right, Gdk.KEY_Down, Gdk.KEY_Page_Down, Gdk.KEY_space):
            self.go(1)
        elif keyval == Gdk.KEY_Escape:
            self.close()
        elif keyval == Gdk.KEY_s and state & Gdk.ModifierType.CONTROL_MASK:
            self.save()
        else:
            return False
        return True

    def go(self, delta):
        n = len(self.attachments)
        if n > 1:
            self.index = (self.index + delta) % n
            self.show_current()

    def _stop_video(self):
        stream = self.video.get_media_stream()
        if stream is not None:
            stream.pause()
        self.video.set_media_stream(None)

    def _on_close(self, *_):
        self._stop_video()
        return False

    def show_current(self):
        a = self.current
        self.wtitle.set_title(a.filename or a.id)
        self.wtitle.set_subtitle(f"{self.index + 1} de {len(self.attachments)}"
                                 + (f" · {a.size_label}" if a.size_label else ""))
        self._stop_video()
        self.stack.set_visible_child_name("loading")
        want = (self.index, a.url)

        if a.type == AttachmentType.IMAGE:
            def ok(tex):
                if (self.index, self.current.url) == want:
                    self.pic.set_paintable(tex)
                    self.stack.set_visible_child_name("image")
            images.load(a.url, ok, self._fail)
        elif a.type in (AttachmentType.WEBM, AttachmentType.MP4, AttachmentType.MP3):
            def ok_file(path):
                if (self.index, self.current.url) == want:
                    self.video.set_file(Gio.File.new_for_path(path))
                    self.stack.set_visible_child_name("video")
            net.submit(_download, a.url, a.ext or ".bin", callback=ok_file, error=self._fail)
        else:
            Gtk.UriLauncher.new(a.url).launch(self, None, None, None)
            self.err.set_title("Aberto no navegador")
            self.err.set_description(a.url)
            self.stack.set_visible_child_name("error")

    def _fail(self, exc):
        self.err.set_title("Não foi possível abrir")
        self.err.set_description(str(exc))
        self.stack.set_visible_child_name("error")

    def save(self):
        a = self.current
        dlg = Gtk.FileDialog(initial_name=a.filename or (a.id + a.ext))

        def done(d, res):
            try:
                f = d.save_finish(res)
            except GLib.Error:
                return
            path = f.get_path()

            def write():
                Path(path).write_bytes(net.cached_bytes(a.url))
                return path

            net.submit(write, callback=lambda p: self._toast_saved(p), error=self._fail)

        dlg.save(self, None, done)

    def _toast_saved(self, path):
        parent = self.get_transient_for()
        if parent is not None and hasattr(parent, "toast"):
            parent.toast(f"Salvo em {path}")
