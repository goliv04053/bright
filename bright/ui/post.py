# SPDX-License-Identifier: GPL-3.0-or-later
"""Widget showing one post (lib/widgets/post_row.dart)."""
from __future__ import annotations

from html import escape

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gtk, Pango  # noqa: E402

from ..models import Post, Thread  # noqa: E402
from ..spans import Palette, to_markup  # noqa: E402
from .. import settings as prefs  # noqa: E402
from ..util import local_time, post_time  # noqa: E402
from . import images  # noqa: E402
from ..i18n import _, ngettext  # noqa: E402


_DEFAULT_NAMES = {"anonymous", "anonyme", "anonymer", "anônimo", "anonimo", "anon", "аноним", "anonim",
                  "名無し", "としあき", "nameless", ""}


def _is_default_name(name):
    return (name or "").strip().lower() in _DEFAULT_NAMES


def palette() -> Palette:
    from .. import settings, themes
    sm = Adw.StyleManager.get_default()
    hc = sm.get_high_contrast()
    if sm.get_dark():
        pal = Palette(quote="#8fbf3f", pink="#f08a96", blue="#8fa2f0", quotelink="#ff7b72",
                      dim="#9a9996", spoiler_bg="#5e5c64", link="#78aeed")
        if hc:
            pal = Palette(quote="#b5e48c", pink="#ffbec8", blue="#c0caff", quotelink="#ffb3ab",
                          dim="#deddda", spoiler_bg="#9a9996", link="#99c1f1")
    elif hc:
        pal = Palette(quote="#3a5a00", pink="#9b1b3a", blue="#2a3a9c", quotelink="#a51d2d",
                      dim="#3d3846", spoiler_bg="#241f31", link="#0b4fa8")
    else:
        pal = Palette()
    cur = settings.current()
    theme = themes.theme_for(cur.data) if cur is not None and not hc else None
    if theme is not None:
        if theme.quote:
            pal.quote = theme.quote
        pal.quotelink = theme.accent
        pal.link = theme.accent
        pal.dim = themes.mix(theme.text, theme.background, 0.45)
        pal.spoiler_bg = theme.text
    return pal


def high_contrast() -> bool:
    return Adw.StyleManager.get_default().get_high_contrast()


def header_colors() -> dict:
    """Name, capcode, (Você) and score colours for the post header. In high
    contrast they are dropped: the words and bold weight carry the meaning."""
    sm = Adw.StyleManager.get_default()
    if sm.get_high_contrast():
        return {}
    if sm.get_dark():
        return {"accent": "#78aeed", "capcode": "#ff7b63", "name": "#8ff0a4", "score": "#ffa348"}
    return {"accent": "#1c71d8", "capcode": "#c01c28", "name": "#26a269", "score": "#c64600"}


def fg(color: str | None, markup: str) -> str:
    return f'<span foreground="{color}">{markup}</span>' if color else markup


def poster_id_color(poster_id: str) -> str:
    h = 0
    for ch in poster_id:
        h = (h * 31 + ord(ch)) & 0xFFFFFF
    hue = h % 360
    import colorsys
    r, g, b = colorsys.hls_to_rgb(hue / 360, 0.45, 0.55)
    return f"#{int(r * 255):02x}{int(g * 255):02x}{int(b * 255):02x}"


