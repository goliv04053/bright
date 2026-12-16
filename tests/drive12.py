#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Bright 2.0 screenshots: the site list that ships with the app, and the About window.

BRIGHT_FIXTURES=/tmp/fx xvfb-run -s '-screen 0 1400x900x24' python3 tests/drive12.py OUTDIR
Runs in any language.
"""
import os
import sys
import traceback

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import gi  # noqa: E402

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, GLib  # noqa: E402

import drive  # noqa: E402
from bright.app import BrightApp  # noqa: E402

errors = []


def _rows(expander):
    """Adw.ActionRow children added to an Adw.ExpanderRow."""
    out = []

    def walk(wd):
        c = wd.get_first_child()
        while c is not None:
            if isinstance(c, Adw.ActionRow):
                out.append(c)
            walk(c)
            c = c.get_next_sibling()
    walk(expander)
    return out


def main():
    app = BrightApp()
    steps = []
    state = {}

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
        step(1500, lambda: w.open_board("tech"))

        def prefs():
            from bright.ui.preferences import PreferencesDialog
            d = PreferencesDialog(w)
            d.present(w)
            state["prefs"] = d
        step(1500, prefs)

        def expand():
            d = state["prefs"]
            d.catalog_row.set_expanded(True)
        step(500, expand)

        def check():
            titles = [r.get_title() for r in _rows(state["prefs"].catalog_row)]
            print("known sites shown:", len(titles))
            if len(titles) < 30:
                errors.append("too few known sites: %d" % len(titles))
            if any("testchan" in t for t in titles):
                errors.append("testchan is still listed")
            if "lainchan" not in titles:
                errors.append("lainchan missing")
        step(600, check)
        step(300, lambda: drive.shot(w, "90-sites-conhecidos"))
        step(100, lambda: state["prefs"].close())
        step(300, lambda: app.activate_action("about", None))
        step(1200, lambda: drive.shot(w, "91-sobre"))
        run_steps()

    app.connect_after("activate", on_activate)
    app.run([sys.argv[0]])
    print("ERRORS", errors)
    return 1 if errors else 0


if __name__ == "__main__":
    drive.OUT = sys.argv[1] if len(sys.argv) > 1 else "/tmp/shots12"
    os.makedirs(drive.OUT, exist_ok=True)
    sys.exit(main())
