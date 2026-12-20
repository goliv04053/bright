# SPDX-License-Identifier: GPL-3.0-or-later
"""4chan's captcha, solved by the person inside the app (Chance's
Captcha4ChanCustomPage, lib/widgets/captcha_4chan.dart).

An action dialog (HIG Dialogs): Cancel and Send in the header bar, Send only
works once there is an answer. The slider captcha opens already lined up by
captcha4chan.align(); the person can still move it. When 4chan wants more
than its own captcha, on_web() hands the reply to 4chan's page in the app.
"""
from __future__ import annotations

import time

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("GdkPixbuf", "2.0")
gi.require_version("Graphene", "1.0")
from gi.repository import Adw, Gdk, GdkPixbuf, GLib, Graphene, Gtk  # noqa: E402

from .. import captcha4chan, net  # noqa: E402
from ..captcha4chan import Challenge, ChallengeError, Cooldown, NeedsBrowser  # noqa: E402
from ..i18n import _, ngettext  # noqa: E402
from .widgets import spinner  # noqa: E402

WIDTH = 400
TASK_HEIGHT = 520                # the question and its pictures; more scrolls


def _pixbuf(png: bytes) -> GdkPixbuf.Pixbuf:
    loader = GdkPixbuf.PixbufLoader()
    loader.write(png)
    loader.close()
    return loader.get_pixbuf()


def _rgba(pb: GdkPixbuf.Pixbuf) -> bytes:
    return captcha4chan.to_rgba(pb.get_pixels(), pb.get_width(), pb.get_height(),
                                pb.get_rowstride(), pb.get_n_channels())


def _texture(png: bytes) -> Gdk.Texture:
    return Gdk.Texture.new_from_bytes(GLib.Bytes.new(png))


def _shown_size(png: bytes) -> tuple[int, int]:
    """How big to show a captcha picture: its own size, a little bigger when
    small, never wider than the dialog nor shrunk below 80 px tall. 4chan's are 300 × 80 strips."""
    pb = _pixbuf(png)
    w, h = max(1, pb.get_width()), max(1, pb.get_height())
    scale = min(WIDTH / w, 1.25, max(1.0, 80 / h))
    return max(1, round(w * scale)), max(1, round(h * scale))


def _clock(seconds: float) -> str:
    s = max(0, int(seconds + 0.5))
    return f"{s // 60}:{s % 60:02d}"


class SliderPicture(Gtk.Widget):
    """The letters over the sliding background, drawn like Chance's
    _Captcha4ChanCustomPainter: the background is shifted left by `slide`
    (or the letters are, when the background is the narrower one)."""

    def __init__(self):
        super().__init__(hexpand=True, overflow=Gtk.Overflow.HIDDEN)
        self.fg: Gdk.Texture | None = None
        self.bg: Gdk.Texture | None = None
        self.slide = 0
        self.update_property([Gtk.AccessibleProperty.LABEL], [_("Captcha image")])

    def set_images(self, fg: Gdk.Texture | None, bg: Gdk.Texture | None):
        self.fg, self.bg, self.slide = fg, bg, 0
        if fg is not None:
            self.set_size_request(-1, max(40, round(WIDTH * fg.get_height() / fg.get_width())))
        self.queue_draw()

    def set_slide(self, slide: int):
        self.slide = slide
        self.queue_draw()

    def do_snapshot(self, snap):
        if self.fg is None:
            return
        w, h = self.get_width(), self.get_height()
        fw, fh = self.fg.get_width(), self.fg.get_height()
        scale = min(w / fw, h / fh)
        ox, oy = (w - fw * scale) / 2, (h - fh * scale) / 2
        snap.push_clip(Graphene.Rect().init(ox, oy, fw * scale, fh * scale))
        white = Gdk.RGBA()
        white.parse("white")
        snap.append_color(white, Graphene.Rect().init(ox, oy, fw * scale, fh * scale))
        fg_slides = self.bg is not None and self.bg.get_width() < fw
        if self.bg is not None:
            bx = ox - (0 if fg_slides else self.slide) * scale
            snap.append_texture(self.bg, Graphene.Rect().init(
                bx, oy, self.bg.get_width() * scale, self.bg.get_height() * scale))
        fx = ox - (self.slide if fg_slides else 0) * scale
        snap.append_texture(self.fg, Graphene.Rect().init(fx, oy, fw * scale, fh * scale))
        snap.pop()


