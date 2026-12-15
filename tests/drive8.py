#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""HIG pass, part 2 (banners and feedback): error page in plain words with
Details, offline and browser-check banners, archived-thread banner, undo
toast instead of a confirmation, Save All progress bar.

CHANCE_FIXTURES=/tmp/fx xvfb-run -s '-screen 0 1400x900x24' python3 tests/drive8.py OUTDIR
"""
import os
import sys
import traceback

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import gi  # noqa: E402

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import GLib  # noqa: E402

from chance.app import ChanceApp  # noqa: E402
from drive import shot  # noqa: E402

errors = []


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
        step(1500, lambda: w.open_board("tech"))

        def open_missing():
            w.open_thread(w.site, "tech", 999999)
        step(1800, open_missing)

        def missing_check():
            page = w.nav.get_visible_page()
            check(page.stack.get_visible_child_name() == "error", "thread inexistente mostra erro")
            print("desc:", page.error.get_title(), "|", page.error.get_description())
            check("HTTP" not in (page.error.get_description() or ""), "erro sem jargão HTTP")
            shot(w, "50-erro-amigavel")
        step(2000, missing_check)

        def open_thread():
            w.nav.pop()
            cat = w.nav.get_visible_page()
            t = cat.store.get_item(1).value
            w.open_thread(w.site, "tech", t.id, preview=t)
        step(500, open_thread)

        def offline():
            w.state.offline = True
        step(2000, offline)
        step(600, lambda: shot(w, "51-sem-conexao"))

        def gateway():
            from chance import net
            w.state.offline = False
            page = w.nav.get_visible_page()
            ok = w.handle_gateway(net.GatewayRequired("https://boards.chance.surf/"), lambda: None, "testchan",
                                  banner=page.gate_banner)
            check(ok and page.gate_banner.get_revealed(), "verificação vira faixa, sem abrir janela")
        step(300, gateway)
        step(600, lambda: shot(w, "52-verificacao"))

        def archived():
            page = w.nav.get_visible_page()
            page.gate_banner.set_revealed(False)
            page.thread.is_archived = True
            page._sync_state_banner(page.thread)
            check(page.state_banner.get_revealed(), "faixa de thread arquivada")
            page.save_btn.set_active(True)
        step(300, archived)

        def unsave():
            page = w.nav.get_visible_page()
            page.save_btn.set_active(False)
            st = w.storage.get(page.site.key, page.board, page.thread_id)
            check(st.saved_at is None, "removida dos salvos")
        step(600, unsave)
        step(500, lambda: shot(w, "53-arquivada-e-desfazer"))

        def undo():
            page = w.nav.get_visible_page()
            st0 = w.storage.get(page.site.key, page.board, page.thread_id)
            check(st0.saved_at is None, "antes de desfazer")
            # press the toast's Undo through the same path the button uses
            from chance.storage import ThreadState  # noqa: F401
            w.storage.restore_state(state["saved"], "saved")
            check(w.storage.get(page.site.key, page.board, page.thread_id).saved_at is not None, "desfazer volta")
        def remember():
            page = w.nav.get_visible_page()
            page.save_btn.set_active(True)
            state["saved"] = w.storage.get(page.site.key, page.board, page.thread_id)
        step(4000, remember)
        step(300, lambda: w.nav.get_visible_page().save_btn.set_active(False))
        step(300, undo)

        def history_clear():
            w.show_side("history")
            w.history_list._clear()
            check(w.storage.history_count() == 0, "histórico limpo sem diálogo")
        step(500, history_clear)
        step(500, lambda: shot(w, "54-historico-desfazer"))

        def viewer():
            page = w.nav.get_visible_page()
            w.open_attachment(None, thread=page.thread, page=page)
        step(4000, viewer)

        def progress():
            from gi.repository import Gtk
            vs = [x for x in Gtk.Window.list_toplevels() if x.__class__.__name__ == "MediaViewer"]
            v = vs[0]
            state["viewer"] = v
            v._save_progress(3, 5)
            v.save_bar.set_reveal_child(True)
        step(1500, progress)
        step(800, lambda: shot(state["viewer"], "55-salvar-todas-progresso"))
        run_steps()

    app.connect_after("activate", on_activate)
    app.run([sys.argv[0]])
    print("ERRORS", errors)
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    import drive
    drive.OUT = sys.argv[1] if len(sys.argv) > 1 else "/tmp/shots8"
    os.makedirs(drive.OUT, exist_ok=True)
    main()
