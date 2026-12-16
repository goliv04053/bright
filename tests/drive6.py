#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Phase 6 screenshots: preferences pages, colour themes, shortcuts and About.

BRIGHT_FIXTURES=/tmp/fx xvfb-run -s '-screen 0 1400x900x24' python3 tests/drive6.py OUTDIR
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
from drive import shot  # noqa: E402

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

    def on_activate(_a):
        w = app.window
        w.set_default_size(1300, 850)
        step(1500, lambda: w.open_board("tech"))

        def open_first():
            page = w.nav.get_visible_page()
            t = page.store.get_item(1).value
            w.open_thread(w.site, "tech", t.id, preview=t)
        step(1800, open_first)

        def prefs():
            from bright.ui.preferences import PreferencesDialog
            d = PreferencesDialog(w)
            d.present(w)
            state["prefs"] = d
        step(2000, prefs)

        for name, shot_name in (("Aparência", "30-prefs-aparencia"), ("Comportamento", "31-prefs-comportamento"),
                                ("Dados", "32-prefs-dados")):
            def show(name=name):
                d = state["prefs"]
                page = next(p for p in _pages(d) if p.get_title() == name)
                d.set_visible_page(page)
            step(300, show)
            step(900, lambda n=shot_name: shot(w, n))
        step(100, lambda: state["prefs"].close())

        for key, shot_name in (("yotsuba", "33-tema-yotsuba"), ("tomorrow", "34-tema-tomorrow"),
                               ("yotsuba-b", "35-tema-yotsuba-b")):
            def theme(key=key):
                w.settings["theme"] = key
                app.apply_theme()
                w.refilter_pages()
            step(300, theme)
            step(1200, lambda n=shot_name: shot(w, n))

        def big():
            w.settings["theme"] = "system"
            w.settings["text_scale"] = 125
            w.settings["thumb_size"] = 170
            w.settings["absolute_time"] = True
            w.settings["hide_default_names"] = True
            app.apply_theme()
            w.refilter_pages()
        step(300, big)
        step(1200, lambda: shot(w, "36-texto-maior-data"))

        def reset():
            for k, v in (("text_scale", 100), ("thumb_size", 120), ("absolute_time", False),
                         ("hide_default_names", False)):
                w.settings[k] = v
            app.apply_theme()
            w.refilter_pages()
        step(100, reset)

        def keys():
            from bright.ui import shortcuts
            state["keys"] = shortcuts.show(w)
        step(300, keys)
        step(1200, lambda: shot(state["keys"], "37-atalhos"))
        step(100, lambda: state["keys"].close())
        step(300, lambda: app.activate_action("about", None))
        step(1200, lambda: shot(w, "38-sobre"))
        run_steps()

    app.connect_after("activate", on_activate)
    app.run([sys.argv[0]])
    return 1 if errors else 0


def _pages(dialog):
    """Adw.PreferencesPage children of a PreferencesDialog."""
    from gi.repository import Adw, Gtk
    out = []

    def walk(wd):
        c = wd.get_first_child()
        while c is not None:
            if isinstance(c, Adw.PreferencesPage):
                out.append(c)
            else:
                walk(c)
            c = c.get_next_sibling()
    walk(dialog)
    _ = Gtk
    return out


if __name__ == "__main__":
    sys.exit(main())
