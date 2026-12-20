#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""4chan's captcha inside the app: the slider captcha (already lined up), the
answer clean-up, posting, the pick-the-picture captcha, a cooldown, and the
fall back to 4chan's page when it asks for hCaptcha.

BRIGHT_LANG=pt_BR BRIGHT_FIXTURES=/tmp/fx xvfb-run -s '-screen 0 1400x900x24' python3 tests/drive16.py OUTDIR
Needs tests/make_fixtures.py in the same fixtures folder.
"""
import json
import os
import sys
import traceback
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))

import gi  # noqa: E402

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import GLib, Gtk  # noqa: E402

import captcha_fixture  # noqa: E402
import drive  # noqa: E402
from bright import net  # noqa: E402
from bright.app import BrightApp  # noqa: E402

errors = []
SLIDE = 37
FX = Path(os.environ["BRIGHT_FIXTURES"]) / "sys.4chan.org"


def _children(widget):
    child = widget.get_first_child()
    while child is not None:
        yield child
        child = child.get_next_sibling()


def write_fixtures(board, tid):
    FX.mkdir(parents=True, exist_ok=True)
    fg, bg = captcha_fixture.slider(slide=SLIDE, seed=0)
    base = f"captcha?board={board}&thread_id={tid}"

    def put(ticket, data):
        name = base + (f"&ticket={ticket}" if ticket else "")
        page = ('<!DOCTYPE html><html><head><script>window.parent.postMessage({"twister": %s}, "*");'
                '</script></head></html>') % json.dumps(data)
        (FX / name).write_text(page)
    put(None, {"challenge": "slide-1", "ttl": 120, "cd": 6, "img": fg, "bg": bg, "bg_width": 380,
               "ticket": "tk1"})
    put("tk1", {"challenge": "tasks-1", "ttl": 90, "ticket": "tk2", "tasks": [
        {"items": captcha_fixture.choices(),
         "str": "Use the scroll bar below to select the <b>odd</b> one"
                "<span style=\"display:none\"> circle</span>, then click Next."},
        {"items": captcha_fixture.strips(answer=2),
         "str": "Find the image that contains the object on the right"
                "<img src=\"data:image/png;base64,%s\" style=\"float:right\">" % captcha_fixture.reference()}]})
    put("tk2", {"pcd": 8, "pcd_msg": "Please wait a while before making a post or verify your email "
                                      "<a href=\"https://sys.4chan.org/signin\">here</a>.", "ticket": "tk3"})
    put("tk3", {"mpcd": True, "ticket": "tk4"})
    (FX / board).mkdir(exist_ok=True)
    (FX / board / "post.response").write_text(
        f"<html><title>Post successful!</title><!-- thread:{tid},no:{tid + 777} --></html>")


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

    def expect(cond, msg):
        if not cond:
            print("FAIL", msg, flush=True)
            errors.append(msg)

    def page():
        return app.window.nav.get_visible_page()

    def composer():
        return page().composer

    def dialog():
        c = composer()
        d = getattr(c, "_captcha_dialog", None)
        return d if d is not None and not d.closed else None

    def on_activate(_a):
        w = app.window
        w.set_default_size(1200, 820)
        w.storage.set_value("4chan-ticket:4chan", None)
        step(1500, lambda: w.go_to_board("4chan", "g"))

        def open_thread():
            t = page().threads[2]
            state["tid"] = t.id
            write_fixtures("g", t.id)
            w.open_thread(w.site, "g", t.id, preview=t)
        step(1500, open_thread)

        def reply(text):
            def go():
                c = composer()
                if not c.revealer.get_reveal_child():
                    c.toggle()
                c.set_text(text)
                c.send()
            return go

        # 1. The slider captcha, lined up by itself
        step(1500, reply("Que dobradura bonita!"))

        def slider_shown():
            d = dialog()
            expect(d is not None, "the captcha dialog opened")
            if d is None:
                return
            expect(d.stack.get_visible_child_name() == "slider", "the slider captcha shows")
            v = int(d.scale.get_value())
            print("aligned to", v, flush=True)
            expect(abs(v - SLIDE) <= 1, f"the slider starts lined up ({v} vs {SLIDE})")
            focus = w.get_focus()
            expect(focus is not None and focus.is_ancestor(d.entry), f"the answer field has the focus ({focus})")
            expect(not d.send_btn.get_sensitive(), "Send waits for an answer")
            expect(not d.again.get_sensitive(), "another captcha waits for 4chan's cooldown")
            expect(w.storage.get_value("4chan-ticket:4chan") == "tk1", "4chan's ticket is kept")
        step(2500, slider_shown)
        step(200, lambda: drive.shot(w, "120-captcha-alinhado"))

        def misaligned():
            d = dialog()
            state["v"] = d.scale.get_value()
            d.scale.set_value(4)
        step(100, misaligned)
        step(300, lambda: drive.shot(w, "121-captcha-desalinhado"))

        def typed():
            d = dialog()
            d.scale.set_value(state["v"])
            d.entry.set_text("h8ka2")
        step(100, typed)

        def cleaned():
            d = dialog()
            expect(d.entry.get_text() == "H8KA2", f"the answer is cleaned up ({d.entry.get_text()!r})")
            expect(d.send_btn.get_sensitive(), "Send works once there is an answer")
        step(300, cleaned)
        step(100, lambda: drive.shot(w, "122-captcha-resposta"))
        step(100, lambda: dialog().send_btn.emit("clicked"))

        def posted():
            expect(dialog() is None, "the dialog closed after Send")
            post = net.LAST_FIXTURE_POST or {}
            f = post.get("fields", {})
            expect(post.get("url") == "https://sys.4chan.org/g/post", "posted to 4chan's post address")
            expect((f.get("t-challenge"), f.get("t-response")) == ("slide-1", "H8KA2"), f"captcha sent ({f})")
            expect(f.get("com") == "Que dobradura bonita!", "the reply text was sent")
            expect(composer().get_text() == "", "the reply box is empty after posting")
            expect(state["tid"] + 777 in w.storage.you_ids("4chan", "g", state["tid"]), "the post is (You)")
        step(1500, posted)

        # 2. Pick the odd picture
        step(300, reply("Segunda resposta"))

        def tasks_shown():
            d = dialog()
            expect(d is not None and d.stack.get_visible_child_name() == "tasks", "the picture captcha shows")
        step(2000, tasks_shown)
        step(200, lambda: drive.shot(w, "123-captcha-figuras"))

        def buttons(page):
            flow = dialog().task_pages[page].get_last_child()
            out = []
            child = flow.get_first_child()
            while child is not None:
                out.append(child.get_child())
                child = child.get_next_sibling()
            return out

        def first_question():
            d = dialog()
            expect(d.task_count.get_label() == "Pergunta 1 de 2", f"one question at a time ({d.task_count.get_label()})")
            expect(d.task_stack.get_visible_child() is d.task_pages[0], "the first question shows")
            expect(not d.task_next.get_sensitive(), "Next waits for a picture")
            expect(not d.send_btn.get_sensitive(), "Send waits for every question")
        step(100, first_question)

        def pick():
            buttons(0)[1].set_active(True)
        step(100, pick)
        step(300, lambda: drive.shot(w, "124-captcha-figura-escolhida"))

        def next_question():
            d = dialog()
            expect(d.task_next.get_sensitive(), "Next works once a picture is chosen")
            expect(not d.send_btn.get_sensitive(), "Send still waits for question 2")
            d.task_next.emit("clicked")
        step(100, next_question)

        def second_question():
            d = dialog()
            expect(d.task_count.get_label() == "Pergunta 2 de 2", f"question 2 shows ({d.task_count.get_label()})")
            expect(not d.task_next.get_visible(), "no Next on the last question")
            page = d.task_pages[1]
            pics = [c for c in _children(page.get_first_child()) if isinstance(c, Gtk.Picture)]
            expect(len(pics) == 1, "the question's own picture (the object to find) shows")
            strip = buttons(1)[0].get_child()
            w_, h_ = strip.get_width(), strip.get_height()
            expect(w_ >= 300 and h_ >= 80, f"the strips show at their own size or bigger ({w_}×{h_})")
        step(700, second_question)
        step(100, lambda: drive.shot(w, "124b-captcha-faixas"))

        def pick2():
            buttons(1)[2].set_active(True)
        step(100, pick2)
        step(300, lambda: drive.shot(w, "124c-captcha-faixa-escolhida"))

        def back_keeps():
            d = dialog()
            d.task_back.emit("clicked")
            expect(d.task_count.get_label() == "Pergunta 1 de 2", "Previous goes back")
            expect(buttons(0)[1].get_active(), "the earlier answer is kept")
            d.task_next.emit("clicked")
        step(100, back_keeps)

        def send_tasks():
            d = dialog()
            expect(d.send_btn.get_sensitive(), "Send works once every question is answered")
            d.send_btn.emit("clicked")
        step(400, send_tasks)

        def posted2():
            f = (net.LAST_FIXTURE_POST or {}).get("fields", {})
            expect((f.get("t-challenge"), f.get("t-response")) == ("tasks-1", "12"), f"task answer sent ({f})")
        step(1500, posted2)

        # 3. 4chan says to wait
        step(300, reply("Terceira"))

        def cooldown():
            d = dialog()
            expect(d is not None and d.stack.get_visible_child_name() == "problem", "the wait shows")
            expect(d is not None and not d.retry.get_sensitive(), "Try Again waits for the countdown")
            expect(w.storage.get_value("4chan-ticket:4chan") == "tk3",
                   "the ticket that came with the wait is kept (else the wait starts over)")
        step(2000, cooldown)
        step(200, lambda: drive.shot(w, "125-captcha-espera"))

        def escape():
            d = dialog()
            d.close()
        step(100, escape)
        step(500, lambda: expect(dialog() is None, "the dialog closes"))

        # 3b. opening it again during the wait shows the wait, without asking 4chan
        # again (that would start 4chan's wait over)
        def again_during_wait():
            reply("Terceira de novo")()
        step(300, again_during_wait)

        def remembered():
            d = dialog()
            expect(d is not None and d.stack.get_visible_child_name() == "problem", "the remembered wait shows")
            expect(d is not None and not d.retry.get_sensitive(), "Try Again still waits")
            expect(d is not None and d.verify.get_visible(), "4chan's e-mail check is offered")
            focus = w.get_focus()
            expect(d is not None and focus is not None and focus.is_ancestor(d.verify) or focus is d.verify,
                   f"Verify E-mail has the focus ({focus})")
        step(1500, remembered)

        # 3c. the e-mail check opens in the app's browser (not another browser,
        # which would verify only that one); closing it asks 4chan again
        def verify():
            dialog().verify.emit("clicked")
        step(100, verify)

        def sign_in():
            wins = [x for x in Gtk.Window.list_toplevels() if type(x).__name__ == "SignInWindow"]
            expect(len(wins) == 1, "the e-mail check opened in the app")
            uri = wins[0].start_url if wins else None
            expect(uri == "https://sys.4chan.org/signin", f"at 4chan's sign-in page ({uri})")
            for x in wins:
                x.close()
        step(1500, sign_in)

        # 4. hCaptcha: after the check 4chan wants more, so the reply goes
        # through 4chan's page instead
        step(300, lambda: expect(w.storage.get_value("4chan-cooldown:4chan") is None,
                                 "the remembered wait is dropped after the check"))

        def web():
            wins = [x for x in Gtk.Window.list_toplevels() if type(x).__name__ == "WebPostWindow"]
            expect(dialog() is None, "no captcha dialog when 4chan wants hCaptcha")
            expect(len(wins) == 1, "4chan's page opened in the app")
            state["web"] = wins
        step(2500, web)
        step(300, lambda: drive.shot(state["web"][0] if state.get("web") else w, "126-captcha-pagina-4chan"))
        step(100, lambda: [x.close() for x in state.get("web") or []])
        run_steps()

    app.connect_after("activate", on_activate)
    app.run([sys.argv[0]])
    print("ERRORS", errors)
    return 1 if errors else 0


if __name__ == "__main__":
    drive.OUT = sys.argv[1] if len(sys.argv) > 1 else "/tmp/shots16"
    os.makedirs(drive.OUT, exist_ok=True)
    sys.exit(main())
