#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""HIG pass, part 4 (content and details): catalogue as a list, menus on the
rows of Watched/Saved/History, middle click for a new tab, texts, app icon.

BRIGHT_FIXTURES=/tmp/fx xvfb-run -s '-screen 0 1400x900x24' python3 tests/drive10.py OUTDIR
"""
import os
import sys
import traceback

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import gi  # noqa: E402

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import GLib, Gtk  # noqa: E402

from bright.app import BrightApp  # noqa: E402
from drive import shot  # noqa: E402

errors = []


def check(cond, msg):
    if not cond:
        print("FAIL", msg, flush=True)
        errors.append(msg)
    else:
        print("ok", msg, flush=True)


def popovers(root):
    out = []

    def walk(w):
        if isinstance(w, Gtk.Popover) and w.get_visible():
            out.append(w)
        c = w.get_first_child()
        while c is not None:
            walk(c)
            c = c.get_next_sibling()
    walk(root)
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

        def as_list():
            cat = w.nav.get_visible_page()
            cat.activate_action("catalog.view", GLib.Variant("s", "list"))
        step(1800, as_list)

        def list_check():
            cat = w.nav.get_visible_page()
            check(cat.stack.get_visible_child_name() == "list", "catálogo em lista")
            check(w.settings["catalog_view"] == "list", "a escolha fica salva")
            shot(w, "70-catalogo-em-lista")
        step(800, list_check)

        def list_menu():
            cat = w.nav.get_visible_page()
            cell = cat.listview.get_first_child()
            cell.grab_focus()
            check(cat._menu_key(), "Shift+F10 também na lista")
        step(300, list_menu)

        def list_menu_close():
            for p in popovers(w):
                p.popdown()
            w.nav.get_visible_page().activate_action("catalog.view", GLib.Variant("s", "grid"))
        step(400, list_menu_close)

        def grid_back():
            cat = w.nav.get_visible_page()
            check(cat.stack.get_visible_child_name() == "grid", "volta para a grade")
            t = cat.store.get_item(1).value
            w.open_thread(w.site, "tech", t.id, preview=t)
        step(400, grid_back)

        def texts():
            page = w.nav.get_visible_page()
            check(page.watch_btn.get_tooltip_text() in ("Vigiar thread", "Parar de vigiar"), "dica curta no vigiar")
            sizes = [a.size_label for p in page.thread.posts for a in p.attachments if a.size_in_bytes]
            print("tamanhos:", sizes[:3])
            check(sizes and "," in sizes[0] and "\u202f" in sizes[0], "tamanho com vírgula e espaço fino")
            page.watch_btn.set_active(True)
        step(2500, texts)
        step(600, lambda: shot(w, "71-textos-tamanhos"))

        def watched_menu():
            w.show_side("watched")
            row = w.watched_list.listbox.get_row_at_index(0)
            state["row"] = row
            pop = row.open_menu(40, 20)
            labels = []
            m = pop.get_menu_model()
            for i in range(m.get_n_items()):
                sec = m.get_item_link(i, "section")
                for j in range(sec.get_n_items()):
                    labels.append(sec.get_item_attribute_value(j, "label").get_string())
            print("menu:", labels)
            check("Abrir em nova aba" in labels and "Parar de vigiar" in labels, "menu na linha das vigiadas")
        step(800, watched_menu)
        step(500, lambda: shot(state["row"].menu_popover, "72-menu-da-linha"))

        def middle():
            state["row"].menu_popover.popdown()
            n = w.tab_view.get_n_pages()
            w.open_state(state["row"].st, new_tab=True)
            check(w.tab_view.get_n_pages() == n + 1, "clique do meio abre em nova aba")
        step(300, middle)

        def history_menu():
            w.show_side("history")
            row = w.history_list.listbox.get_row_at_index(0)
            pop = row.open_menu(40, 20)
            m = pop.get_menu_model()
            labels = [m.get_item_link(i, "section").get_item_attribute_value(j, "label").get_string()
                      for i in range(m.get_n_items()) for j in range(m.get_item_link(i, "section").get_n_items())]
            print("menu histórico:", labels)
            check("Tirar do histórico" in labels and "Salvar" in labels, "menu na linha do histórico")
            state["hrow"] = row
        step(1500, history_menu)
        step(500, lambda: shot(w, "73-menu-historico"))

        def about():
            state["hrow"].menu_popover.popdown()
            from gi.repository import Gtk as G
            theme = G.IconTheme.get_for_display(w.get_display())
            check(theme.has_icon("io.github.goliv04053.Bright"), "ícone do app encontrado")
            check(theme.has_icon("io.github.goliv04053.Bright-symbolic"), "ícone simbólico encontrado")
            app.activate_action("about", None)
        step(300, about)

        def about_shot():
            dlg = w.get_visible_dialog() if hasattr(w, "get_visible_dialog") else None
            if dlg is not None:
                shot(w, "74-sobre-com-icone")
        step(1200, about_shot)
        run_steps()

    app.connect_after("activate", on_activate)
    app.run([sys.argv[0]])
    print("ERRORS", errors)
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    import drive
    drive.OUT = sys.argv[1] if len(sys.argv) > 1 else "/tmp/shots10"
    os.makedirs(drive.OUT, exist_ok=True)
    main()