class Captcha4Dialog(Adw.Dialog):
    def __init__(self, window, site, request, on_solved, on_web, on_ready=None):
        super().__init__(title=_("Captcha"), content_width=WIDTH + 48)
        self.window, self.site, self.req = window, site, request
        self.on_solved, self.on_web, self.on_ready = on_solved, on_web, on_ready
        self._parent = None              # shown only once there is something to show
        self.challenge: Challenge | None = None
        self.until = 0.0                 # monotonic time when "get another" works again
        self.choices: list[int | None] = []
        self._tick = 0
        self._gen = 0                    # ignores answers for an older challenge
        self._user_slid = False
        self.closed = False

        tv = Adw.ToolbarView()
        header = Adw.HeaderBar(show_start_title_buttons=False, show_end_title_buttons=False)
        cancel = Gtk.Button(label=_("Cancel"))
        cancel.connect("clicked", lambda *_: self.close())
        header.pack_start(cancel)
        self.send_btn = Gtk.Button(label=_("Send"), sensitive=False)
        self.send_btn.add_css_class("suggested-action")
        self.send_btn.connect("clicked", lambda *_: self._send())
        header.pack_end(self.send_btn)
        tv.add_top_bar(header)

        self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE)
        wait = spinner()
        wait.set_size_request(-1, 160)
        self.stack.add_named(wait, "wait")

        # A small placeholder (HIG Placeholder Pages) without Adw.StatusPage's
        # scrolling, so the dialog grows to fit the message and the button.
        problem = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_top=12, margin_bottom=6,
                          valign=Gtk.Align.CENTER)
        self.status_icon = Gtk.Image(icon_name="dialog-warning-symbolic", pixel_size=64)
        self.status_icon.add_css_class("dim-label")
        problem.append(self.status_icon)
        self.status_title = Gtk.Label(wrap=True, justify=Gtk.Justification.CENTER)
        self.status_title.add_css_class("title-2")
        problem.append(self.status_title)
        self.status_desc = Gtk.Label(wrap=True, justify=Gtk.Justification.CENTER)
        self.status_desc.connect("activate-link", self._on_link)
        problem.append(self.status_desc)
        self.status_wait = Gtk.Label(wrap=True, justify=Gtk.Justification.CENTER)
        self.status_wait.add_css_class("dim-label")
        self.status_wait.add_css_class("numeric")
        problem.append(self.status_wait)
        self.retry = Gtk.Button(label=_("Try Again"), halign=Gtk.Align.CENTER, margin_top=6)
        self.retry.add_css_class("pill")
        self.retry.connect("clicked", lambda *_: self.load())
        problem.append(self.retry)
        # 4chan's long waits end sooner with a checked e-mail (Chance's "Tap to login")
        self.verify = Gtk.Button(label=_("Verify E-mail…"), halign=Gtk.Align.CENTER, visible=False)
        self.verify.add_css_class("pill")
        self.verify.add_css_class("suggested-action")
        self.verify.connect("clicked", lambda *_: self._sign_in(self.site.auth_url))
        problem.append(self.verify)
        self.stack.add_named(problem, "problem")

        self.stack.add_named(self._slider_page(), "slider")
        self.stack.add_named(self._tasks_page(), "tasks")

        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, width_request=WIDTH,
                       margin_top=12, margin_bottom=18, margin_start=24, margin_end=24)
        page.append(self.stack)
        foot = Gtk.Box(spacing=6)
        self.expiry = Gtk.Label(xalign=0, hexpand=True)
        self.expiry.add_css_class("dim-label")
        self.expiry.add_css_class("caption")
        self.expiry.add_css_class("numeric")
        foot.append(self.expiry)
        self.again = Gtk.Button(icon_name="view-refresh-symbolic", tooltip_text=_("Get Another Captcha"))
        self.again.add_css_class("flat")
        self.again.connect("clicked", lambda *_: self.load())
        foot.append(self.again)
        self.foot = foot
        page.append(foot)
        tv.set_content(page)
        self.set_child(tv)
        self.set_default_widget(self.send_btn)   # Return sends (HIG Dialogs)
        self.connect("closed", self._closed)

    def _show_foot(self, on):
        # Hidden without changing the dialog's size: Adw.Dialog keeps the
        # natural size it had when it opened.
        self.foot.set_opacity(1 if on else 0)
        self.foot.set_sensitive(on)
        self.foot.set_can_target(on)
        if not on:
            self.expiry.set_label("")

    def _dismiss(self):
        self._ready(show=False)
        if self.get_parent() is not None:
            self.force_close()
        self.closed = True

    def _closed(self, *_a):
        self.closed = True
        self._gen += 1
        self._stop_tick()

    # --- pages -----------------------------------------------------------------
    def _slider_page(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self.picture = SliderPicture()
        frame = Gtk.Frame(child=self.picture)
        box.append(frame)
        self.slide_label = Gtk.Label(label=_("Move the slider until the text is easy to read"), xalign=0,
                                     wrap=True)
        self.slide_label.add_css_class("dim-label")
        box.append(self.slide_label)
        self.scale = Gtk.Scale(draw_value=False, hexpand=True,
                               adjustment=Gtk.Adjustment(lower=0, upper=1, step_increment=1, page_increment=10))
        self.scale.update_property([Gtk.AccessibleProperty.LABEL], [_("Line up the captcha")])
        self.scale.connect("value-changed", self._slid)
        box.append(self.scale)
        self.entry = Gtk.Entry(placeholder_text=_("Characters in the image"), activates_default=False)
        self.entry.update_property([Gtk.AccessibleProperty.LABEL], [_("Characters in the image")])
        self.entry.connect("changed", self._typed)
        self.entry.connect("activate", lambda *_: self._send())
        box.append(self.entry)
        return box

    def _max_slide(self, ch: Challenge, fg: GdkPixbuf.Pixbuf, bg: GdkPixbuf.Pixbuf | None) -> int:
        if bg is None:
            return 0
        return abs((ch.bg_width or bg.get_width()) - fg.get_width())

    # --- loading ---------------------------------------------------------------
    def present_for(self, parent):
        """Fetch the first captcha, then show the dialog. When 4chan lets the
        post through without a puzzle, or wants its own page, no dialog
        flashes up."""
        self._parent = parent
        self.load()

    def _ready(self, show=True):
        if self.on_ready is not None:
            cb, self.on_ready = self.on_ready, None
            cb()
        if show and self._parent is not None and not self.closed and self.get_parent() is None:
            self.present(self._parent)

    def _ticket_key(self):
        return f"4chan-ticket:{self.site.key}"

    def _cooldown_key(self):
        return f"4chan-cooldown:{self.site.key}"

    def _stored_cooldown(self):
        """4chan's wait from an earlier try, if it hasn't run out. Asking for a
        captcha during the wait starts it over (seen in the real test), so the
        dialog shows the wait it remembers instead of asking again."""
        saved = self.window.storage.get_value(self._cooldown_key())
        if not isinstance(saved, dict):
            return None
        left = float(saved.get("until", 0)) - time.time()
        return (saved.get("message") or "", left) if left > 0 else None

    def load(self, *_a):
        self._gen += 1
        gen = self._gen
        self.challenge = None
        self.send_btn.set_sensitive(False)
        self._show_foot(False)
        self.stack.set_visible_child_name("wait")
        stored = self._stored_cooldown()
        if stored is not None:
            self.until = time.monotonic() + stored[1]
            self._problem(_("Wait a moment"), stored[0], wait=True, seconds=stored[1])
            self._ready()
            return
        ticket = self.window.storage.get_value(self._ticket_key()) or None
        net.submit(self.req.fetch, ticket,
                   callback=lambda r: gen == self._gen and self._got(*r),
                   error=lambda e: gen == self._gen and self._failed(e))

    def _keep_ticket(self, ticket):
        if ticket is not None:
            self.window.storage.set_value(self._ticket_key(), ticket or None)

    def _failed(self, exc):
        self._keep_ticket(getattr(exc, "ticket", None))
        if isinstance(exc, NeedsBrowser):
            self._dismiss()
            self.on_web(str(exc))
            return
        if isinstance(exc, net.GatewayRequired):
            self._ready()
            self.stack.set_visible_child_name("wait")
            if self.window.handle_gateway(exc, self.load, self.site.name):
                return
        if isinstance(exc, Cooldown):
            self.until = exc.until
            self.window.storage.set_value(self._cooldown_key(),
                                          {"until": time.time() + exc.seconds, "message": str(exc)})
            self._problem(_("Wait a moment"), exc, wait=True, seconds=exc.seconds)
        elif isinstance(exc, ChallengeError):
            self._problem(_("4chan did not give a captcha"), exc)
        else:
            from ..errors import describe
            self._problem(_("Could not get the captcha"), describe(exc))
        self._ready()

    def _can_sign_in(self) -> bool:
        from . import webpost
        return bool(self.site.auth_url) and webpost.available()

    def _problem(self, title, message, wait=False, seconds=0.0):
        self.status_icon.set_from_icon_name("preferences-system-time-symbolic" if wait else "dialog-warning-symbolic")
        self.status_title.set_label(title)
        self.status_desc.set_markup(captcha4chan.message_markup(message))
        text = str(message).lower()
        self.verify.set_visible(wait and self._can_sign_in() and (
            seconds > 180 or "email" in text or "e-mail" in text))
        self.status_wait.set_visible(False)
        self.retry.set_sensitive(True)
        self.stack.set_visible_child_name("problem")
        if wait:
            self._start_tick()
        self.set_focus(self.verify if self.verify.get_visible() else self.retry)

    def _on_link(self, _label, uri):
        if self._can_sign_in() and self.site.is_auth_link(uri):
            self._sign_in(uri)
            return True          # not in another browser: that would verify only it
        return False

    def _sign_in(self, url):
        from .webpost import SignInWindow

        def back():
            if self.closed:
                return
            # with the e-mail checked, 4chan should not make the wait start over
            self.window.storage.set_value(self._cooldown_key(), None)
            self.load()
        SignInWindow(self.window, self.site, url, back).present()

    def _got(self, ch: Challenge, ticket):
        self.window.storage.set_value(self._cooldown_key(), None)
        self._keep_ticket(ticket)
        if ch.instant:
            self._dismiss()
            self.on_solved({"t-challenge": ch.challenge, "t-response": ""})
            return
        self.challenge = ch
        self.until = ch.try_again or 0.0
        self._show_foot(True)
        if ch.kind == "tasks":
            self._show_tasks(ch)
        else:
            self._show_slider(ch)
        self._ready()
        self._start_tick()

    def _show_slider(self, ch: Challenge):
        fg = _pixbuf(ch.fg)
        bg = _pixbuf(ch.bg) if ch.bg else None
        self.picture.set_images(_texture(ch.fg), _texture(ch.bg) if ch.bg else None)
        max_slide = self._max_slide(ch, fg, bg)
        slides = max_slide > 0
        for w in (self.scale, self.slide_label):
            w.set_visible(slides)
        self._user_slid = False
        adj = self.scale.get_adjustment()
        adj.set_upper(max(1, max_slide))
        self.scale.set_value(0)
        self._user_slid = False
        self.entry.set_text("")
        self.stack.set_visible_child_name("slider")
        self.set_focus(self.entry)
        if slides and bg.get_width() >= fg.get_width():
            gen = self._gen
            args = (_rgba(fg), fg.get_width(), fg.get_height(), _rgba(bg), bg.get_width(), bg.get_height(),
                    ch.bg_width)
            net.submit(captcha4chan.align, *args,
                       callback=lambda s: gen == self._gen and self._aligned(s), error=lambda e: None)

    def _aligned(self, slide):
        if self._user_slid:
            return
        self.scale.set_value(slide)
        self._user_slid = False

    def _slid(self, scale):
        self._user_slid = True
        self.picture.set_slide(int(scale.get_value()))

    def _typed(self, entry):
        text = entry.get_text()
        clean = captcha4chan.clean_answer(text, self.req.letters, self.req.remap)
        if clean != text:
            GLib.idle_add(self._set_clean, clean)
            return
        self.send_btn.set_sensitive(bool(clean) and self.challenge is not None)

    def _set_clean(self, clean):
        pos = min(self.entry.get_position(), len(clean))
        self.entry.set_text(clean)
        self.entry.set_position(pos)
        return False

    def _tasks_page(self):
        """One question at a time, as on 4chan's own page: "1 of 4", the
        pictures at their own size (4chan's are wide strips), and Next."""
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        # homogeneous: the dialog keeps the size it opens with, so it must
        # open as tall as the tallest question
        self.task_stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.SLIDE_LEFT_RIGHT)
        scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, propagate_natural_height=True,
                                    max_content_height=TASK_HEIGHT, child=self.task_stack, vexpand=True)
        box.append(scroll)
        nav = Gtk.Box(spacing=6)
        self.task_back = Gtk.Button(icon_name="go-previous-symbolic", tooltip_text=_("Previous Question"))
        self.task_back.add_css_class("flat")
        self.task_back.connect("clicked", lambda *_: self._go_task(self.task_i - 1))
        nav.append(self.task_back)
        self.task_count = Gtk.Label(hexpand=True)
        self.task_count.add_css_class("dim-label")
        self.task_count.add_css_class("numeric")
        nav.append(self.task_count)
        self.task_next = Gtk.Button(label=_("Next"))
        self.task_next.add_css_class("suggested-action")
        self.task_next.connect("clicked", lambda *_: self._go_task(self.task_i + 1))
        nav.append(self.task_next)
        box.append(nav)
        self.task_pages = []
        self.task_i = 0
        return box

    def _show_tasks(self, ch: Challenge):
        for page in self.task_pages:
            self.task_stack.remove(page)
        self.task_pages = []
        self.choices = [None] * len(ch.tasks)
        n = len(ch.tasks)
        for t_i, task in enumerate(ch.tasks):
            page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
            # the question, with its own picture on the right, where 4chan's
            # "the object on the right" says it is
            head = Gtk.Box(spacing=12)
            q = Gtk.Label(label=task.question or _("Pick the matching picture"), wrap=True, xalign=0,
                          hexpand=True)
            q.add_css_class("heading")
            head.append(q)
            if task.question_image:
                qi = Gtk.Picture(paintable=_texture(task.question_image), can_shrink=True,
                                 content_fit=Gtk.ContentFit.CONTAIN, valign=Gtk.Align.CENTER)
                w, h = _shown_size(task.question_image)
                qi.set_size_request(w, h)
                qi.update_property([Gtk.AccessibleProperty.LABEL], [_("Question {n}").format(n=t_i + 1)])
                head.append(qi)
            page.append(head)
            flow = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, homogeneous=False,
                               column_spacing=6, row_spacing=6, halign=Gtk.Align.CENTER)
            group = None
            per_line = 1
            for c_i, png in enumerate(task.choices):
                w, h = _shown_size(png)
                per_line = max(1, min(4, (WIDTH + 6) // (w + 20)))
                pic = Gtk.Picture(paintable=_texture(png), can_shrink=True, content_fit=Gtk.ContentFit.CONTAIN)
                pic.set_size_request(w, h)
                b = Gtk.ToggleButton(child=pic)
                b.add_css_class("flat")
                b.add_css_class("bright-captcha-choice")
                b.update_property([Gtk.AccessibleProperty.LABEL], [
                    _("Picture {n} of {total}").format(n=c_i + 1, total=len(task.choices))])
                if group is None:
                    group = b
                else:
                    b.set_group(group)
                b.connect("toggled", self._chose, t_i, c_i)
                flow.append(b)
            flow.set_min_children_per_line(per_line)
            flow.set_max_children_per_line(per_line)
            page.append(flow)
            page.update_property([Gtk.AccessibleProperty.LABEL], [
                _("Question {n} of {total}").format(n=t_i + 1, total=n)])
            self.task_stack.add_child(page)
            self.task_pages.append(page)
        self.stack.set_visible_child_name("tasks")
        # When the dialog opened on 4chan's wait it kept that small size, and
        # the questions got a strip and a half of room. Ask for the height
        # they need (Libadwaita still fits it in the window).
        self._fit_tasks()
        self._go_task(0, animate=False)

    def _fit_tasks(self):
        natural = self.get_child().measure(Gtk.Orientation.VERTICAL, WIDTH + 48)[1]
        self.set_content_height(natural)

    def _go_task(self, i, animate=True):
        if not self.task_pages:
            return
        i = max(0, min(i, len(self.task_pages) - 1))
        back = i < self.task_i
        self.task_i = i
        self.task_stack.set_transition_type(
            Gtk.StackTransitionType.NONE if not animate else
            Gtk.StackTransitionType.SLIDE_RIGHT if back else Gtk.StackTransitionType.SLIDE_LEFT)
        self.task_stack.set_visible_child(self.task_pages[i])
        n = len(self.task_pages)
        self.task_count.set_label(_("Question {n} of {total}").format(n=i + 1, total=n))
        self.task_back.set_sensitive(i > 0)
        last = i == n - 1
        self.task_next.set_visible(not last)
        self.task_next.set_sensitive(self.choices[i] is not None)
        chosen = self.choices[i]
        if chosen is None:
            # a focus ring on the first picture looked like a choice already made
            self.set_focus(None)
            return
        btn = self.task_pages[i].get_last_child().get_child_at_index(chosen)
        if btn is not None:
            self.set_focus(btn.get_child())

    def _chose(self, btn, t_i, c_i):
        if btn.get_active():
            self.choices[t_i] = c_i
            if t_i == self.task_i:
                self.task_next.set_sensitive(True)
        done = all(c is not None for c in self.choices) and self.challenge is not None
        self.send_btn.set_sensitive(done)
        if btn.get_active() and t_i == self.task_i:
            # Next (or Send, on the last question) is the obvious next step
            self.set_focus(self.task_next if self.task_next.get_visible() else self.send_btn)

    # --- timers ----------------------------------------------------------------
    def _start_tick(self):
        if not self._tick:
            self._tick = GLib.timeout_add(500, self._on_tick)
        self._on_tick()

    def _stop_tick(self):
        if self._tick:
            GLib.source_remove(self._tick)
            self._tick = 0

    def _on_tick(self):
        now = time.monotonic()
        wait = self.until - now
        if self.stack.get_visible_child_name() == "problem":
            if wait > 0:
                n = int(wait + 0.99)
                self.status_wait.set_label(ngettext(
                    "You can try again in {n} second.", "You can try again in {n} seconds.", n).format(n=n))
                self.status_wait.set_visible(True)
                self.retry.set_sensitive(False)
                return True
            self.status_wait.set_visible(False)
            self.retry.set_sensitive(True)
            self._tick = 0
            return False
        ch = self.challenge
        if ch is None:
            self._tick = 0
            return False
        left = ch.remaining(now)
        if left <= 0:
            # never fetch another by itself: a dialog left open would ask 4chan
            # every two minutes, spending the person's requests (and 4chan
            # answers too many with a wait)
            self._tick = 0
            self._problem(_("The captcha expired"), _("Get another one to send your reply."), wait=wait > 0)
            return False
        self.expiry.set_label(_("Expires in {time}").format(time=_clock(left)))
        self.again.set_sensitive(wait <= 0)
        self.again.set_tooltip_text(_("Get Another Captcha") if wait <= 0 else ngettext(
            "Another captcha in {n} second", "Another captcha in {n} seconds", int(wait + 0.99)).format(
                n=int(wait + 0.99)))
        return True

    # --- answer ----------------------------------------------------------------
    def _send(self):
        ch = self.challenge
        if ch is None or not self.send_btn.get_sensitive():
            return
        if ch.kind == "tasks":
            answer = "".join(str(c) for c in self.choices)
        else:
            answer = captcha4chan.clean_answer(self.entry.get_text(), self.req.letters, self.req.remap)
        self.challenge = None
        self.close()
        self.on_solved({"t-challenge": ch.challenge, "t-response": answer})
