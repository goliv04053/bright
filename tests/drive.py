#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Drives the app against fixtures and saves screenshots of each step.

CHANCE_FIXTURES=/tmp/fx xvfb-run -s '-screen 0 1400x900x24' python3 tests/drive.py OUTDIR
"""
import os
import sys
import traceback

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import gi  # noqa: E402

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, GLib, Gsk, Gtk  # noqa: E402

from chance.app import ChanceApp  # noqa: E402

OUT = sys.argv[1] if len(sys.argv) > 1 else "/tmp/shots"
os.makedirs(OUT, exist_ok=True)
DARK = os.environ.get("CHANCE_DARK") == "1"
errors = []


def shot(widget, name):
    w, h = widget.get_width(), widget.get_height()
    paintable = Gtk.WidgetPaintable.new(widget)
    snap = Gtk.Snapshot()
    paintable.snapshot(snap, w, h)
    node = snap.to_node()
    renderer = widget.get_native().get_renderer()
    tex = renderer.render_texture(node, None)
    path = os.path.join(OUT, name + ".png")
    tex.save_to_png(path)
    print("shot", path, flush=True)


def main():
    app = ChanceApp()
    steps = []

    def step(delay, fn):
        steps.append((delay, fn))

    def run_steps(i=0):
        if i >= len(steps):
            app.quit()
            return False
        delay, fn = steps[i]

        def go():
            try:
                fn()
            except Exception:  # noqa: BLE001
                traceback.print_exc()
                errors.append(i)
            run_steps(i + 1)
            return False

        GLib.timeout_add(delay, go)
        return False

    def on_activate(_a):
        if DARK:
            Adw.StyleManager.get_default().set_color_scheme(Adw.ColorScheme.FORCE_DARK)
        w = app.window
        w.set_default_size(1300, 850)

        step(1500, lambda: shot(w, "01-testchan-boards"))
        step(100, lambda: w.open_board("tech"))
        step(2000, lambda: shot(w, "02-testchan-catalog"))

        def open_first():
            page = w.nav.get_visible_page()
            t = page.store.get_item(1).value
            w.open_thread(w.site, "tech", t.id, preview=t)
        step(100, open_first)
        step(2500, lambda: shot(w, "03-testchan-thread"))

        def popover():
            page = w.nav.get_visible_page()
            t = page.thread
            target = next(p for p in t.posts if p.replied_by)
            page.ctx.show_replies(target, page.list)
        step(100, popover)
        step(1200, lambda: shot(w, "04-replies-popover"))

        def to_4chan():
            idx = w._site_keys.index("4chan")
            w.site_dd.set_selected(idx)
        step(300, to_4chan)
        step(1500, lambda: w.open_board("g"))
        step(2000, lambda: shot(w, "05-4chan-catalog"))

        def open_4():
            page = w.nav.get_visible_page()
            t = page.store.get_item(2).value
            w.open_thread(w.site, "g", t.id, preview=t)
        step(100, open_4)
        step(2500, lambda: shot(w, "06-4chan-thread"))

        def viewer():
            page = w.nav.get_visible_page()
            a = page.thread.posts[0].attachments[0]
            w.open_attachment(a, page.thread)
        step(100, viewer)

        def shot_viewer():
            for win in Gtk.Window.list_toplevels():
                if win.__class__.__name__ == "MediaViewer":
                    shot(win, "07-viewer")
                    win.close()
        step(2000, shot_viewer)

        def narrow():
            w.set_default_size(420, 820)
        step(100, narrow)
        step(1500, lambda: shot(w, "08-narrow"))
        step(100, lambda: app.activate_action("preferences", None))

        def shot_prefs():
            shot(w, "09-preferences")
        step(1500, shot_prefs)
        run_steps()

    app.connect_after("activate", on_activate)
    # run after the app's own activate handler
    app.run([sys.argv[0]])
    return 1 if errors else 0


sys.exit(main())
