# SPDX-License-Identifier: GPL-3.0-or-later
"""Gallery window (lib/pages/gallery.dart + lib/widgets/attachment_viewer.dart)."""
from __future__ import annotations

import shutil
import threading
import urllib.parse
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("Graphene", "1.0")
from gi.repository import Adw, Gdk, Gio, GLib, Graphene, GObject, Gtk  # noqa: E402

from .. import net  # noqa: E402
from ..util import human_size  # noqa: E402
from ..models import AttachmentType  # noqa: E402
from . import images  # noqa: E402
from ..i18n import _, ngettext  # noqa: E402

REVERSE_SEARCH = {
    "google": ("Google Lens", "https://lens.google.com/uploadbyurl?url={}"),
    "yandex": ("Yandex", "https://yandex.com/images/search?rpt=imageview&url={}"),
    "saucenao": ("SauceNAO", "https://saucenao.com/search.php?url={}"),
    "iqdb": ("IQDB", "https://iqdb.org/?url={}"),
    "tineye": ("TinEye", "https://tineye.com/search?url={}"),
}
ZOOM_STEPS = [0.1, 0.25, 0.33, 0.5, 0.67, 0.75, 1.0, 1.25, 1.5, 2.0, 3.0, 4.0, 6.0, 8.0]


def media_path(url: str, ext: str, progress=None) -> str:
    """Download (with progress) into the cache and return a path with the right extension."""
    src = net.cached_path(url)
    if not src.is_file():
        net.download(url, src, progress=progress)
    dst = src.with_name(src.name + (ext or ".bin"))
    if not dst.exists():
        try:
            dst.hardlink_to(src)
        except OSError:
            shutil.copyfile(src, dst)
    return str(dst)


class RotatedPaintable(GObject.Object, Gdk.Paintable):
    """Wraps a texture and draws it rotated by a multiple of 90°."""

    def __init__(self, texture: Gdk.Texture, quarter_turns: int):
        super().__init__()
        self.texture = texture
        self.turns = quarter_turns % 4

    def do_get_intrinsic_width(self):
        return self.texture.get_height() if self.turns % 2 else self.texture.get_width()

    def do_get_intrinsic_height(self):
        return self.texture.get_width() if self.turns % 2 else self.texture.get_height()

    def do_snapshot(self, snapshot, width, height):
        snapshot.save()
        snapshot.translate(Graphene.Point().init(width / 2, height / 2))
        snapshot.rotate(90 * self.turns)
        w, h = (height, width) if self.turns % 2 else (width, height)
        snapshot.translate(Graphene.Point().init(-w / 2, -h / 2))
        self.texture.snapshot(snapshot, w, h)
        snapshot.restore()