class AttachmentThumb(Gtk.Button):
    def __init__(self, attachment, size: int = 120, on_open=None):
        super().__init__()
        self.attachment = attachment
        self.add_css_class("flat")
        self.add_css_class("bright-thumb")
        self.set_tooltip_text(f"{attachment.filename}\n{attachment.size_label}")
        kind = (_("Video") if attachment.type.is_video else _("Link") if attachment.type.value == "url"
                else _("File") if attachment.type.value in ("mp3", "pdf", "swf") else _("Image"))
        spoken = f"{kind}: {attachment.filename or attachment.url}"
        if attachment.spoiler:
            spoken += " " + _("(spoiler)")
        self.update_property([Gtk.AccessibleProperty.LABEL], [spoken])
        overlay = Gtk.Overlay()
        pic = Gtk.Picture(content_fit=Gtk.ContentFit.COVER, can_shrink=True)
        w, h = attachment.width or size, attachment.height or size
        if w >= h:
            pw, ph = size, max(40, int(size * h / max(w, 1)))
        else:
            pw, ph = max(40, int(size * w / max(h, 1))), size
        pic.set_size_request(pw, ph)
        overlay.set_child(pic)
        if attachment.type.value == "url" and not attachment.thumbnail_url:
            from urllib.parse import urlsplit
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, valign=Gtk.Align.CENTER)
            box.append(Gtk.Image(icon_name="web-browser-symbolic", pixel_size=32))
            host = Gtk.Label(label=urlsplit(attachment.url).netloc.removeprefix("www."),
                             ellipsize=Pango.EllipsizeMode.END, max_width_chars=14)
            host.add_css_class("caption")
            box.append(host)
            box.set_size_request(pw, min(ph, 90))
            overlay.set_child(box)
        if attachment.type.is_video or attachment.type.value in ("mp3", "pdf", "swf", "url"):
            badge = Gtk.Label(label=attachment.ext.lstrip(".").upper() or attachment.type.value.upper())
            badge.add_css_class("bright-badge")
            badge.set_halign(Gtk.Align.END)
            badge.set_valign(Gtk.Align.END)
            overlay.add_overlay(badge)
        if attachment.spoiler and prefs.get("hide_spoilers"):
            sp = Gtk.Label(label=_("Spoiler"))
            sp.add_css_class("bright-badge")
            sp.set_halign(Gtk.Align.CENTER)
            sp.set_valign(Gtk.Align.CENTER)
            overlay.add_overlay(sp)
            pic.add_css_class("bright-spoiler")
        self.set_child(overlay)
        if attachment.thumbnail_url:
            images.set_picture(pic, attachment.thumbnail_url)
        if on_open:
            self.connect("clicked", lambda *_: on_open(attachment))


