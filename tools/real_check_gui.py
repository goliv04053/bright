#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Check against the real sites with the app window, on a throwaway profile.

    python3 tools/real_check_gui.py . OUTDIR

Reads OUTDIR/sites.json from tools/real_check_sites.py. For every site that asked for a
browser check there, switches the app to that site and waits for its boards and the
hidden check (REAL_WAIT, default 60 s; a check that wants a click shows its window).
Then opens 4chan /po/ and shows 4chan's captcha dialog for a real captcha, takes a
picture of it, and closes it without sending anything.

REAL_SITES=karachan,4chan picks the sites ("4chan" is the captcha step, which waits
twice REAL_WAIT so a person can pass 4chan's check); REAL_PAUSE is the pause between
sites; REAL_THREAD=<number> asks for the captcha of a reply in that /po/ thread
instead of a new thread's. The report lists every check the app ran. No pictures of
the sites' content are saved, only of the check windows and of the captcha dialog.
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

# Slower runs, so a person can pass the checks: REAL_WAIT seconds per site
# (the captcha gets twice that) and REAL_PAUSE seconds between sites.
WAIT = int(os.environ.get("REAL_WAIT", "60"))
PAUSE = float(os.environ.get("REAL_PAUSE", "0.5"))
results = json.load(open(os.path.join(OUT, "sites.json")))
gated = [k for k, r in results.items() if "browser-check" in (r.get("boards"), r.get("catalog"))]
# REAL_SITES=karachan (comma list) tests only those sites, one careful visit
# each; add "4chan" to also show the captcha. Unset: every gated site + captcha.
ONLY = [k for k in os.environ.get("REAL_SITES", "").split(",") if k]
if ONLY:
    gated = [k for k in ONLY if k != "4chan"]
CAPTCHA = not ONLY or "4chan" in ONLY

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
checks = []   # every check the app ran: address path, how it ended, seconds


def _watch_checks():
    import urllib.parse
    from bright.ui import clearance as cl
    start, finish = cl.Clearance.start, cl.Clearance._finish

    def start_(self, exc, site_name, **kw):
        checks.append({"asked_by": urllib.parse.urlsplit(exc.url).path, "status": exc.status,
                       "page_bytes": len(exc.body or b""), "interactive": kw.get("interactive"),
                       "show_now": kw.get("show_now"), "t": round(time.time())})
        return start(self, exc, site_name, **kw)

    def finish_(self, job, result):
        if not job.done:
            checks.append({"loaded": urllib.parse.urlsplit(job.url).path, "result": result, "pow": job.pow,
                           "loads": job.loads, "window": job.window is not None,
                           "seconds": round(time.monotonic() - job.started)})
        return finish(self, job, result)
    cl.Clearance.start, cl.Clearance._finish = start_, finish_


_watch_checks()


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
            return captcha_test() if CAPTCHA else end()
        key = gated[i]
        print(f"== {key}", flush=True)
        w.boards_by_name = {}
        w.select_site(key, open_last_board=False)
        state = {"shot": False, "stages": []}
        host = net.host_key(f"https://{sites[key].get('baseUrl', '')}/")

        def loaded():
            job = w.clearance.jobs.get(host)
            if job is not None and job.view is not None:   # how far the check got (address path only)
                import urllib.parse
                stage = {"pow": job.pow, "loads": job.loads, "window": job.window is not None,
                         "path": urllib.parse.urlsplit(job.view.get_uri() or "").path}
                if not state["stages"] or state["stages"][-1][1] != stage:
                    state["stages"].append((round(time.time() - state.setdefault("t0", time.time())), stage))
            wins = gateway_windows()
            if wins and not state["shot"]:
                state["shot"] = True
                drive.shot(wins[0], f"verificacao-{key}")
                print(key, "the check window is showing", flush=True)
            return w.site is not None and w.site.key == key and len(w.boards_by_name) > 0

        def done(ok, took):
            report[key] = {"check_stages": state["stages"], "checks": list(checks), "boards_loaded": ok, "n_boards": len(w.boards_by_name), "seconds": round(took),
                           "window_shown": state["shot"], "learned_wait": w.clearance.known_wait(host),
                           "browser_mode": sorted(net._browser_origins)}
            if ok:
                return finish_site()
            report[key]["sidebar"] = {"page": w.side_stack.get_visible_child_name(),
                                      "error": w.side_error.get_description()}
            diagnose(key, lambda d: (report[key].update(diagnosis=d), finish_site()))

        def finish_site():
            print(key, report[key], flush=True)
            for g in gateway_windows():
                g.close()
            GLib.timeout_add(int(PAUSE * 1000), lambda: (site_test(i + 1), False)[1])
        wait_for(loaded, WAIT, done)

    def diagnose(key, then):
        """One more request when the boards didn't come: what the site sent
        back (only its shape: length, title and markers, never its posts)."""
        site = app.window.site_for(key)

        def work():
            out = {}
            try:
                out["get_boards"] = f"ok {len(site.get_boards())}"
            except Exception as e:  # noqa: BLE001
                out["get_boards"] = f"{type(e).__name__}: {str(e)[:200]}"
            if key == "karachan":
                import re
                # where the board list lives now: board-like links on the home page,
                # and the element that holds them (names and ids only, no posts)
                try:
                    home = site._get(f"https://{site.base_url}/")
                    from bright.spans import parse_html
                    doc = parse_html(home)
                    links = {}
                    for a in doc.select("a"):
                        href = a.attr("href") or ""
                        m = re.fullmatch(r"(?:https?://[^/]*karachan[^/]*)?/([a-z0-9]{1,8})/(?:index\.html)?", href)
                        if m:
                            links.setdefault(m.group(1), [a.attr("title") or "", {k: v for k, v in a.attrs.items()
                                                                                  if k != "href"}])
                    t = re.search(r"<title>(.*?)</title>", home, re.S | re.I)
                    out["home"] = {"length": len(home), "title": t.group(1).strip()[:80] if t else None,
                                   "board_links": len(links), "examples": dict(list(links.items())[:6]),
                                   "ids": sorted(set(re.findall(r'id="([^"]+)"', home)))[:40],
                                   "data_attrs": sorted(set(re.findall(r'(data-[a-z-]+)=', home)))[:30]}
                except Exception as e:  # noqa: BLE001
                    out["home"] = f"{type(e).__name__}: {str(e)[:200]}"
                try:
                    html = site._get(f"https://{site.base_url}/search.php")
                    t = re.search(r"<title>(.*?)</title>", html, re.S | re.I)
                    out["page"] = {"length": len(html), "title": t.group(1).strip()[:80] if t else None,
                                   "has_menu": 'id="menu"' in html,
                                   "imageboard_links": html.count('data-linktype="imageboard"'),
                                   "data_short": html.count("data-short"),
                                   "mentions_regulamin": "regulamin" in html.lower(),
                                   "looks_like_check": net.looks_like_gateway(html.encode()),
                                   "browser_mode": net.uses_browser(net.origin(f"https://{site.base_url}/"))}
                except Exception as e:  # noqa: BLE001
                    out["page"] = f"{type(e).__name__}: {str(e)[:200]}"
            return out
        net.submit(work, callback=then, error=lambda e: then({"diagnosis_error": repr(e)[:200]}))

    def end():
        for g in gateway_windows():
            g.close()
        GLib.timeout_add(1000, lambda: (app.quit(), False)[1])

    def captcha_test():
        w = app.window
        print("== 4chan captcha over /po/ (nothing is sent)", flush=True)
        w.go_to_board("4chan", "po")
        from bright.ui.captcha4 import Captcha4Dialog
        site = w.site_for("4chan")
        got = {}
        # REAL_THREAD=<number>: the captcha for a reply in that thread (4chan is
        # stricter with new threads); otherwise the captcha for a new thread.
        thread = int(os.environ.get("REAL_THREAD") or 0) or None
        print("captcha for", f"a reply in thread {thread}" if thread else "a new thread", flush=True)
        dlg = Captcha4Dialog(w, site, site.captcha_request(DraftPost("po", thread)),
                             on_solved=lambda a: got.update(solved=a),
                             on_web=lambda reason: got.update(web=reason))

        def show():
            dlg.present_for(w)
            return False

        state = {"shot": False, "start": time.time()}

        def look():
            wins = gateway_windows()
            if wins and not state["shot"]:
                state["shot"] = True
                drive.shot(wins[0], "verificacao-4chan-captcha")
                print("captcha: the check window is showing; click it if it asks", flush=True)
            name = dlg.stack.get_visible_child_name()
            waiting = name == "wait" and not dlg.closed and not got.get("web")
            if waiting and time.time() - state["start"] < 2 * WAIT:
                return True
            info = {"page": name, "falls_back_to_4chan_page": got.get("web"), "closed": dlg.closed,
                    "seconds": round(time.time() - state["start"]), "check_window_shown": state["shot"],
                    "browser_mode": sorted(net._browser_origins)}
            if dlg.challenge is not None:
                info["kind"] = dlg.challenge.kind
                info["slide"] = int(dlg.scale.get_value())
                info["slide_max"] = int(dlg.scale.get_adjustment().get_upper())
            if name == "problem":
                info["message"] = dlg.status_title.get_label() + " / " + dlg.status_desc.get_label()
            report["captcha"] = info
            print("captcha", info, flush=True)
            GLib.timeout_add(1500, shoot)
            return False

        def shoot():
            drive.shot(w, "captcha-real")
            GLib.timeout_add(1000, finish)
            return False

        def finish():
            if not dlg.closed:
                dlg.force_close()
            for g in gateway_windows():
                g.close()
            app.quit()
            return False
        GLib.timeout_add(int(PAUSE * 1000) + 3000, show)
        GLib.timeout_add(int(PAUSE * 1000) + 4000, lambda: (GLib.timeout_add(1000, look), False)[1])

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
