#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Check against the real sites with the app window, on a throwaway profile.

    python3 tools/real_check_gui.py . OUTDIR

Reads OUTDIR/sites.json from tools/real_check_sites.py. For every site that asked for a
browser check there, opens that site's board in the app and waits for the
hidden check (up to 45 s). Then opens 4chan /po/ and shows 4chan's captcha
dialog for a real captcha, takes a picture of it, and closes it without
sending anything. No pictures of the sites' content are saved, only of the
check windows and of the captcha over /po/.
"""
import json
import os
import shutil
import sys
import tempfile
import time
import traceback

ROOT, OUT = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
os.environ.pop("BRIGHT_FIXTURES", None)
TMP = tempfile.mkdtemp(prefix="bright-real-")
for var, sub in (("XDG_CONFIG_HOME", "c"), ("XDG_DATA_HOME", "d"), ("XDG_CACHE_HOME", "k")):
    os.environ[var] = os.path.join(TMP, sub)

results = json.load(open(os.path.join(OUT, "sites.json")))
gated = [k for k, r in results.items() if "browser-check" in (r.get("boards"), r.get("catalog"))]

from bright.sites import BUILTIN_SITES, known_sites  # noqa: E402

cfg = os.path.join(TMP, "c", "bright")
os.makedirs(cfg, exist_ok=True)
sites = {**known_sites(), **BUILTIN_SITES}
json.dump({"sites": {k: sites[k] for k in ["4chan"] + gated}, "current_site": "4chan"},
          open(os.path.join(cfg, "settings.json"), "w"))

import gi  # noqa: E402

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import GLib, Gtk  # noqa: E402

import drive  # noqa: E402
from bright import net  # noqa: E402
from bright.app import BrightApp  # noqa: E402
from bright.posting import DraftPost  # noqa: E402

drive.OUT = OUT
report = {}


def main():
    app = BrightApp()

    def page():
        return app.window.nav.get_visible_page()

    def gateway_windows():
        return [w for w in Gtk.Window.list_toplevels()
                if type(w).__name__ == "GatewayWindow" and w.get_visible()]

    def wait_for(cond, limit, done):
        start = time.time()

        def tick():
            try:
                ok = cond()
            except Exception:  # noqa: BLE001
                ok = False
            if ok or time.time() - start > limit:
                done(ok, time.time() - start)
                return False
            return True
        GLib.timeout_add(1000, tick)

    def site_test(i=0):
        w = app.window
        if i >= len(gated):
            return captcha_test()
        key = gated[i]
        r = results[key]
        board = r.get("board")
        print(f"== {key} /{board}/", flush=True)
        if not board:
            report[key] = "no board name to open"
            return site_test(i + 1)
        w.go_to_board(key, board)
        state = {"shot": False}

        def loaded():
            p = page()
            if gateway_windows() and not state["shot"]:
                state["shot"] = True
                drive.shot(gateway_windows()[0], f"verificacao-{key}")
            return bool(getattr(p, "threads", None))

        def done(ok, took):
            host = net.host_key(f"https://{sites[key].get('baseUrl', '')}/")
            report[key] = {"loaded": ok, "seconds": round(took), "window_shown": state["shot"],
                           "learned_wait": w.clearance.known_wait(host) if hasattr(w, "clearance") else None,
                           "browser_mode": any(net.uses_browser(o) for o in list(net._browser_origins))}
            print(key, report[key], flush=True)
            for g in gateway_windows():
                g.close()
            GLib.timeout_add(500, lambda: (site_test(i + 1), False)[1])
        wait_for(loaded, 45, done)

    def captcha_test():
        w = app.window
        print("== 4chan captcha over /po/ (nothing is sent)", flush=True)
        w.go_to_board("4chan", "po")
        from bright.ui.captcha4 import Captcha4Dialog
        site = w.site_for("4chan")
        got = {}
        dlg = Captcha4Dialog(w, site, site.captcha_request(DraftPost("po", None)),
                             on_solved=lambda a: got.update(solved=a),
                             on_web=lambda reason: got.update(web=reason))

        def show():
            dlg.present_for(w)
            return False

        def look():
            name = dlg.stack.get_visible_child_name()
            info = {"page": name, "falls_back_to_4chan_page": got.get("web"), "closed": dlg.closed}
            if dlg.challenge is not None:
                info["kind"] = dlg.challenge.kind
                info["slide"] = int(dlg.scale.get_value())
                info["slide_max"] = int(dlg.scale.get_adjustment().get_upper())
            if name == "problem":
                info["message"] = dlg.status_title.get_label() + " / " + dlg.status_desc.get_label()
            report["captcha"] = info
            print("captcha", info, flush=True)
            drive.shot(w, "captcha-real")
            return False

        def finish():
            if not dlg.closed:
                dlg.force_close()
            app.quit()
            return False
        GLib.timeout_add(3000, show)
        GLib.timeout_add(13000, look)
        GLib.timeout_add(15000, finish)

    def on_activate(_a):
        app.window.set_default_size(1200, 820)
        GLib.timeout_add(2500, lambda: (site_test(), False)[1])

    app.connect_after("activate", on_activate)
    try:
        app.run([sys.argv[0]])
    except Exception:  # noqa: BLE001
        traceback.print_exc()
    json.dump(report, open(os.path.join(OUT, "gui-report.json"), "w"), indent=1)
    print("REPORT", json.dumps(report, indent=1), flush=True)
    shutil.rmtree(TMP, ignore_errors=True)


if __name__ == "__main__":
    main()