class PostWidget(Gtk.Box):
    """Renders a post. ``ctx`` is the ThreadContext from ui/thread.py and
    provides: site, thread, open_attachment(a), on_link(uri, widget),
    show_replies(post, widget)."""

    def __init__(self, ctx, post: Post | None = None, *, in_popover: bool = False):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.ctx = ctx
        self.in_popover = in_popover
        self.add_css_class("bright-post")
        self.set_margin_top(8)
        self.set_margin_bottom(8)
        self.set_margin_start(12)
        self.set_margin_end(12)

        self.header = Gtk.Label(xalign=0, wrap=True, wrap_mode=Pango.WrapMode.WORD_CHAR, hexpand=True)
        self.header.add_css_class("caption")
        self.header.connect("activate-link", self._on_link)
        # Tree mode: a button before the header collapses the replies under the post
        self.header_row = Gtk.Box(spacing=4)
        self.collapse_btn = Gtk.Button(visible=False, valign=Gtk.Align.CENTER)
        self.collapse_btn.add_css_class("flat")
        self.collapse_btn.add_css_class("circular")
        self.collapse_btn.add_css_class("bright-collapse")
        self.collapse_btn.connect("clicked", self._on_collapse)
        self.header_row.append(self.collapse_btn)
        # same width as the button, so posts without replies line up in a tree
        self.collapse_spacer = Gtk.Box(width_request=24, visible=False)
        self.header_row.append(self.collapse_spacer)
        self.header_row.append(self.header)
        self.append(self.header_row)

        # media beside the text for one attachment, above it for several
        self.content = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        self.append(self.content)
        self.media = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6, valign=Gtk.Align.START)
        self.content.append(self.media)

        self.body = Gtk.Label(xalign=0, yalign=0, wrap=True, wrap_mode=Pango.WrapMode.WORD_CHAR,
                              selectable=True, use_markup=True)
        self.body.set_focusable(False)
        self.body.add_css_class("bright-body")
        self.body.connect("activate-link", self._on_link)
        self.body.set_hexpand(True)
        self.content.append(self.body)

        # collapsed stub for hidden/filtered posts
        self.stub = Gtk.Box(spacing=8, visible=False)
        self.stub.add_css_class("bright-hidden-stub")
        self.stub_label = Gtk.Label(xalign=0, hexpand=True, ellipsize=Pango.EllipsizeMode.END)
        self.stub_label.add_css_class("caption")
        show = Gtk.Button(label=_("Show"))
        show.add_css_class("flat")
        show.add_css_class("caption")
        show.connect("clicked", lambda *_: self.post and self.ctx.reveal(self.post))
        self.stub.append(self.stub_label)
        self.stub.append(show)
        self.append(self.stub)

        self.replies_btn = Gtk.Button(halign=Gtk.Align.START)
        self.replies_btn.add_css_class("flat")
        self.replies_btn.add_css_class("caption")
        self.replies_btn.connect("clicked", self._on_replies)
        self.append(self.replies_btn)

        menu_click = Gtk.GestureClick(button=3)
        menu_click.connect("pressed", self._on_menu_click)
        self.add_controller(menu_click)
        long_press = Gtk.GestureLongPress(touch_only=True)
        long_press.connect("pressed", lambda _g, x, y: self._open_menu(x, y))
        self.add_controller(long_press)

        self.post = None
        self.row = None
        if post is not None:
            self.bind(post)

    def bind(self, post: Post, row=None) -> None:
        """row: the tree.Row when the thread is shown as a tree."""
        self.post = post
        self.row = row
        ctx = self.ctx
        depth = 0 if self.in_popover else (row.depth if row is not None else post.depth)
        self.set_margin_start(12 + min(depth, 8) * 16)
        has_kids = row is not None and row.n_children > 0 and not self.in_popover
        self.collapse_btn.set_visible(has_kids)
        self.collapse_spacer.set_visible(row is not None and not has_kids and not self.in_popover)
        collapsed = has_kids and row.collapsed
        if has_kids:
            self.collapse_btn.set_icon_name("pan-end-symbolic" if collapsed else "pan-down-symbolic")
            tip = (ngettext("Show {n} reply", "Show {n} replies", row.n_descendants) if collapsed
                   else ngettext("Hide {n} reply", "Hide {n} replies", row.n_descendants)).format(n=row.n_descendants)
            self.collapse_btn.set_tooltip_text(tip)
            self.collapse_btn.update_property([Gtk.AccessibleProperty.LABEL], [tip])
            self.collapse_btn.update_state([Gtk.AccessibleState.EXPANDED], [int(not collapsed)])
        if depth and not self.in_popover:
            self.add_css_class("bright-nested")
        else:
            self.remove_css_class("bright-nested")
        reason = None if self.in_popover else getattr(ctx, "hidden_reason", lambda p: None)(post)
        self.stub.set_visible(reason is not None)
        for w in (self.header_row, self.content, self.replies_btn):
            w.set_visible(reason is None)
        if reason is not None:
            self.stub_label.set_label(_("No. {id} hidden ({reason})").format(id=post.id, reason=reason))
            return
        # page marker of a forum thread (pages not loaded): only the text
        self.header_row.set_visible(post.id > 0)
        fres = getattr(ctx, "filter_result", lambda p: None)(post)
        if fres is not None and fres.highlight is not None:
            self.add_css_class("bright-filtered")
        else:
            self.remove_css_class("bright-filtered")
        pal = palette()
        thread: Thread | None = ctx.thread
        op_id = thread.id if thread else post.thread_id

        col = header_colors()
        parts = []
        if getattr(ctx, "first_new_id", None) == post.id and not self.in_popover:
            parts.append(fg(col.get("accent"), "<b>● " + _("new") + "</b>"))
        if fres is not None and fres.highlight is not None:
            parts.append(fg(col.get("accent"), "<b>" + _("Highlighted by a filter") + "</b>"))
        if post.subject and not post.is_op:
            parts.append(f"<b>{escape(post.subject)}</b>")
        name = escape(post.name or "Anonymous")
        if post.capcode is not None:
            parts.append(fg(col.get("capcode"), f"<b>{name} ## {escape(post.capcode)}</b>"))
        elif not (prefs.get("hide_default_names") and _is_default_name(post.name)) or post.trip:
            parts.append(fg(col.get("name"), f"<b>{name}</b>"))
        if post.trip:
            parts.append(fg(col.get("name"), escape(post.trip)))
        if post.id in (getattr(ctx, "you_ids", None) or ()):
            parts.append(fg(col.get("accent"), "<b>" + _("(You)") + "</b>"))
        if post.poster_id and prefs.get("show_ids"):
            c = poster_id_color(post.poster_id)
            parts.append(f'<span background="{c}" foreground="white"> {escape(post.poster_id)} </span>')
        if post.flag and prefs.get("show_flags"):
            parts.append(f'<span foreground="{pal.dim}">[{escape(post.flag.name)}]</span>')
        if post.score is not None:
            parts.append(fg(col.get("score"), f"▲ {post.score}"))
        parts.append(f'<span foreground="{pal.dim}">{escape(post_time(post.time))}</span>')
        parts.append(f'<a href="post:{post.id}"><span foreground="{pal.dim}" underline="none">'
                     + _("No. {id}").format(id=post.id) + '</span></a>')
        if collapsed:
            parts.append(fg(col.get("accent"), "<b>" + ngettext("+{n} reply", "+{n} replies", row.n_descendants)
                            .format(n=row.n_descendants) + "</b>"))
        if post.is_op and thread is not None:
            if thread.is_sticky:
                parts.append(f'<span foreground="{pal.dim}">' + _("(pinned)") + "</span>")
            if thread.is_locked:
                parts.append(f'<span foreground="{pal.dim}">' + _("(locked)") + "</span>")
            if thread.is_archived:
                parts.append(f'<span foreground="{pal.dim}">' + _("(archived)") + "</span>")
        self.header.set_markup("  ".join(parts))
        self.header.set_tooltip_text(local_time(post.time))

        child = self.media.get_first_child()
        while child is not None:
            nxt = child.get_next_sibling()
            self.media.remove(child)
            child = nxt
        base = int(prefs.get("thumb_size") or 120)
        size = int(base * 1.5) if post.is_op and not self.in_popover else base
        for a in post.attachments:
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            box.append(AttachmentThumb(a, size=size, on_open=ctx.open_attachment))
            info = Gtk.Label(label=a.size_label, xalign=0)
            info.add_css_class("caption")
            info.add_css_class("dim-label")
            box.append(info)
            self.media.append(box)
        if post.attachment_deleted and not post.attachments:
            gone = Gtk.Label(label=_("File deleted"), xalign=0)
            gone.add_css_class("dim-label")
            self.media.append(gone)
        hide_thumbs = fres is not None and fres.hide_thumbnails
        self.media.set_visible(bool(self.media.get_first_child()) and not hide_thumbs)
        self.content.set_orientation(Gtk.Orientation.VERTICAL if len(post.attachments) > 1
                                     else Gtk.Orientation.HORIZONTAL)

        you = getattr(ctx, "you_ids", None) or set()
        markup = to_markup(ctx.site.spans(post), pal, op_id=op_id, you_ids=you, thread_id=post.thread_id)
        try:
            self.body.set_markup(markup)
        except Exception:  # noqa: BLE001 - never lose a post because of bad markup
            self.body.set_text(post.text)
        # links in the text are reachable with Tab; plain text stays out of the way
        self.body.set_focusable("<a " in markup)
        self.body.set_visible(bool(markup.strip()))

        n = len(post.replied_by)
        if collapsed and not prefs.get("tree_collapsed_show_body"):
            # Chance: collapsed posts show only their header unless "Collapsed posts show body"
            self.content.set_visible(False)
            self.replies_btn.set_visible(False)
            return
        self.content.set_visible(True)
        self.replies_btn.set_visible(n > 0)
        if n:
            self.replies_btn.set_label(ngettext("{n} reply", "{n} replies", n).format(n=n))

    # --- interaction -----------------------------------------------------
    def _on_menu_click(self, gesture, _n, x, y):
        gesture.set_state(Gtk.EventSequenceState.CLAIMED)
        self._open_menu(x, y)

    def open_menu_from_keyboard(self):
        """Shift+F10 or the Menu key: open the post menu by its header."""
        self._open_menu(24, 12)

    def _open_menu(self, x, y):
        if self.post is not None and hasattr(self.ctx, "post_menu"):
            self.ctx.post_menu(self.post, self, x, y)

    def _on_link(self, label, uri):
        self.ctx.on_link(uri, label)
        return True

    def _on_collapse(self, *_):
        if self.row is not None and hasattr(self.ctx, "toggle_collapse"):
            self.ctx.toggle_collapse(self.row)

    def _on_replies(self, *_):
        if self.post is not None:
            self.ctx.show_replies(self.post, self.replies_btn)
