#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Interface languages: the same screens in English, Portuguese and Spanish,
and the language choice in Preferences. The language comes from CHANCE_LANG.

CHANCE_LANG=es CHANCE_FIXTURES=/tmp/fx xvfb-run -s '-screen 0 1400x900x24' python3 tests/drive11.py OUTDIR
"""
import os
import sys
import traceback

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import gi  # noqa: E402

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, GLib  # noqa: E402

from chance import i18n  # noqa: E402
from chance.app import ChanceApp  # noqa: E402
from drive import shot  # noqa: E402

errors = []
LANG = i18n.LANG
# what a few labels must read in each language
EXPECT = {
    "en": {"watch": ("Watch thread", "Stop Watching"), "sep": ".", "prefs": "Appearance", "ago": "ago"},
    "pt_BR": {"watch": ("Vigiar thread", "Parar de vigiar"), "sep": ",", "prefs": "Aparência", "ago": "há "},
    "es": {"watch": ("Vigilar hilo", "Dejar de vigilar"), "sep": ",", "prefs": "Apariencia", "ago": "hace "},
}[LANG]


def check(cond, msg):
    if not cond:
        print("FAIL", msg, flush=True)
        errors.append(msg)
    else:
        print("ok", msg, flush=True)


def main():
    app = ChanceApp()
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
        print("language:", LANG)
        step(1500, lambda: w.open_board("tech"))
        step(2500, lambda: shot(w, f"80-catalogo-{LANG}"))

        def open_thread():
            cat = w.nav.get_visible_page()
            t = cat.store.get_item(1).value
            w.open_thread(w.site, "tech", t.id, preview=t)
        step(300, open_thread)

        def thread_texts():
            page = w.nav.get_visible_page()
            check(page.watch_btn.get_tooltip_text() in EXPECT["watch"], "dica do vigiar no idioma")
            sizes = [a.size_label for p in page.thread.posts for a in p.attachments if a.size_in_bytes]
            print("tamanhos:", sizes[:3])
            check(sizes and EXPECT["sep"] in sizes[0].split(" ")[0], "separador decimal do idioma")
            from chance import util
            when = util.post_time(page.thread.posts[0].time)
            print("hora:", when)
            check(EXPECT["ago"] in when, "tempo relativo no idioma")
        step(2500, thread_texts)
        step(400, lambda: shot(w, f"81-thread-{LANG}"))

        def prefs():
            from chance.ui.preferences import PreferencesDialog
            dlg = PreferencesDialog(w)
            state["dlg"] = dlg
            dlg.present(w)
            pages = []
            child = dlg.get_visible_page()
            print("primeira página:", child.get_title())
            for name in (EXPECT["prefs"],):
                pages.append(name)
            app_page = [p for p in _pages(dlg) if p.get_title() == EXPECT["prefs"]]
            check(bool(app_page), "página Aparência no idioma")
            if app_page:
                dlg.set_visible_page(app_page[0])
        step(500, prefs)
        step(800, lambda: shot(w, f"82-preferencias-{LANG}"))

        def pick_language():
            dlg = state["dlg"]
            row = dlg.language_row
            model = row.get_model()
            names = [model.get_string(i) for i in range(model.get_n_items())]
            print("idiomas:", names)
            check("English" in names and "Español" in names and "Português (Brasil)" in names,
                  "lista de idiomas com os nomes nativos")
            target = "Español" if LANG != "es" else "English"
            row.set_selected(names.index(target))
            check(w.settings["language"] == ("es" if target == "Español" else "en"), "idioma salvo")
            row.set_selected(0)
            check(w.settings["language"] == "", "volta a seguir o sistema")
        step(500, pick_language)
        step(300, lambda: shot(w, f"83-idioma-aviso-{LANG}"))
        run_steps()

    def _pages(dlg):
        out = []

        def walk(x):
            if isinstance(x, Adw.PreferencesPage):
                out.append(x)
            c = x.get_first_child()
            while c is not None:
                walk(c)
                c = c.get_next_sibling()
        walk(dlg)
        return out

    app.connect_after("activate", on_activate)
    app.run([sys.argv[0]])
    print("ERRORS", errors)
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    import drive
    drive.OUT = sys.argv[1] if len(sys.argv) > 1 else "/tmp/shots11"
    os.makedirs(drive.OUT, exist_ok=True)
    main()
