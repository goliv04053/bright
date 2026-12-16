#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Quick board switcher (Ctrl+K) screenshots and checks.

BRIGHT_FIXTURES=/tmp/fx xvfb-run -s '-screen 0 1400x900x24' python3 tests/drive13.py OUTDIR
Needs tests/make_fixtures.py and tests/make_more_fixtures.py in the same folder.
"""
import os
import sys
import traceback

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import gi  # noqa: E402

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import GLib  # noqa: E402

import drive  # noqa: E402
from bright.app import BrightApp  # noqa: E402

SITES = {
    "reddit": {"type": "reddit", "name": "Reddit"},
    "hn": {"type": "hackernews", "name": "Hacker News"},
}
errors = []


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

    def names(dlg):
        out = []
        i = 0
        while (row := dlg.list.get_row_at_index(i)) is not None:
            out.append((row.entry.site_key, row.entry.board.name, row.entry.synthetic))
            i += 1
        return out

    def expect(cond, msg):
        if not cond:
            print("FAIL", msg, flush=True)
            errors.append(msg)

    def on_activate(_a):
        w = app.window
        w.set_default_size(1300, 850)

        def setup():
            for k, d in SITES.items():
                if k not in w.settings["sites"]:
                    w.settings.add_site(k, d)
            w.reload_sites(open_last_board=False)
            if "art" not in w.settings.favorites("examplechan"):
                w.settings.toggle_favorite("examplechan", "art")
            if "gnome" not in w.settings.favorites("reddit"):
                w.settings.toggle_favorite("reddit", "gnome")
        step(1200, setup)
        step(1200, lambda: w.open_board("tech"))

        def open_switcher():
            w.activate_action("win.switch-board", None)
            state["dlg"] = w.get_visible_dialog()
            expect(state["dlg"] is not None, "Ctrl+K action opened no dialog")
        step(1200, open_switcher)

        def empty():
            got = names(state["dlg"])
            print("empty query:", got, flush=True)
            expect(got and got[0][1] == "art", "favorites first with no query")
            expect(any(n == "gnome" for _s, n, _x in got), "favorite of another site listed")
            expect(any(n == "tech" for _s, n, _x in got), "used board listed")
        step(1500, empty)
        step(100, lambda: drive.shot(w, "95-troca-de-board"))

        def typed(text):
            return lambda: state["dlg"].entry.set_text(text)

        step(100, typed("te"))

        def te():
            got = names(state["dlg"])
            print("te:", got[:6], flush=True)
            expect(got and got[0][1] == "tech", "prefix match first")
        step(400, te)
        step(100, lambda: drive.shot(w, "96-troca-busca"))

        step(100, typed("tehc"))
        step(400, lambda: expect(names(state["dlg"])[:1] and names(state["dlg"])[0][1] == "tech",
                                 "typo tehc finds tech"))
        step(100, typed("linx"))
        step(400, lambda: expect(any(n == "linux" for _s, n, _x in names(state["dlg"])),
                                 "typo linx finds r/linux"))

        step(100, typed("fedora"))

        def fedora():
            got = names(state["dlg"])
            print("fedora:", got, flush=True)
            expect(any(n == "Fedora" and not syn for _s, n, syn in got), "reddit search result shown")
            expect(not any(syn for _s, _n, syn in got), "no guessed board when the search found it")
        step(1500, fedora)
        step(100, lambda: drive.shot(w, "97-troca-reddit"))

        step(100, typed("zzqqx"))

        def guess():
            got = names(state["dlg"])
            print("zzqqx:", got, flush=True)
            expect(got == [("reddit", "zzqqx", True)], "only the guessed subreddit is offered")
        step(1200, guess)

        step(100, typed("xyz kkk"))
        step(800, lambda: expect(state["dlg"].stack.get_visible_child_name() == "empty", "no results page"))
        step(100, lambda: drive.shot(w, "98-troca-nada"))

        step(100, typed("gnome"))

        def enter():
            state["dlg"].entry.emit("activate")
        step(400, enter)

        def opened():
            page = w.nav.get_visible_page()
            print("opened:", page.site.key, page.board, flush=True)
            expect(page.site.key == "reddit" and page.board == "gnome", "Enter opened r/gnome")
            expect(w.site.key == "reddit", "sidebar switched to Reddit")
            expect(w.get_visible_dialog() is None, "dialog closed")
        step(1500, opened)
        step(100, lambda: drive.shot(w, "99-troca-aberto"))
        run_steps()

    app.connect_after("activate", on_activate)
    app.run([sys.argv[0]])
    print("ERRORS", errors)
    return 1 if errors else 0


if __name__ == "__main__":
    drive.OUT = sys.argv[1] if len(sys.argv) > 1 else "/tmp/shots13"
    os.makedirs(drive.OUT, exist_ok=True)
    sys.exit(main())
