# SPDX-License-Identifier: GPL-3.0-or-later
from __future__ import annotations

import os
import sys
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk  # noqa: E402

from . import APP_ID, VERSION  # noqa: E402
from .settings import Settings  # noqa: E402
from .storage import Storage  # noqa: E402
from .i18n import _  # noqa: E402

DATA = Path(__file__).parent / "data"

CSS = """
.bright-post.bright-highlight { background: alpha(@accent_bg_color, 0.15); border-radius: 8px; }
.bright-thread > row { padding: 0; }
.bright-body { font-size: 1.02em; }
.bright-thumb { padding: 0; border-radius: 6px; }
.bright-thumb picture { border-radius: 6px; }
.bright-spoiler { filter: blur(12px); }
.bright-badge { background: alpha(black, 0.65); color: white; border-radius: 4px; padding: 1px 5px;
                font-size: 0.8em; font-weight: bold; margin: 4px; }
.bright-card-pic { background: alpha(@view_fg_color, 0.06); }
.bright-catalog { padding: 8px; background: transparent; }
.bright-catalog > child { padding: 6px; }
.bright-nsfw { color: @error_color; font-size: 0.75em; font-weight: bold; }
.bright-quote-popover > contents { padding: 0; }
.bright-viewer-stage { background: black; }
.bright-row-thumb { border-radius: 6px; background: alpha(@view_fg_color, 0.08); }
.bright-count { background: @accent_bg_color; color: @accent_fg_color; border-radius: 99px; padding: 0 7px;
                font-size: 0.8em; font-weight: bold; min-width: 12px; }
.bright-filtered { border-left: 4px solid @accent_color; }
.bright-post.bright-nested { border-left: 2px solid alpha(@borders, 0.9); padding-left: 8px; }
.bright-hidden-stub { opacity: 0.6; }
.bright-collapse { min-width: 24px; min-height: 24px; padding: 0; margin: -4px 0; }
.bright-new-marker { color: @accent_color; font-weight: bold; font-size: 0.85em; }
.bright-strip-item { padding: 2px; border-radius: 6px; border: 2px solid transparent; }
.bright-strip-current { border-color: @accent_color; }
.bright-composer-revealer { background: @headerbar_bg_color; border-top: 1px solid alpha(currentColor, .15); }
.bright-composer-text { background: transparent; min-height: 72px; }
.bright-file-chip { padding: 4px; }
.bright-captcha-cell { background: transparent; border-radius: 0; box-shadow: none; min-width: 0; min-height: 0; padding: 0; border: 1px solid alpha(white, .4); }
.bright-captcha-cell:hover { background: alpha(@accent_bg_color, .15); }
.bright-captcha-choice { padding: 4px; border-radius: 8px; border: 3px solid transparent; }
.bright-captcha-choice:checked { background: alpha(@accent_bg_color, .25); border-color: @accent_bg_color; }
.bright-captcha-cell:checked { background: alpha(@accent_bg_color, .45); outline: 2px solid @accent_bg_color; outline-offset: -2px; }
"""


