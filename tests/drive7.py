#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""HIG pass, part 1 (tabs and shortcuts): tab context menu, loading/attention
indicators, narrow window with the tab overview, Ctrl+L, sidebar toggle,
shortcuts window.

BRIGHT_FIXTURES=/tmp/fx xvfb-run -s '-screen 0 1400x900x24' python3 tests/drive7.py OUTDIR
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


def check(cond, msg):
    if not cond:
        print("FAIL", msg, flush=True)
        errors.append(msg)
    else:
        print("ok", msg, flush=True)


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

        def open_two():
            page = w.nav.get_visible_page()
            t = page.store.get_item(1).value
            w.open_thread(w.site, "tech", t.id, preview=t)
            t2 = page.store.get_item(0).value
            w.open_thread(w.site, "tech", t2.id, preview=t2, new_tab=True)
        step(1800, open_two)

        def menu():
            tv = w.tab_view
            check(tv.get_n_pages() == 2, "duas abas")
            first = tv.get_nth_page(0)
            w._on_tab_menu(tv, first)
            labels = [w._tab_menu.get_item_link(i, "section").get_item_attribute_value(j, "label").unpack()
                      for i in range(w._tab_menu.get_n_items())
                      for j in range(w._tab_menu.get_item_link(i, "section").get_n_items())]
            print("menu:", labels)
            check(labels[-1] == "Fechar", "Fechar é o último item")
            w.lookup_action  # noqa: B018
            w.tab_view.get_nth_page(0)
            act = w.tab_actions.lookup_action("pin")
            act.activate(None)
            check(tv.get_nth_page(0).get_pinned(), "aba fixada")
            w._on_tab_menu(tv, tv.get_nth_page(0))
            w.tab_actions.lookup_action("duplicate").activate(None)
            check(tv.get_n_pages() == 3, "aba duplicada")
            other = tv.get_nth_page(2)
            w.page_has_news(other.get_child().get_visible_page())
            check(other.get_needs_attention() or other is tv.get_selected_page(), "aba com novidade marcada")
            tv.get_nth_page(1).set_loading(True)
            titles = [tv.get_nth_page(i).get_title() for i in range(tv.get_n_pages())]
            print("titles:", titles)
        step(2500, menu)
        step(800, lambda: shot(w, "40-abas-fixada-carregando"))

        def location():
            ok = w.open_location("https://boards.example.test/tech/res/424.html", new_tab=True)
            check(ok, "Ctrl+L abre thread do examplechan")
            vis = w.tab_view.get_selected_page().get_child().get_visible_page()
            check(getattr(vis, "thread_id", None) == 424, "thread 424 aberta")
        step(800, location)

        def hide_sidebar():
            w.activate_action("win.toggle-sidebar", None)
            check(not w.split.get_show_sidebar(), "F9 esconde a barra lateral")
        step(1500, hide_sidebar)
        step(800, lambda: shot(w, "41-sem-barra-lateral"))

        def narrow():
            w.activate_action("win.toggle-sidebar", None)
            w.set_default_size(420, 760)
        step(500, narrow)

        def narrow_check():
            check(w.split.get_collapsed(), "janela estreita recolhe a barra")
            check(not w.tab_bar.get_visible(), "barra de abas some na janela estreita")
            shot(w, "42-estreita")
        step(1500, narrow_check)

        def narrow_catalog():
            w.open_board("tech", new_tab=True)
        step(300, narrow_catalog)
        step(1500, lambda: shot(w, "42b-estreita-catalogo"))

        def overview():
            w.tab_overview.set_open(True)
        step(300, overview)
        step(1500, lambda: shot(w, "43-grade-de-abas"))

        def back_wide():
            w.tab_overview.set_open(False)
            w.set_default_size(1300, 850)
        step(800, back_wide)

        def ask():
            w.ask_location()
        step(1500, ask)
        step(800, lambda: shot(w, "44-abrir-endereco"))

        def close_dialog():
            dlg = w.get_visible_dialog()
            if dlg is not None:
                dlg.force_close()
            from bright.ui import shortcuts
            state["keys"] = shortcuts.show(w)
        step(300, close_dialog)

        def keys_shot():
            k = state.get("keys")
            if k is not None:
                shot(k, "45-atalhos")
                k.close()
        step(1500, keys_shot)
        run_steps()

    app.connect_after("activate", on_activate)
    app.run([sys.argv[0]])
    print("ERRORS", errors)
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    import drive
    drive.OUT = sys.argv[1] if len(sys.argv) > 1 else "/tmp/shots7"
    os.makedirs(drive.OUT, exist_ok=True)
    main()
