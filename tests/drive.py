#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Drives the app against fixtures and saves screenshots of each step.

BRIGHT_FIXTURES=/tmp/fx xvfb-run -s '-screen 0 1400x900x24' python3 tests/drive.py OUTDIR
"""
import os
import sys
import traceback

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import gi  # noqa: E402

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, GLib, Gsk, Gtk  # noqa: E402

from bright.app import BrightApp  # noqa: E402

OUT = sys.argv[1] if len(sys.argv) > 1 else "/tmp/shots"
os.makedirs(OUT, exist_ok=True)
DARK = os.environ.get("BRIGHT_DARK") == "1"
errors = []


def shot(widget, name):
    w, h = widget.get_width(), widget.get_height()
    paintable = Gtk.WidgetPaintable.new(widget)
    snap = Gtk.Snapshot()
    paintable.snapshot(snap, w, h)
    node = snap.to_node()
    if node is None:  # nothing drawn yet (the widget is between frames): try once more
        GLib.usleep(300_000)
        while GLib.MainContext.default().iteration(False):
            pass
        snap = Gtk.Snapshot()
        paintable.snapshot(snap, w, h)
        node = snap.to_node()
    renderer = widget.get_native().get_renderer()
    tex = renderer.render_texture(node, None)
    path = os.path.join(OUT, name + ".png")
    tex.save_to_png(path)
    print("shot", path, flush=True)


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
        if DARK:
            Adw.StyleManager.get_default().set_color_scheme(Adw.ColorScheme.FORCE_DARK)
        w = app.window
        w.set_default_size(1300, 850)

        step(1500, lambda: shot(w, "01-examplechan-boards"))
        step(100, lambda: w.open_board("tech"))
        step(2000, lambda: shot(w, "02-examplechan-catalog"))

        def open_first():
            page = w.nav.get_visible_page()
            t = page.store.get_item(1).value
            w.open_thread(w.site, "tech", t.id, preview=t)
        step(100, open_first)
        step(2500, lambda: shot(w, "03-examplechan-thread"))

        def popover():
            page = w.nav.get_visible_page()
            t = page.thread
            target = next(p for p in t.posts if p.replied_by)
            page.ctx.show_replies(target, page.list)
        step(100, popover)
        step(1200, lambda: shot(w, "04-replies-popover"))

        def to_4chan():
            idx = w._site_keys.index("4chan")
            w.site_dd.set_selected(idx)
        step(300, to_4chan)
        step(1500, lambda: w.open_board("g"))
        step(2000, lambda: shot(w, "05-4chan-catalog"))

        def open_4():
            page = w.nav.get_visible_page()
            # pick the thread with the most images so the gallery has something to show
            best = max((page.store.get_item(i).value for i in range(page.store.get_n_items())),
                       key=lambda t: t.image_count)
            w.open_thread(w.site, "g", best.id, preview=best)
        step(100, open_4)
        step(2500, lambda: shot(w, "06-4chan-thread"))

        def viewer():
            page = w.nav.get_visible_page()
            a = page.thread.posts[0].attachments[0]
            w.open_attachment(a, page.thread, page=page)
        step(100, viewer)

        def viewer_win():
            return next(x for x in Gtk.Window.list_toplevels() if x.__class__.__name__ == "MediaViewer")

        step(2000, lambda: shot(viewer_win(), "07-viewer"))
        step(100, lambda: viewer_win().image.set_scale(2.0))
        step(800, lambda: shot(viewer_win(), "07b-viewer-zoom"))
        step(100, lambda: viewer_win().rotate())
        step(800, lambda: shot(viewer_win(), "07c-viewer-rotated"))
        step(100, lambda: viewer_win().grid_btn.set_active(True))
        step(1200, lambda: shot(viewer_win(), "07d-viewer-grid"))

        def to_video():
            v = viewer_win()
            idx = next((i for i, a in enumerate(v.attachments) if a.type.is_video), None)
            if idx is None:
                print("sem vídeo nesta thread", flush=True)
                return
            v.go_to(idx)
        step(100, to_video)
        step(2500, lambda: shot(viewer_win(), "07e-viewer-video"))
        step(100, lambda: viewer_win().goto_post())
        def check_goto():
            page = w.nav.get_visible_page()
            print("highlight", page.highlight, "scroll", page.scroller.get_vadjustment().get_value(), flush=True)
            shot(w, "07f-goto-post")
        step(800, check_goto)

        def phase3():
            page = w.nav.get_visible_page()
            page.watch_btn.set_active(True)
            page.save_btn.set_active(True)
            # save + hide a post through the same code the menu uses
            p = page.thread.posts[2]
            w.storage.set_post_saved(w.site.key, p, True)
            w.storage.set_post_hidden(w.site.key, p.board, p.thread_id, p.id, True)
        step(100, phase3)
        step(800, lambda: shot(w, "10-thread-saved-watched"))

        def post_menu():
            page = w.nav.get_visible_page()
            page.show_post_menu(page.thread.posts[1], page.list, 200, 200)
        step(100, post_menu)
        step(600, lambda: None)

        def fake_new_posts():
            # pretend the user had only seen up to the 5th post, then let the watcher run
            page = w.nav.get_visible_page()
            t = page.thread
            w.storage._upsert(w.site.key, t.board, t.id, last_seen_post=t.posts[4].id, unseen=0)
            app.watcher.check_now()
        step(100, fake_new_posts)
        step(1500, lambda: w.show_side("watched"))
        step(600, lambda: shot(w, "11-watched"))
        step(100, lambda: w.show_side("saved"))
        step(600, lambda: shot(w, "12-saved"))
        step(100, lambda: w.show_side("history"))
        step(600, lambda: shot(w, "13-history"))

        def add_filters():
            w.settings["filters"] = "/Fedora/i;highlight\n/Rust/\n/funcionou/i;highlight;reply\n"
            w.refilter_pages()
            w.new_tab()
            w.open_board("g")
        step(100, add_filters)
        step(1800, lambda: shot(w, "14-filters-catalog-tab"))

        # --- phase 4: posting ------------------------------------------------
        fx = os.environ["BRIGHT_FIXTURES"]
        state = {}

        def to_examplechan_b():
            w.site_dd.set_selected(w._site_keys.index("examplechan"))
        step(100, to_examplechan_b)
        step(1500, lambda: w.open_board("b"))

        def open_b():
            page = w.nav.get_visible_page()
            t = page.store.get_item(1).value
            state["tid"] = t.id
            w.open_thread(w.site, "b", t.id, preview=t)
        step(1500, open_b)

        def compose():
            page = w.nav.get_visible_page()
            target = page.thread.posts[2]
            state["quoted"] = target.id
            page.quote_post(target.id)
            buf = page.composer.text.get_buffer()
            buf.insert(buf.get_end_iter(), "Concordo, testei aqui no Fedora com GNOME 47.")
            img = next(os.path.join(dp, f) for dp, _, fs in os.walk(os.path.join(fx, "boards.example.test", "b"))
                       for f in fs if f.endswith(".png") and "/src" in dp)
            page.composer.add_files([img])
        step(2000, compose)
        step(800, lambda: shot(w, "15-composer"))

        def send():
            import json
            # the "site" gets the new post and an answer to it
            path = os.path.join(fx, "boards.example.test", "b", "res", f"{state['tid']}.json")
            data = json.load(open(path))
            last = data["posts"][-1]
            data["posts"].append({"no": 990001, "resto": state["tid"], "time": last["time"] + 60, "name": "Anonymous",
                                  "com": f'<a href="/b/res/{state["tid"]}.html#{state["quoted"]}">&gt;&gt;'
                                         f'{state["quoted"]}</a><br>Concordo, testei aqui no Fedora com GNOME 47.'})
            data["posts"].append({"no": 990002, "resto": state["tid"], "time": last["time"] + 90, "name": "Anonymous",
                                  "com": f'<a href="/b/res/{state["tid"]}.html#990001">&gt;&gt;990001</a><br>'
                                         'Valeu pelo teste!'})
            json.dump(data, open(path, "w"))
            w.nav.get_visible_page().composer.send()
        step(100, send)

        def check_posted():
            page = w.nav.get_visible_page()
            assert 990001 in page.you_ids, page.you_ids
            assert page.thread.post_by_id(990002) is not None
            assert w.storage.get(w.site.key, "b", state["tid"]).watched
            shot(w, "16-posted-you")
        step(3000, check_posted)

        def meta_new_thread():
            w.open_board("meta")
        step(100, meta_new_thread)

        def meta_compose():
            page = w.nav.get_visible_page()
            page.composer.show()
            page.composer.subject.set_text("Sugestão: modo escuro")
            page.composer.set_text("Seria bom ter um tema escuro no site.")
            page.composer.send()
        step(1500, meta_compose)
        step(1500, lambda: shot(w, "17-captcha-question"))

        def answer():
            dlg = w.get_visible_dialog()
            entry = dlg.get_extra_child()
            entry.set_text("5")
            dlg.emit("response", "send")
            dlg.force_close()
        step(100, answer)

        def check_meta():
            from bright import net
            assert net.LAST_FIXTURE_POST["fields"]["simple_spam"] == "5", net.LAST_FIXTURE_POST
        step(1500, check_meta)

        def web_post():
            from bright.ui import webpost
            if not webpost.available():
                print("WebKit indisponível; pulando o teste do postar pela página", flush=True)
                return
            page_html = os.path.join(fx, "webpost-form.html")
            ok_html = os.path.join(fx, "webpost-ok.html")
            open(ok_html, "w").write("<html><title>Post successful!</title><body><h1>Post enviado!</h1>"
                                     "<!-- thread:9001,no:9555 --></body></html>")
            open(page_html, "w").write(
                f'<html><body style="font-family:sans-serif"><h2>/g/ - Technology</h2>'
                f'<form name="post" action="file://{ok_html}" method="get">'
                '<p>Name <input name="name"></p><p>Options <input name="email"></p>'
                '<p><textarea name="com" rows="6" cols="60"></textarea></p>'
                '<div style="border:1px solid #999;width:300px;height:80px">[captcha do site]</div>'
                '<p><input type="submit" value="Post"></p></form></body></html>')
            site = w.site_for("4chan")
            site.web_post_url = lambda d: "file://" + page_html
            from bright.posting import DraftPost
            state["web_ok"] = None
            win = webpost.WebPostWindow(w, site, DraftPost("g", 9001, text=">>9002\nsalve do GNOME", options="sage"),
                                        "O 4chan pede o captcha dele", lambda t, p: state.update(web_ok=(t, p)))
            state["webwin"] = win
            win.present()
        step(100, web_post)
        step(4000, lambda: state.get("webwin") and shot(state["webwin"], "18-webpost"))

        def web_submit():
            win = state.get("webwin")
            if win:
                win.view.evaluate_javascript("document.forms[0].submit()", -1, None, None, None, None, None)
        step(100, web_submit)

        def web_check():
            if state.get("webwin"):
                assert state["web_ok"] == (9001, 9555), state["web_ok"]
                print("webpost ok", state["web_ok"], flush=True)
        step(3000, web_check)

        def narrow():
            w.set_default_size(420, 820)
        step(100, narrow)
        step(1500, lambda: shot(w, "08-narrow"))
        step(100, lambda: w.set_default_size(1300, 850))
        step(100, lambda: app.activate_action("preferences", None))

        def shot_prefs():
            shot(w, "09-preferences")
        step(1500, shot_prefs)
        run_steps()

    app.connect_after("activate", on_activate)
    # run after the app's own activate handler
    app.run([sys.argv[0]])
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