class BrightApp(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.DEFAULT_FLAGS)
        self.settings = None
        self.storage = None
        self.window = None
        self.watcher = None

    def do_startup(self):
        Adw.Application.do_startup(self)
        from .ui import webpost
        webpost.match_user_agent()   # before any request, so cf_clearance stays valid
        display = Gdk.Display.get_default()
        provider = Gtk.CssProvider()
        provider.load_from_string(CSS) if hasattr(provider, "load_from_string") else \
            provider.load_from_data(CSS.encode())
        Gtk.StyleContext.add_provider_for_display(display, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        # colour theme + text size, reloaded when the preferences change
        self.theme_provider = Gtk.CssProvider()
        Gtk.StyleContext.add_provider_for_display(display, self.theme_provider,
                                                  Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1)
        icons = DATA / "icons"
        if icons.is_dir():
            Gtk.IconTheme.get_for_display(display).add_search_path(str(icons))

        for name, cb, accels in (
            ("quit", lambda *_args: self.quit(), ["<Control>q"]),
            ("about", self._about, []),
            ("preferences", self._prefs, ["<Control>comma"]),
            ("shortcuts", self._shortcuts, ["<Control>question"]),
        ):
            act = Gio.SimpleAction.new(name, None)
            act.connect("activate", cb)
            self.add_action(act)
            if accels:
                self.set_accels_for_action(f"app.{name}", accels)

        open_thread = Gio.SimpleAction.new("open-thread", GLib.VariantType.new("(ssx)"))
        open_thread.connect("activate", self._open_thread)
        self.add_action(open_thread)

    def do_activate(self):
        if self.window is None:
            from .ui.window import BrightWindow
            from .watcher import ThreadWatcher
            self.settings = Settings()
            self.apply_theme()
            self.storage = Storage()
            self.storage.prune_history(self.settings["history_days"])
            self.watcher = ThreadWatcher(self, self.settings, self.storage)
            self.window = BrightWindow(self, self.settings, self.storage)
            self.watcher.start()
            sm = Adw.StyleManager.get_default()
            sm.connect("notify::high-contrast", lambda *_: self._style_changed())
            sm.connect("notify::dark", lambda *_: self._style_changed())
        self.window.present()

    def apply_theme(self):
        from . import themes
        themes.apply(self, self.settings.data)

    def _style_changed(self):
        # post colours are baked into markup: re-apply the theme and rebind
        if getattr(self, "_restyling", False):
            return
        self._restyling = True
        try:
            self.apply_theme()
            if self.window is not None:
                self.window.refilter_pages()
        finally:
            self._restyling = False

    def change_text_scale(self, step: int):
        """Ctrl++ / Ctrl+− / Ctrl+0 on posts and cards (step 0 resets)."""
        cur = int(self.settings["text_scale"] or 100)
        new = 100 if step == 0 else max(70, min(160, cur + step))
        if new != cur:
            self.settings["text_scale"] = new
            self.apply_theme()
        if self.window is not None:
            old = getattr(self, "_zoom_toast", None)
            if old is not None:
                old.dismiss()
            toast = Adw.Toast(title=_("Text at {percent}%").format(percent=new), timeout=2, priority=Adw.ToastPriority.HIGH)
            self._zoom_toast = toast
            self.window.toasts.add_toast(toast)
        return new

    def _open_thread(self, _act, value):
        self.activate()
        site, board, thread_id = value.unpack()
        if site:
            self.window.open_thread_by_key(site, board, thread_id)
        else:
            self.window.show_side("watched")

    def _about(self, *_a):
        about = Adw.AboutDialog(
            application_name="Bright",
            application_icon=APP_ID,
            version=VERSION,
            developer_name="Claude (Anthropic)",
            license_type=Gtk.License.GPL_3_0,
            website="https://github.com/goliv04053/bright",
            issue_url="https://github.com/goliv04053/bright/issues",
            comments=_("Browser for imageboards, forums, Reddit and Hacker News, made for GNOME. "
                       "Based on Chance, by Callum Moffat."),
        )
        about.set_developers([_("Claude (Anthropic), 2026, at Gabriel's request")])
        about.set_artists(["Gabriel", "Luis Felipe"])
        about.add_credit_section(_("Based on"), [_("Chance, by Callum Moffat") + " https://github.com/moffatman/chan"])
        about.add_legal_section("Chance", "© Callum Moffat", Gtk.License.GPL_3_0, None)
        about.present(self.window)

    def _shortcuts(self, *_):
        from .ui import shortcuts
        shortcuts.show(self.window)

    def _prefs(self, *_):
        from .ui.preferences import PreferencesDialog
        PreferencesDialog(self.window).present(self.window)


def main(argv=None) -> int:
    argv = list(argv if argv is not None else sys.argv)
    if os.environ.get("BRIGHT_FIXTURES"):
        # Separate instance when running against test fixtures
        os.environ.setdefault("XDG_CONFIG_HOME", os.path.join(os.environ["BRIGHT_FIXTURES"], ".config"))
        os.environ.setdefault("XDG_DATA_HOME", os.path.join(os.environ["BRIGHT_FIXTURES"], ".data"))
    return BrightApp().run(argv)
