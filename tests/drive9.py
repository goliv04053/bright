#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""HIG pass, part 3 (search, keyboard, accessibility): type-to-search in the
catalogue ignoring accents, "no results" states in the sidebar, search inside
a thread, Shift+F10 menus, card icons and spoken names, text zoom, high
contrast colours.

CHANCE_FIXTURES=/tmp/fx xvfb-run -s '-screen 0 1400x900x24' python3 tests/drive9.py OUTDIR
"""
import os
import sys
import traceback

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import gi  # noqa: E402

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, GLib, Gtk  # noqa: E402

from chance.app import ChanceApp  # noqa: E402
from chance.util import fold  # noqa: E402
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
        step(1500, lambda: w.open_board("tech"))

        def catalog_search():
            cat = w.nav.get_visible_page()
            check(cat.search_bar.get_key_capture_widget() is cat, "catálogo: digitar já busca")
            threads = [cat.store.get_item(i).value for i in range(cat.store.get_n_items())]
            titled = [t for t in threads if t.title]
            # prefer a title with accents, to show they are ignored
            accented = [t for t in titled if fold(t.title) != t.title.lower()]
            t = (accented or titled or threads)[0]
            word = max((t.title or "x").split(), key=len)
            state["total"] = cat.store.get_n_items()
            q = fold(word).upper()
            print("busca:", word, "->", q)
            cat.search_bar.set_search_mode(True)
            cat.search_entry.set_text(q)
            state["q"] = q
        step(1800, catalog_search)

        def catalog_search_check():
            cat = w.nav.get_visible_page()
            n = cat.store.get_n_items()
            check(0 < n <= state["total"], f"busca sem acento e sem maiúsculas acha ({n})")
            shot(w, "60-catalogo-busca-sem-acento")
            cat.search_entry.set_text("")
            cat.search_bar.set_search_mode(False)
        step(700, catalog_search_check)

        def badges():
            cat = w.nav.get_visible_page()
            t = cat.store.get_item(0).value
            w.storage.set_watched(cat.site, t, True)
            cat._refilter()
        step(300, badges)

        def badges_check():
            cat = w.nav.get_visible_page()
            cell = cat.grid.get_first_child()
            card = cell.get_first_child() if cell is not None else None
            print("card:", getattr(card, "accessible_text", None))
            check(card is not None and "respostas" in card.accessible_text, "cartão tem nome falado")
            check(card.badge_items["watched"].get_visible(), "ícone de vigiada no cartão")
            check(all(isinstance(card.badge_items[k], Gtk.Image) for k in ("sticky", "locked", "watched", "saved")),
                  "selos são ícones simbólicos, não emoji")
            shot(w, "61-cartoes-com-icones")
        step(600, badges_check)

        def card_menu():
            cat = w.nav.get_visible_page()
            cell = cat.grid.get_first_child()
            cell.grab_focus()
            ok = cat._menu_key()
            check(ok, "Shift+F10 no catálogo abre o menu do cartão")
        step(300, card_menu)

        def card_menu_check():
            pops = popovers(w)
            check(bool(pops), "menu do cartão visível")
            shot(pops[0], "62-menu-do-cartao-pelo-teclado")
            for p in pops:
                p.popdown()
        step(500, card_menu_check)

        def open_thread():
            cat = w.nav.get_visible_page()
            t = cat.store.get_item(1).value
            w.open_thread(w.site, "tech", t.id, preview=t)
        step(300, open_thread)

        def thread_search():
            page = w.nav.get_visible_page()
            words = {}
            for p in page.thread.posts:
                for wd in set(page._post_text(p).split()):
                    if len(wd) >= 4 and wd.isalpha():
                        words[wd] = words.get(wd, 0) + 1
            word = max(words, key=lambda k: (words[k], k)) if words else "a"
            print("busca na thread:", word, words.get(word))
            state["tword"] = word
            page.start_search()
            page.search_entry.set_text(word.upper())
        step(2500, thread_search)

        def thread_search_check():
            page = w.nav.get_visible_page()
            check(page.search_bar.get_search_mode(), "Ctrl+F abre a busca na thread")
            check(len(page.matches) >= 1, f"achou {len(page.matches)} posts")
            check(page.match_label.get_label().startswith("1 de "), "contador 'N de M'")
            check(page.highlight == page.matches[0], "rola e destaca o 1º resultado")
            if len(page.matches) > 1:
                page.find_step(1)
                check(page.highlight == page.matches[1], "Ctrl+G vai ao próximo")
                page.find_step(-1)
                check(page.highlight == page.matches[0], "Shift+Ctrl+G volta")
        step(800, thread_search_check)
        step(500, lambda: shot(w, "63-busca-na-thread"))

        def thread_none():
            page = w.nav.get_visible_page()
            page.search_entry.set_text("zzqxw")
        step(200, thread_none)

        def thread_none_check():
            page = w.nav.get_visible_page()
            check(page.match_label.get_label() == "Nenhum" and page.search_entry.has_css_class("error"),
                  "busca sem resultado avisa")
            page.search_bar.set_search_mode(False)
        step(500, thread_none_check)

        def post_menu():
            page = w.nav.get_visible_page()
            row = page.list.get_first_child()
            while row is not None and not row.get_first_child().__class__.__name__ == "PostWidget":
                row = row.get_next_sibling()
            row.grab_focus()
            check(page._menu_key(), "Shift+F10 abre o menu do post")
        step(300, post_menu)

        def post_menu_check():
            pops = popovers(w)
            check(bool(pops), "menu do post visível")
            shot(pops[0], "64-menu-do-post-pelo-teclado")
            for p in pops:
                p.popdown()
        step(500, post_menu_check)

        def zoom():
            app.settings["text_scale"] = 100
            n = app.change_text_scale(10)
            n = app.change_text_scale(10)
            check(n == 120 and app.settings["text_scale"] == 120, "Ctrl++ aumenta o texto (120%)")
        step(300, zoom)
        step(600, lambda: shot(w, "65-texto-maior"))

        def zoom_reset():
            check(app.change_text_scale(0) == 100, "Ctrl+0 volta a 100%")
        step(300, zoom_reset)

        def no_results():
            w.show_side("history")
            w.history_list.search.set_text("zzqxw")
            w.history_list._search_changed()
            check(w.history_list.stack.get_visible_child_name() == "no-results", "lista lateral: 'Nenhum resultado'")
        step(3500, no_results)
        step(400, lambda: shot(w, "66-lateral-nenhum-resultado"))

        def board_none():
            w.history_list.search.set_text("")
            w.show_side("boards")
            w.board_search.set_text("zzqxw")
        step(300, board_none)

        def board_none_check():
            check(w.side_stack.get_visible_child_name() == "no-results", "boards: 'Nenhum board encontrado'")
            w.board_search.set_text("tecnologia")
        step(400, board_none_check)

        def board_accent():
            check(w.side_stack.get_visible_child_name() == "list", "'tecnologia' acha 'Tecnologia'")
            w.board_search.set_text("")
        step(400, board_accent)

        def high_contrast():
            Adw.StyleManager.get_high_contrast = lambda self: True
            from chance.ui import post
            check(post.header_colors() == {}, "alto contraste tira as cores fixas do cabeçalho")
            app._style_changed()
        step(300, high_contrast)
        step(800, lambda: shot(w, "67-alto-contraste-cores"))

        def shortcuts_win():
            from chance.ui import shortcuts
            win = shortcuts.show(w)
            state["sw"] = win
        step(300, shortcuts_win)

        def shortcuts_shot():
            if state.get("sw") is not None:
                shot(state["sw"], "68-atalhos")
                state["sw"].close()
        step(1200, shortcuts_shot)
        run_steps()

    app.connect_after("activate", on_activate)
    app.run([sys.argv[0]])
    print("ERRORS", errors)
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    import drive
    drive.OUT = sys.argv[1] if len(sys.argv) > 1 else "/tmp/shots9"
    os.makedirs(drive.OUT, exist_ok=True)
    main()
