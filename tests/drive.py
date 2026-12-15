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
            # pick the thread with the most images so the gallery has something to show
            best = max((page.store.get_item(i).value for i in range(page.store.get_n_items())),
                       key=lambda t: t.image_count)
            w.open_thread(w.site, "g", best.id, preview=best)
        step(100, open_4)
        step(2500, lambda: shot(w, "06-4chan-thread"))

        def viewer():
            page = w.nav.get_visible_page()
            a = page.thread.posts[0].attachments[0]
            w.open_attachment(a, page.thread, page=page)
        step(100, viewer)

        def viewer_win():
            return next(x for x in Gtk.Window.list_toplevels() if x.__class__.__name__ == "MediaViewer")

        step(2000, lambda: shot(viewer_win(), "07-viewer"))
        step(100, lambda: viewer_win().image.set_scale(2.0))
        step(800, lambda: shot(viewer_win(), "07b-viewer-zoom"))
        step(100, lambda: viewer_win().rotate())
        step(800, lambda: shot(viewer_win(), "07c-viewer-rotated"))
        step(100, lambda: viewer_win().grid_btn.set_active(True))
        step(1200, lambda: shot(viewer_win(), "07d-viewer-grid"))

        def to_video():
            v = viewer_win()
            idx = next((i for i, a in enumerate(v.attachments) if a.type.is_video), None)
            if idx is None:
                print("sem vídeo nesta thread", flush=True)
                return
            v.go_to(idx)
        step(100, to_video)
        step(2500, lambda: shot(viewer_win(), "07e-viewer-video"))
        step(100, lambda: viewer_win().goto_post())
        def check_goto():
            page = w.nav.get_visible_page()
            print("highlight", page.highlight, "scroll", page.scroller.get_vadjustment().get_value(), flush=True)
            shot(w, "07f-goto-post")
        step(800, check_goto)

        def phase3():
            page = w.nav.get_visible_page()
            page.watch_btn.set_active(True)
            page.save_btn.set_active(True)
            # save + hide a post through the same code the menu uses
            p = page.thread.posts[2]
            w.storage.set_post_saved(w.site.key, p, True)
            w.storage.set_post_hidden(w.site.key, p.board, p.thread_id, p.id, True)
        step(100, phase3)
        step(800, lambda: shot(w, "10-thread-saved-watched"))

        def post_menu():
            page = w.nav.get_visible_page()
            page.show_post_menu(page.thread.posts[1], page.list, 200, 200)
        step(100, post_menu)
        step(600, lambda: None)

        def fake_new_posts():
            # pretend the user had only seen up to the 5th post, then let the watcher run
            page = w.nav.get_visible_page()
            t = page.thread
            w.storage._upsert(w.site.key, t.board, t.id, last_seen_post=t.posts[4].id, unseen=0)
            app.watcher.check_now()
        step(100, fake_new_posts)
        step(1500, lambda: w.show_side("watched"))
        step(600, lambda: shot(w, "11-watched"))
        step(100, lambda: w.show_side("saved"))
        step(600, lambda: shot(w, "12-saved"))
        step(100, lambda: w.show_side("history"))
        step(600, lambda: shot(w, "13-history"))

        def add_filters():
            w.settings["filters"] = "/Fedora/i;highlight\n/Rust/\n/funcionou/i;highlight;reply\n"
            w.refilter_pages()
            w.new_tab()
            w.open_board("g")
        step(100, add_filters)
        step(1800, lambda: shot(w, "14-filters-catalog-tab"))

        def narrow():
            w.set_default_size(420, 820)
        step(100, narrow)
        step(1500, lambda: shot(w, "08-narrow"))
        step(100, lambda: w.set_default_size(1300, 850))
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