class ZoomableImage(Gtk.ScrolledWindow):
    """Fit-to-window by default; Ctrl+scroll, pinch, +/-, 0, 1 and double-click zoom."""

    def __init__(self):
        super().__init__()
        self.add_css_class("bright-viewer-stage")
        self.pic = Gtk.Picture(content_fit=Gtk.ContentFit.CONTAIN, can_shrink=True)
        self.set_child(self.pic)
        self.paintable = None
        self.scale = None          # None = fit to window
        self._pinch_start = 1.0
        self._drag_origin = (0, 0)

        scroll = Gtk.EventControllerScroll(flags=Gtk.EventControllerScrollFlags.VERTICAL)
        scroll.connect("scroll", self._on_scroll)
        self.add_controller(scroll)
        click = Gtk.GestureClick()
        click.connect("pressed", self._on_click)
        self.add_controller(click)
        pinch = Gtk.GestureZoom()
        pinch.connect("begin", lambda *_: setattr(self, "_pinch_start", self.current_scale()))
        pinch.connect("scale-changed", lambda _g, s: self.set_scale(self._pinch_start * s))
        self.add_controller(pinch)
        drag = Gtk.GestureDrag()
        drag.connect("drag-begin", self._drag_begin)
        drag.connect("drag-update", self._drag_update)
        self.add_controller(drag)

    def set_paintable(self, paintable):
        self.paintable = paintable
        self.pic.set_paintable(paintable)
        self.fit()

    def fit(self):
        self.scale = None
        self.pic.set_can_shrink(True)
        self.pic.set_size_request(-1, -1)
        self.pic.set_halign(Gtk.Align.FILL)
        self.pic.set_valign(Gtk.Align.FILL)
        self.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.NEVER)

    def current_scale(self) -> float:
        if self.scale is not None:
            return self.scale
        if self.paintable is None:
            return 1.0
        iw = self.paintable.get_intrinsic_width() or 1
        ih = self.paintable.get_intrinsic_height() or 1
        return min(self.get_width() / iw, self.get_height() / ih)

    def set_scale(self, scale: float, anchor=None):
        if self.paintable is None:
            return
        scale = max(0.05, min(scale, 16.0))
        iw = self.paintable.get_intrinsic_width()
        ih = self.paintable.get_intrinsic_height()
        old = self.current_scale()
        hadj, vadj = self.get_hadjustment(), self.get_vadjustment()
        ax, ay = anchor if anchor else (self.get_width() / 2, self.get_height() / 2)
        if self.scale is None:
            # content was centred in the viewport
            off_x = (self.get_width() - iw * old) / 2
            off_y = (self.get_height() - ih * old) / 2
            cx, cy = (ax - off_x) / old, (ay - off_y) / old
        else:
            cx = (hadj.get_value() + ax) / max(old, 1e-6)
            cy = (vadj.get_value() + ay) / max(old, 1e-6)
        self.scale = scale
        self.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        self.pic.set_can_shrink(False)
        self.pic.set_halign(Gtk.Align.CENTER)
        self.pic.set_valign(Gtk.Align.CENTER)
        self.pic.set_size_request(max(1, int(iw * scale)), max(1, int(ih * scale)))

        def recenter():
            hadj.set_value(cx * scale - ax)
            vadj.set_value(cy * scale - ay)
            return False

        GLib.idle_add(recenter)

    def zoom_step(self, direction: int, anchor=None):
        cur = self.current_scale()
        if direction > 0:
            nxt = next((s for s in ZOOM_STEPS if s > cur * 1.01), ZOOM_STEPS[-1])
        else:
            nxt = next((s for s in reversed(ZOOM_STEPS) if s < cur * 0.99), ZOOM_STEPS[0])
        self.set_scale(nxt, anchor)

    def _on_scroll(self, ctrl, _dx, dy):
        if ctrl.get_current_event_state() & Gdk.ModifierType.CONTROL_MASK:
            self.zoom_step(-1 if dy > 0 else 1)
            return True
        return False

    def _on_click(self, _gesture, n_press, x, y):
        if n_press == 2:
            if self.scale is None:
                self.set_scale(1.0, (x, y))
            else:
                self.fit()

    def _drag_begin(self, _g, _x, _y):
        self._drag_origin = (self.get_hadjustment().get_value(), self.get_vadjustment().get_value())

    def _drag_update(self, _g, dx, dy):
        if self.scale is None:
            return
        hx, vy = self._drag_origin
        self.get_hadjustment().set_value(hx - dx)
        self.get_vadjustment().set_value(vy - dy)


