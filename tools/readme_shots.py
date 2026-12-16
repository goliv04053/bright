#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""README screenshots from a real site: a board's catalog and one of its threads.

Needs internet. Uses a throwaway profile, so your own settings, history and cache
are not touched. The window shows on screen for about half a minute.

    BRIGHT_LANG=en    python3 tools/readme_shots.py OUTDIR [site] [board] [thread]
    BRIGHT_LANG=pt_BR python3 tools/readme_shots.py OUTDIR [site] [board] [thread]

site defaults to 4chan and board to po (Papercraft & Origami, a calm, safe-for-work
board). Without a thread number it picks the first thread that isn't pinned and has
images and replies. It saves catalog-LANG.png, thread-LANG.png and posts-LANG.txt,
the text of every post in the thread, so the screenshots can be checked before
they go into the README. Copy the PNGs to docs/screenshots/LANG/.

The catalog shows whatever is on the board right now. To leave a thread out of the
catalog picture, hide it the way a user would: BRIGHT_HIDE=123,456 (thread numbers).
The throwaway profile also has "Show 18+ boards" turned off.
"""
import os
import re
import sys
import tempfile
import traceback
from html import unescape

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))

_tmp = tempfile.mkdtemp(prefix="bright-shots-")
for var, sub in (("XDG_CONFIG_HOME", "c"), ("XDG_DATA_HOME", "d"), ("XDG_CACHE_HOME", "k")):
    os.environ[var] = os.path.join(_tmp, sub)
os.environ.pop("BRIGHT_FIXTURES", None)

import gi  # noqa: E402

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import GLib  # noqa: E402

import drive  # noqa: E402
from bright import i18n  # noqa: E402
from bright.app import BrightApp  # noqa: E402

LANG = i18n.LANG
errors = []


def plain(html):
    text = re.sub(r"<br\s*/?>", "\n", html or "")
    return unescape(re.sub(r"<[^>]+>", "", text)).strip()


def main(site_key, board, thread_id):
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
        w = app.window
        w.set_default_size(1300, 850)
        w.settings["show_nsfw_boards"] = False
        for tid in filter(None, os.environ.get("BRIGHT_HIDE", "").split(",")):
            w.storage.set_thread_hidden(site_key, board, int(tid), True)

        def open_board():
            w.go_to_board(site_key, board)
        step(3000, open_board)
        step(9000, lambda: drive.shot(w, f"catalog-{LANG}"))

        def open_thread():
            cat = w.nav.get_visible_page()
            threads = cat.threads
            print("threads in the catalog:", len(threads), flush=True)
            if thread_id:
                t = next((t for t in threads if t.id == thread_id), None)
            else:
                t = next((t for t in threads if not t.is_sticky and t.image_count >= 3
                          and t.reply_count >= 5), None) or next(t for t in threads if not t.is_sticky)
            print("thread:", t.id, t.title, flush=True)
            w.open_thread(w.site, board, t.id, preview=t)
        step(300, open_thread)

        def dump():
            page = w.nav.get_visible_page()
            with open(os.path.join(drive.OUT, f"posts-{LANG}.txt"), "w") as f:
                f.write(f"{site_key} /{board}/ thread {page.thread.id}\n\n")
                for p in page.thread.posts:
                    files = ", ".join(a.filename for a in p.attachments)
                    f.write(f"--- No. {p.id} {p.name} {('[' + files + ']') if files else ''}\n")
                    if p.subject:
                        f.write(f"Subject: {plain(p.subject)}\n")
                    f.write(plain(p.text) + "\n\n")
        step(8000, dump)
        step(300, lambda: drive.shot(w, f"thread-{LANG}"))
        run_steps()

    app.connect_after("activate", on_activate)
    app.run([sys.argv[0]])
    print("ERRORS", errors)
    return 1 if errors else 0


if __name__ == "__main__":
    drive.OUT = sys.argv[1] if len(sys.argv) > 1 else "readme-shots"
    os.makedirs(drive.OUT, exist_ok=True)
    site = sys.argv[2] if len(sys.argv) > 2 else "4chan"
    board_name = sys.argv[3] if len(sys.argv) > 3 else "po"
    tid = int(sys.argv[4]) if len(sys.argv) > 4 else None
    sys.exit(main(site, board_name, tid))
