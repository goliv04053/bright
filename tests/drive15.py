#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Browser checks passed by the app (bright/ui/clearance.py), against the local
stand-in server in tests/cfserver.py: a check that passes by itself, one that
wants a click (window, then the banner of a page that refreshes on its own),
a site that only accepts the browser, a blocked connection, and 8chan's
proof of work followed by its "I agree" page.

BRIGHT_LANG=pt_BR BRIGHT_FIXTURES=/tmp/fx xvfb-run -s '-screen 0 1400x900x24' python3 tests/drive15.py OUTDIR
Needs WebKitGTK 6 and tests/make_fixtures.py in the fixtures folder.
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
from cfserver import Server  # noqa: E402
from bright.app import BrightApp  # noqa: E402
from bright import net  # noqa: E402

errors = []


HOSTS = {"https://autochan.test": "auto", "https://clickchan.test": "click",
         "https://strictchan.test": "strict", "https://blockchan.test": "blocked",
         "https://powchan.test": "pow"}
server = Server(os.environ["BRIGHT_FIXTURES"])
os.environ["BRIGHT_REWRITE"] = server.rewrite_spec(HOSTS)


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

    def expect(cond, msg):
        if not cond:
            print("FAIL", msg, flush=True)
            errors.append(msg)

    def page():
        return app.window.nav.get_visible_page()

    def rows():
        st = page().store
        return [st.get_item(i) for i in range(st.get_n_items())]

    def on_activate(_a):
        w = app.window
        w.set_default_size(1300, 850)
        for host in HOSTS:
            key = host.split("//")[1].split(".")[0]
            w.settings.add_site(key, {"type": "lainchan", "name": key, "baseUrl": key + ".test"})
        step(1500, lambda: w.reload_sites(open_last_board=False))

        def passed(kind):
            return any(k == kind and ok for k, _p, ok in server.log)

        def windows():
            from gi.repository import Gtk
            from bright.ui.webpost import GatewayWindow
            return [x for x in Gtk.Window.list_toplevels() if isinstance(x, GatewayWindow) and x.get_visible()]

        def click_human(key):
            job = w.clearance.jobs.get(key)
            expect(job is not None, f"a check is running for {key}")
            if job:
                job.view.evaluate_javascript("document.getElementById('human').click()", -1,
                                             None, None, None, None, None)

        # 1. A check that passes by itself: nothing to do.
        step(300, lambda: w.go_to_board("autochan", "tech"))
        step(1100, lambda: drive.shot(w, "110-verificando"))

        def auto_done():
            expect(passed("auto"), "the app got past the automatic check")
            expect(not windows(), "no window for a check that passes by itself")
            expect(len(w.boards_by_name) > 0, "the boards loaded after the check")
            expect(len(getattr(page(), "threads", []) or []) > 0, "the catalog loaded after the check")
            print("learned wait", w.clearance.known_wait("autochan.test"), flush=True)
            expect(w.clearance.known_wait("autochan.test") is None, "a quick check learns no wait")
        step(3500, auto_done)
        step(300, lambda: drive.shot(w, "111-passou-sozinho"))

        # 2. A check that wants a click: the window shows after the wait.
        step(300, lambda: w.go_to_board("clickchan", "tech"))

        def click_window():
            expect(len(windows()) == 1, "one window for both requests to the same site")
        step(6500, click_window)
        step(300, lambda: drive.shot(windows()[0] if windows() else w, "112-janela-verificacao"))
        step(100, lambda: click_human("clickchan.test"))

        def click_done():
            expect(not windows(), "the window closed by itself after the check")
            expect(passed("click"), "the app got past the click check")
            expect(len(getattr(page(), "threads", []) or []) > 0, "the catalog loaded after the click")
        step(3000, click_done)
        step(9000, lambda: None)          # past the "asked again right away" window

        # 3. The check comes back while a page refreshes on its own: banner, no window.
        def expire():
            server.expire()
            page().reload()
        step(300, expire)
        step(1200, lambda: expect(not page().gate_banner.get_revealed(),
                                  "no banner while the check runs (short-lived state)"))

        def banner_verify():
            b = page().gate_banner
            expect(b.get_revealed() and b.pending is not None, "banner offers Verify")
            expect(not windows(), "no window for a page that refreshes on its own")
        step(6000, banner_verify)
        step(200, lambda: drive.shot(w, "114-faixa-verificar"))
        step(200, lambda: page().gate_banner.emit("button-clicked"))
        step(1500, lambda: expect(len(windows()) == 1, "Verify opens the check right away"))

        def press_escape():
            from gi.repository import Gtk
            win = windows()[0]
            ctls = win.observe_controllers()
            found = None
            for i in range(ctls.get_n_items()):
                c = ctls.get_item(i)
                if isinstance(c, Gtk.ShortcutController):
                    for j in range(c.get_n_items()):
                        sc = c.get_item(j)
                        if sc.get_trigger().to_string() == "Escape":
                            found = sc
            expect(found is not None, "Esc closes the check window")
            if found:
                found.get_action().activate(0, win, None)
        step(100, press_escape)

        def after_escape():
            expect(not windows(), "Esc closed the window")
            b = page().gate_banner
            expect(b.get_revealed() and b.pending is not None, "Verify is offered again after closing")
            b.emit("button-clicked")
        step(800, after_escape)
        step(1500, lambda: expect(len(windows()) == 1, "Verify opens the check again"))
        step(100, lambda: click_human("clickchan.test"))

        def verify_done():
            expect(not windows(), "the window closed after Verify")
            expect(not page().gate_banner.get_revealed(), "banner gone")
            expect(len(getattr(page(), "threads", []) or []) > 0, "the catalog loaded again")
        step(3000, verify_done)

        # 4. A site that only accepts the browser: requests go through it.
        step(300, lambda: w.go_to_board("strictchan", "tech"))

        def strict_done():
            expect(net.uses_browser("https://strictchan.test"), "strict site goes through the browser")
            expect(len(w.boards_by_name) > 0, "strict site boards loaded")
            expect(len(getattr(page(), "threads", []) or []) > 0, "strict site catalog loaded")
            expect(not windows(), "no window for the strict site")
        step(6000, strict_done)

        # 5. Blocked: said plainly, nothing retried.
        step(300, lambda: w.go_to_board("blockchan", "tech"))

        def blocked_done():
            expect(not windows(), "no window for a blocked site")
            expect(w.side_stack.get_visible_child_name() == "error", "the sidebar says the site blocked us")
        step(2500, blocked_done)
        step(300, lambda: drive.shot(w, "115-bloqueado"))

        # 6. Proof of work (8chan's POWBlock, longer than the usual wait), then
        # "I agree": hidden while it counts, a window only for the agreement.
        step(300, lambda: w.go_to_board("powchan", "tech"))

        def pow_counting():
            job = w.clearance.jobs.get("powchan.test")
            expect(job is not None and job.pow, "the proof of work is still running, hidden")
            expect(not windows(), "no window while the proof of work counts")
        step(6000, pow_counting)

        def pow_agree():
            expect(len(windows()) == 1, "a window for the I agree page")
            job = w.clearance.jobs.get("powchan.test")
            if job:
                job.view.evaluate_javascript("document.getElementById('agree').click()", -1,
                                             None, None, None, None, None)
        step(4500, pow_agree)

        def pow_done():
            expect(not windows(), "the window closed after agreeing")
            expect(passed("pow"), "the app got past the proof of work")
            expect(len(getattr(page(), "threads", []) or []) > 0, "the catalog loaded after the proof of work")
            expect(w.clearance.known_wait("powchan.test") is None, "a proof of work learns no wait")
        step(3500, pow_done)
        run_steps()

    app.connect_after("activate", on_activate)
    app.run([sys.argv[0]])
    server.close()
    print("ERRORS", errors)
    print("LOG", server.log, flush=True)
    return 1 if errors else 0


if __name__ == "__main__":
    drive.OUT = sys.argv[1] if len(sys.argv) > 1 else "/tmp/shots15"
    os.makedirs(drive.OUT, exist_ok=True)
    sys.exit(main())
