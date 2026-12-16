#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Phase 5 screenshots: the new site types, archives and the grid captcha.

python3 tests/make_fixtures.py /tmp/fx && python3 tests/make_more_fixtures.py /tmp/fx
BRIGHT_FIXTURES=/tmp/fx xvfb-run -s '-screen 0 1400x900x24' python3 tests/drive5.py OUTDIR
"""
import os
import sys
import traceback

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import gi  # noqa: E402

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import GLib  # noqa: E402

from bright.app import BrightApp  # noqa: E402
from drive import shot  # noqa: E402  (also creates OUT)

SITES = {
    "hn": {"type": "hackernews", "name": "Hacker News"},
    "reddit": {"type": "reddit", "name": "Reddit"},
    "forum": {"type": "xenforo", "name": "Fórum", "baseUrl": "forum.example", "basePath": "/community",
              "faviconPath": "/favicon.ico", "postsPerPage": 20},
    "futaba": {"type": "futaba", "name": "Futaba", "baseUrl": "www.2chan.example", "maxUploadSizeBytes": 2000000},
    "js": {"type": "jschan", "name": "jschan", "baseUrl": "jschan.example", "faviconPath": "/favicon.ico",
           "archives": [{"type": "foolfuuka", "name": "Arquivo", "baseUrl": "archive.example"}]},
}
errors = []


def main():
    app = BrightApp()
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
        w = app.window
        w.set_default_size(1300, 850)

        def setup():
            for k, d in SITES.items():
                if k not in w.settings["sites"]:
                    w.settings.add_site(k, d)
            w.reload_sites()
        step(1200, setup)

        def site(key):
            def fn():
                w.site_dd.set_selected(w._site_keys.index(key))
            return fn

        def thread(board, tid):
            return lambda: w.open_thread(w.site, board, tid)

        step(300, site("hn"))
        step(1200, lambda: w.open_board("top"))
        step(1800, lambda: shot(w, "20-hackernews-catalog"))
        step(100, thread("top", 8001))
        step(1800, lambda: shot(w, "21-hackernews-thread"))

        step(100, site("reddit"))
        step(1200, lambda: w.open_board("gnome"))
        step(2000, lambda: shot(w, "22-reddit-catalog"))
        step(100, thread("gnome", int("abc12", 36)))
        step(1800, lambda: shot(w, "23-reddit-thread"))

        step(100, site("forum"))
        step(1200, lambda: w.open_board("linux.12"))
        step(1500, lambda: shot(w, "24-xenforo-catalog"))
        step(100, thread("linux.12", 555))
        step(1800, lambda: shot(w, "25-xenforo-thread"))

        step(100, site("futaba"))
        step(1200, thread("b", 1234))
        step(1800, lambda: shot(w, "26-futaba-thread"))

        step(100, site("js"))
        step(1200, thread("g", 5000))           # gone from the site: copy from the archive
        step(2200, lambda: shot(w, "27-archived-thread"))

        def search():
            from bright.ui.search import ArchiveSearchPage
            w.nav.push(ArchiveSearchPage(w, w.site, "g", "gnome"))
        step(100, search)
        step(1800, lambda: shot(w, "28-archive-search"))

        step(100, thread("tech", 1))

        def grid():
            page = w.nav.get_visible_page()
            req = w.site.captcha_request("tech", 1) if hasattr(w.site, "captcha_request") else None
            req = req or w.site._captcha("grid")
            page.composer._ask_image(req, {})
        step(1800, grid)
        step(1500, lambda: shot(w, "29-grid-captcha"))
        run_steps()

    app.connect_after("activate", on_activate)
    app.run([sys.argv[0]])
    return 1 if errors else 0


sys.exit(main())