class MediaViewer(Adw.Window):
    def __init__(self, parent, attachments, index: int, on_goto_post=None):
        super().__init__(transient_for=parent, modal=False, default_width=1100, default_height=800,
                         width_request=360, height_request=300)
        self.parent_window = parent
        self.attachments = attachments
        self.index = index
        self.on_goto_post = on_goto_post
        self.rotation = 0
        self._texture = None
        settings = getattr(parent, "settings", None)
        self.muted = bool(settings and settings.data.get("gallery_muted", False))

        self.toasts = Adw.ToastOverlay()
        tv = Adw.ToolbarView()
        tv.set_top_bar_style(Adw.ToolbarStyle.RAISED)
        header = Adw.HeaderBar()
        self.wtitle = Adw.WindowTitle()
        header.set_title_widget(self.wtitle)
        for icon, tip, delta in (("go-previous-symbolic", _("Previous (←)"), -1),
                                 ("go-next-symbolic", _("Next (→)"), 1)):
            b = Gtk.Button(icon_name=icon, tooltip_text=tip)
            b.connect("clicked", lambda _b, d=delta: self.go(d))
            header.pack_start(b)
        self.grid_btn = Gtk.ToggleButton(icon_name="view-grid-symbolic", tooltip_text=_("See all (G)"))
        self.grid_btn.connect("toggled", lambda b: self._show_grid(b.get_active()))
        header.pack_start(self.grid_btn)

        menu = Gio.Menu()
        main = Gio.Menu()
        main.append(_("Save…"), "gallery.save")
        main.append(_("Save All…"), "gallery.save-all")
        main.append(_("Copy Image"), "gallery.copy")
        main.append(_("Copy Link"), "gallery.copy-link")
        main.append(_("Open in Browser"), "gallery.open-web")
        menu.append_section(None, main)
        rev = Gio.Menu()
        for key, (label, _url) in REVERSE_SEARCH.items():
            rev.append(label, f"gallery.reverse::{key}")
        menu.append_submenu(_("Reverse Search"), rev)
        view = Gio.Menu()
        view.append(_("Rotate (R)"), "gallery.rotate")
        view.append(_("Actual Size (1)"), "gallery.zoom-1")
        view.append(_("Fit to Window (0)"), "gallery.fit")
        view.append(_("Thumbnails (T)"), "gallery.thumbs")
        view.append(_("Sound On/Off (M)"), "gallery.mute")
        if on_goto_post:
            view.append(_("Go to the Post"), "gallery.goto-post")
        menu.append_section(None, view)
        header.pack_end(Gtk.MenuButton(icon_name="view-more-symbolic", menu_model=menu, tooltip_text=_("Image menu")))
        save = Gtk.Button(icon_name="document-save-symbolic", tooltip_text=_("Save (Ctrl+S)"))
        save.connect("clicked", lambda *_: self.save())
        header.pack_end(save)
        tv.add_top_bar(header)

        self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE, transition_duration=120)
        self.stack.add_css_class("bright-viewer-stage")
        self.image = ZoomableImage()
        self.stack.add_named(self.image, "image")
        self.video = Gtk.Video(autoplay=True, loop=True)
        self.stack.add_named(self.video, "video")
        loading = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, halign=Gtk.Align.CENTER,
                          valign=Gtk.Align.CENTER)
        self.loading_thumb = Gtk.Picture(content_fit=Gtk.ContentFit.CONTAIN, can_shrink=True,
                                         width_request=240, height_request=180)
        loading.append(self.loading_thumb)
        self.progress = Gtk.ProgressBar(width_request=240, show_text=True)
        self.progress.add_css_class("osd")
        loading.append(self.progress)
        self.stack.add_named(loading, "loading")
        self.err = Adw.StatusPage(icon_name="image-missing-symbolic", title=_("Could not open"))
        self.stack.add_named(self.err, "error")

        # grid of every attachment
        self.grid_store = Gio.ListStore(item_type=_Boxed)
        for a in attachments:
            self.grid_store.append(_Boxed(a))
        factory = Gtk.SignalListItemFactory()
        factory.connect("setup", self._grid_setup)
        factory.connect("bind", self._grid_bind)
        self.grid = Gtk.GridView(model=Gtk.NoSelection(model=self.grid_store), factory=factory,
                                 max_columns=10, single_click_activate=True)
        self.grid.add_css_class("bright-catalog")
        self.grid.connect("activate", self._grid_activate)
        gsw = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        gsw.set_child(self.grid)
        self.stack.add_named(gsw, "grid")
        tv.set_content(self.stack)

        # thumbnail strip
        self.strip = Gtk.Box(spacing=4, margin_start=6, margin_end=6, margin_top=4, margin_bottom=4)
        self.strip_buttons = []
        for i, a in enumerate(attachments):
            b = Gtk.Button()
            b.add_css_class("flat")
            b.add_css_class("bright-strip-item")
            p = Gtk.Picture(content_fit=Gtk.ContentFit.COVER, can_shrink=True,
                            width_request=56, height_request=56)
            if a.thumbnail_url:
                images.set_picture(p, a.thumbnail_url)
            b.set_child(p)
            b.set_tooltip_text(a.filename)
            b.connect("clicked", lambda _b, i=i: self.go_to(i))
            self.strip.append(b)
            self.strip_buttons.append(b)
        self.strip_sw = Gtk.ScrolledWindow(vscrollbar_policy=Gtk.PolicyType.NEVER)
        self.strip_sw.set_child(self.strip)
        self.strip_bar = Gtk.Revealer(reveal_child=len(attachments) > 1,
                                      transition_type=Gtk.RevealerTransitionType.SLIDE_UP)
        self.strip_bar.set_child(self.strip_sw)
        tv.add_bottom_bar(self.strip_bar)

        # progress of "Salvar todas" (HIG Progress Bars: inline, with cancel)
        self.save_bar = Gtk.Revealer(transition_type=Gtk.RevealerTransitionType.SLIDE_UP)
        sbox = Gtk.Box(spacing=12, margin_start=12, margin_end=6, margin_top=6, margin_bottom=6)
        self.save_progress = Gtk.ProgressBar(show_text=True, hexpand=True, valign=Gtk.Align.CENTER)
        sbox.append(self.save_progress)
        cancel = Gtk.Button(icon_name="process-stop-symbolic", tooltip_text=_("Cancel"))
        cancel.add_css_class("flat")
        cancel.connect("clicked", lambda *_: self._save_cancel.set())
        sbox.append(cancel)
        self.save_bar.set_child(sbox)
        tv.add_bottom_bar(self.save_bar)
        self._save_cancel = threading.Event()

        self.toasts.set_child(tv)
        self.set_content(self.toasts)

        group = Gio.SimpleActionGroup()
        for name, cb in (("save", lambda *_args: self.save()), ("save-all", lambda *_args: self.save_all()),
                         ("copy", lambda *_args: self.copy_image()), ("copy-link", lambda *_args: self.copy_link()),
                         ("open-web", lambda *_args: self.open_web()), ("rotate", lambda *_args: self.rotate()),
                         ("zoom-1", lambda *_args: self.image.set_scale(1.0)), ("fit", lambda *_args: self.image.fit()),
                         ("thumbs", lambda *_args: self.toggle_strip()), ("mute", lambda *_args: self.toggle_mute()),
                         ("goto-post", lambda *_args: self.goto_post())):
            act = Gio.SimpleAction.new(name, None)
            act.connect("activate", cb)
            group.add_action(act)
        rev = Gio.SimpleAction.new("reverse", GLib.VariantType.new("s"))
        rev.connect("activate", lambda _a, v: self.reverse_search(v.get_string()))
        group.add_action(rev)
        self.insert_action_group("gallery", group)

        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", self._key)
        self.add_controller(keys)
        self.connect("close-request", self._on_close)
        self.show_current()

    @property
    def current(self):
        return self.attachments[self.index]

    # --- keyboard --------------------------------------------------------
    def _key(self, _c, keyval, _code, state):
        ctrl = state & Gdk.ModifierType.CONTROL_MASK
        if ctrl and keyval == Gdk.KEY_s:
            self.save()
        elif ctrl and keyval == Gdk.KEY_c:
            self.copy_image()
        elif ctrl and keyval in (Gdk.KEY_w, Gdk.KEY_W):
            self.close()
        elif ctrl and keyval in (Gdk.KEY_plus, Gdk.KEY_equal, Gdk.KEY_KP_Add):
            self.image.zoom_step(1)
        elif ctrl and keyval in (Gdk.KEY_minus, Gdk.KEY_KP_Subtract):
            self.image.zoom_step(-1)
        elif ctrl and keyval in (Gdk.KEY_0, Gdk.KEY_KP_0):
            self.image.fit()
        elif ctrl:
            return False
        elif keyval in (Gdk.KEY_Left, Gdk.KEY_Page_Up, Gdk.KEY_BackSpace):
            self.go(-1)
        elif keyval in (Gdk.KEY_Right, Gdk.KEY_Page_Down, Gdk.KEY_space):
            self.go(1)
        elif keyval == Gdk.KEY_Home:
            self.go_to(0)
        elif keyval == Gdk.KEY_End:
            self.go_to(len(self.attachments) - 1)
        elif keyval == Gdk.KEY_Escape:
            if self.grid_btn.get_active():
                self.grid_btn.set_active(False)
            elif self.is_fullscreen():
                self.unfullscreen()
            else:
                self.close()
        elif keyval in (Gdk.KEY_plus, Gdk.KEY_equal, Gdk.KEY_KP_Add):
            self.image.zoom_step(1)
        elif keyval in (Gdk.KEY_minus, Gdk.KEY_KP_Subtract):
            self.image.zoom_step(-1)
        elif keyval in (Gdk.KEY_0, Gdk.KEY_KP_0):
            self.image.fit()
        elif keyval in (Gdk.KEY_1, Gdk.KEY_KP_1):
            self.image.set_scale(1.0)
        elif keyval in (Gdk.KEY_r, Gdk.KEY_R):
            self.rotate()
        elif keyval in (Gdk.KEY_g, Gdk.KEY_G):
            self.grid_btn.set_active(not self.grid_btn.get_active())
        elif keyval in (Gdk.KEY_t, Gdk.KEY_T):
            self.toggle_strip()
        elif keyval in (Gdk.KEY_m, Gdk.KEY_M):
            self.toggle_mute()
        elif keyval in (Gdk.KEY_f, Gdk.KEY_F, Gdk.KEY_F11):
            self.unfullscreen() if self.is_fullscreen() else self.fullscreen()
        else:
            return False
        return True

    # --- navigation ------------------------------------------------------
    def go(self, delta):
        n = len(self.attachments)
        if n > 1:
            self.go_to((self.index + delta) % n)

    def go_to(self, i):
        self.index = i
        self.rotation = 0
        if self.grid_btn.get_active():
            self.grid_btn.set_active(False)
        else:
            self.show_current()

    def toggle_strip(self):
        self.strip_bar.set_reveal_child(not self.strip_bar.get_reveal_child())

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
        self.wtitle.set_subtitle(_("{current} of {total}").format(current=self.index + 1, total=len(self.attachments))
                                 + (f" · {a.size_label}" if a.size_label else ""))
        for i, b in enumerate(self.strip_buttons):
            if i == self.index:
                b.add_css_class("bright-strip-current")
                GLib.idle_add(lambda b=b: (self._scroll_strip_to(b), False)[1])
            else:
                b.remove_css_class("bright-strip-current")
        self._stop_video()
        self._texture = None
        self.progress.set_fraction(0)
        self.progress.set_text(_("Loading…"))
        self.loading_thumb.set_paintable(None)
        if a.thumbnail_url:
            images.set_picture(self.loading_thumb, a.thumbnail_url)
        self.stack.set_visible_child_name("loading")
        want = (self.index, a.url)

        def still():
            return (self.index, self.current.url) == want

        def progress(done, total):
            GLib.idle_add(lambda: (self._progress(want, done, total), False)[1])

        def fail(e):
            if still():
                self._fail(e)

        if a.type == AttachmentType.IMAGE:
            def ok(tex):
                if still():
                    self._texture = tex
                    self.image.set_paintable(tex)
                    self.stack.set_visible_child_name("image")
            images.load(a.url, ok, fail, progress=progress)
        elif a.type in (AttachmentType.WEBM, AttachmentType.MP4, AttachmentType.MP3):
            def ok_file(path):
                if still():
                    media = Gtk.MediaFile.new_for_filename(path)
                    media.set_loop(bool(_setting("video_loop", True)))
                    media.set_muted(self.muted)
                    self.video.set_media_stream(media)
                    media.play()
                    self.stack.set_visible_child_name("video")
            net.submit(media_path, a.url, a.ext, progress, callback=ok_file, error=fail)
        else:
            self.err.set_title(_("This kind of file opens in the browser"))
            self.err.set_description(a.url)
            btn = Gtk.Button(label=_("Open in Browser"), halign=Gtk.Align.CENTER)
            btn.add_css_class("pill")
            btn.add_css_class("suggested-action")
            btn.connect("clicked", lambda *_: self.open_web())
            self.err.set_child(btn)
            self.stack.set_visible_child_name("error")
        self._preload()

    def _scroll_strip_to(self, button):
        ok, rect = button.compute_bounds(self.strip)
        if ok:
            adj = self.strip_sw.get_hadjustment()
            x = rect.get_x()
            if x < adj.get_value() or x + rect.get_width() > adj.get_value() + adj.get_page_size():
                adj.set_value(max(0, x - adj.get_page_size() / 2))

    def _progress(self, want, done, total):
        if (self.index, self.current.url) != want:
            return
        if total:
            self.progress.set_fraction(min(1.0, done / total))
            self.progress.set_text(_("{done} of {total}").format(done=human_size(done), total=human_size(total)))
        else:
            self.progress.pulse()
            self.progress.set_text(human_size(done))

    def _preload(self):
        if len(self.attachments) < 2:
            return
        for d in (1, -1):
            a = self.attachments[(self.index + d) % len(self.attachments)]
            if a.type == AttachmentType.IMAGE:
                images.load(a.url, lambda _t: None, lambda _e: None)

    def _fail(self, exc):
        self.err.set_title(_("Could not open"))
        from ..errors import describe
        self.err.set_description(describe(exc))
        self.err.set_child(None)
        self.stack.set_visible_child_name("error")

    # --- grid ------------------------------------------------------------
    def _grid_setup(self, _f, item):
        pic = Gtk.Picture(content_fit=Gtk.ContentFit.COVER, can_shrink=True, width_request=150,
                          height_request=150)
        pic.add_css_class("bright-card-pic")
        item.set_child(pic)

    def _grid_bind(self, _f, item):
        images.set_picture(item.get_child(), item.get_item().value.thumbnail_url)

    def _grid_activate(self, _g, pos):
        self.go_to(pos)

    def _show_grid(self, on):
        if on:
            self._stop_video()
            self.stack.set_visible_child_name("grid")
            self.grid.scroll_to(self.index, Gtk.ListScrollFlags.NONE, None)
        else:
            self.show_current()

    # --- actions ---------------------------------------------------------
    def rotate(self):
        if self._texture is None:
            return
        self.rotation = (self.rotation + 1) % 4
        tex = self._texture
        self.image.set_paintable(tex if self.rotation == 0 else RotatedPaintable(tex, self.rotation))

    def toggle_mute(self):
        self.muted = not self.muted
        s = getattr(self.parent_window, "settings", None)
        if s is not None:
            s["gallery_muted"] = self.muted
        stream = self.video.get_media_stream()
        if stream is not None:
            stream.set_muted(self.muted)
        self.toast(_("Sound off") if self.muted else _("Sound on"))

    def toast(self, text):
        self.toasts.add_toast(Adw.Toast(title=GLib.markup_escape_text(text), timeout=2))

    def open_web(self):
        Gtk.UriLauncher.new(self.current.url).launch(self, None, None, None)

    def copy_link(self):
        Gdk.Display.get_default().get_clipboard().set(self.current.url)
        self.toast(_("Link copied"))

    def copy_image(self):
        if self._texture is not None:
            Gdk.Display.get_default().get_clipboard().set(self._texture)
            self.toast(_("Image copied"))
        else:
            self.copy_link()

    def reverse_search(self, key):
        _label, tmpl = REVERSE_SEARCH[key]
        a = self.current
        url = a.url if a.type == AttachmentType.IMAGE else (a.thumbnail_url or a.url)
        Gtk.UriLauncher.new(tmpl.format(urllib.parse.quote(url, safe=""))).launch(self, None, None, None)

    def goto_post(self):
        if self.on_goto_post:
            self.on_goto_post(self.current)
            self.close()

    def save(self):
        a = self.current
        fixed = _fixed_folder()
        if fixed is not None:
            net.submit(save_many, [a], fixed,
                       callback=lambda n: self.toast(_("Saved to {path}").format(path=fixed)), error=self._fail)
            return
        dlg = Gtk.FileDialog(initial_name=a.filename or (a.id + a.ext))
        folder = _download_folder()
        if folder:
            dlg.set_initial_folder(Gio.File.new_for_path(folder))

        def done(d, res):
            try:
                f = d.save_finish(res)
            except GLib.Error:
                return
            path = f.get_path()

            def write():
                Path(path).write_bytes(net.cached_bytes(a.url))
                return path

            net.submit(write, callback=lambda p: self.toast(_("Saved to {path}").format(path=p)), error=self._fail)

        dlg.save(self, None, done)

    def save_all(self):
        fixed = _fixed_folder()
        if fixed is not None:
            self._save_all_into(list(self.attachments), fixed)
            return
        dlg = Gtk.FileDialog(title=_("Choose the folder to save them all"))
        folder = _download_folder()
        if folder:
            dlg.set_initial_folder(Gio.File.new_for_path(folder))
        items = list(self.attachments)

        def done(d, res):
            try:
                f = d.select_folder_finish(res)
            except GLib.Error:
                return
            self._save_all_into(items, Path(f.get_path()))

        dlg.select_folder(self, None, done)

    def _save_all_into(self, items, target: Path):
        total = len(items)
        self._save_cancel.clear()

        def progress(done):
            GLib.idle_add(lambda: (self._save_progress(done, total), False)[1])
        self._save_progress(0, total)
        self.save_bar.set_reveal_child(True)

        def finished(n):
            self.save_bar.set_reveal_child(False)
            if n < total:
                self.toast(_("Stopped: {n} of {total} saved to {path}").format(n=n, total=total, path=target))
            else:
                self.toast(ngettext("{n} saved to {path}", "{n} saved to {path}", n).format(n=n, path=target))

        def failed(exc):
            self.save_bar.set_reveal_child(False)
            from ..errors import describe
            self.toast(_("Could not save: {error}").format(error=describe(exc)))
        net.submit(save_many, items, target, progress=progress, cancel=self._save_cancel,
                   callback=finished, error=failed)

    def _save_progress(self, done, total):
        self.save_progress.set_fraction(done / total if total else 1)
        self.save_progress.set_text(_("{done} of {total} saved").format(done=done, total=total))


def save_many(items, target: Path, progress=None, cancel=None) -> int:
    """Save every attachment into target, never overwriting existing files.
    progress(n) is called after each file; cancel (a threading.Event) stops."""
    n = 0
    used = set()
    for a in items:
        if cancel is not None and cancel.is_set():
            break
        name = (a.filename or (a.id + a.ext)).replace("/", "_")
        stem, ext = Path(name).stem, Path(name).suffix
        i = 1
        while name in used or (target / name).exists():
            i += 1
            name = f"{stem} ({i}){ext}"
        used.add(name)
        (target / name).write_bytes(net.cached_bytes(a.url))
        n += 1
        if progress is not None:
            progress(n)
    return n


def _setting(key, default=None):
    from .. import settings
    return settings.get(key, default)


def _fixed_folder():
    """The folder set in Preferences, where saving needs no dialog."""
    from .. import settings
    d = settings.get("download_dir") or ""
    return Path(d) if d and Path(d).is_dir() else None


def _download_folder():
    d = GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_DOWNLOAD)
    return d if d and Path(d).is_dir() else None


class _Boxed(GObject.Object):
    def __init__(self, value):
        super().__init__()
        self.value = value
