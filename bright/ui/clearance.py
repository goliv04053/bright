# SPDX-License-Identifier: GPL-3.0-or-later
"""Passing a site's browser check (Cloudflare, DDoS-Guard, POWBlock…) on its own,
after Chance's CloudflareInterceptor (lib/services/cloudflare.dart).

1. The check page loads in a hidden WebKit view, with the app's user agent and
   the browser's own cookies. Most checks pass there by themselves in a few
   seconds; the cookies are then copied to the app and the request is retried.
2. Each site's main domain learns how long its check takes (up to 14 s), so the
   next time the app waits that long before asking anything. Proof-of-work
   checks (8chan's POWBlock, 40 s or more) are left to finish, up to POW_WAIT.
3. If the check wants a click, the same view (the check does not start over)
   moves into a small window, but only for something the user just did. Pages
   that refresh on their own show a banner with a Verify button instead.
4. One check at a time per domain: requests that hit the same check wait for it.
5. Some sites only accept the browser that passed the check. Then the app sends
   that site's requests through the hidden view (fetch() in its page).
"""
from __future__ import annotations

import base64
import json
import re
import threading
import time

from gi.repository import GLib

from .. import net
from . import webpost

OK, NEEDS_USER, CANCELLED, BLOCKED, FAILED = "ok", "needs-user", "cancelled", "blocked", "failed"

DEFAULT_WAIT = 5.0          # Chance's kDefaultHeadlessTime
MAX_WAIT = 14.0             # learned waits over this are "unreasonable"
RECENT = 10.0               # a check again this soon: the site wants the browser itself
POW_WAIT = 150.0            # proof-of-work checks (8chan's POWBlock) take 40 s or more
POW_MARKERS = ("POWBlock", 'id="progressFill"')

TITLES = ("Cloudflare", "Just a moment", "Please wait", "Verification Required", "Un momento",
          "Um momento", "لحظة", "Managed challenge", "DDoS-Guard", "Checking your browser")

PAGE_JS = "document.title + '\\n' + document.documentElement.outerHTML.slice(0, 60000)"

# Clicks in the page, or focus going into the check's frame, mean a person did
# something (Chance's userInput channel).
INPUT_JS = """
document.addEventListener('click', () => window.webkit.messageHandlers.brightInput.postMessage('click'), true);
window.addEventListener('blur', () => window.webkit.messageHandlers.brightInput.postMessage('blur'));
"""

FETCH_JS = """
for (const c of cookie.split(';')) if (c.trim()) document.cookie = c.trim() + '; path=/';
const opts = {credentials: 'include', headers: JSON.parse(headers)};
const r = await fetch(url, opts);
const b = new Uint8Array(await r.arrayBuffer());
let s = '';
for (let i = 0; i < b.length; i += 0x8000) s += String.fromCharCode.apply(null, b.subarray(i, i + 0x8000));
return JSON.stringify([r.status, btoa(s), r.headers.get('retry-after') || '']);
"""
# Catches what a page posts to itself (4chan's captcha page runs as a frame of
# the board and hands its answer to window.parent, which is the page itself
# when it is loaded on its own).
MESSAGE_JS = """
window.addEventListener('message', (e) => {
  let d = e.data;
  try { if (typeof d === 'string') d = JSON.parse(d); } catch (_) { return; }
  if (d && typeof d === 'object' && Object.prototype.hasOwnProperty.call(d, %s))
    window.webkit.messageHandlers.brightPage.postMessage(JSON.stringify(d));
});
"""

FORBIDDEN = {"user-agent", "accept-encoding", "referer", "origin", "cookie", "host", "connection"}


def challenge_title(title: str) -> bool:
    title = title or ""
    return any(t in title for t in TITLES) or title.endswith(("…", "..."))


def is_challenge(title: str, html: str) -> bool:
    return challenge_title(title) or net.looks_like_gateway(html.encode("utf-8", "replace"))


def check_url(exc) -> str:
    """Where the check runs. A refused script or JSON address (8chan's boards.js),
    or an answer with no page, would be downloaded instead of shown: those go
    to the site's home page, as Chance does for 8chan. Everything else stays on
    the refused address itself, because some hosts have no home page of their
    own (sys.4chan.org sends you to another domain, where the pass is no good)."""
    import urllib.parse
    path = urllib.parse.urlsplit(exc.url).path.lower()
    if path.endswith((".js", ".json")) or b"<html" not in (exc.body or b"")[:4000].lower():
        return exc.page
    return exc.url


class _Job:
    def __init__(self, key, url, site_name):
        self.key = key
        self.url = url
        self.site_name = site_name
        self.waiters = []          # on_done callbacks
        self.interactive = False
        self.view = None
        self.window = None
        self.started = time.monotonic()
        self.user_input = False
        self.timer = 0
        self.done = False
        self.loads = 0
        self.pow = False           # a proof-of-work page: it passes on its own, given time


class Clearance:
    def __init__(self, window):
        self.window = window
        self.jobs: dict[str, _Job] = {}
        self.views: dict[str, object] = {}       # origin -> view that passed its check
        self.cleared_at: dict[str, float] = {}   # origin -> when
        self.retries: dict[str, list[float]] = {}
        if webpost.available():
            net.set_browser_fetcher(self.browser_fetch)
            net.set_page_runner(self.page_message)

    # --- learned waits ----------------------------------------------------------
    def _wait_key(self, key):
        return f"clearance-wait:{key}"

    def known_wait(self, key) -> float | None:
        v = self.window.storage.get_value(self._wait_key(key))
        if isinstance(v, (int, float)) and 0 < v <= MAX_WAIT:
            return float(v)
        return None

    def _learn(self, job: _Job, shown: bool):
        known = self.known_wait(job.key)
        if job.pow:
            return                 # proof of work: no learned wait, _timed_out keeps waiting
        if job.user_input:
            if known is not None:
                self.window.storage.set_value(self._wait_key(job.key), None)   # back to the default
            return
        took = time.monotonic() - job.started + 1.0
        if took > (known or DEFAULT_WAIT) and took <= MAX_WAIT:
            self.window.storage.set_value(self._wait_key(job.key), round(took, 1))

    # --- the decision callers need ----------------------------------------------
    def recently_cleared(self, url) -> bool:
        t = self.cleared_at.get(net.origin(url))
        return t is not None and time.monotonic() - t < RECENT

    def quick_retry(self, url) -> bool:
        """The site asked again right after its check passed. The first few
        times, switch its requests to the browser and try again; after that,
        stop (no endless loop) and let the user see the check."""
        origin = net.origin(url)
        now = time.monotonic()
        recent = [t for t in self.retries.get(origin, []) if now - t < RECENT]
        if len(recent) >= 3:
            return False
        self.retries[origin] = recent + [now]
        net.use_browser_for(origin)
        return True

    # --- passing a check ----------------------------------------------------------
    def start(self, exc, site_name, *, interactive, on_done, show_now=False):
        """Pass the check behind exc (a net.GatewayRequired). on_done(result) runs
        once, with OK, NEEDS_USER (background request; nothing shown),
        CANCELLED, BLOCKED or FAILED."""
        key = net.host_key(exc.url)
        job = self.jobs.get(key)
        if job is None:
            job = self.jobs[key] = _Job(key, check_url(exc), site_name)
            job.waiters.append(on_done)
            job.interactive = interactive
            self._run(job, show_now=show_now and interactive)
            return
        job.waiters.append(on_done)
        if interactive and not job.interactive:
            job.interactive = True
            if show_now and job.window is None:
                self._show(job)

    def _run(self, job: _Job, show_now: bool):
        view = webpost.make_view()
        job.view = view
        ucm = view.get_user_content_manager()
        ucm.register_script_message_handler("brightInput", None)
        ucm.connect("script-message-received::brightInput", lambda *_a: setattr(job, "user_input", True))
        view.connect("load-changed", self._on_load, job)
        view.connect("load-failed", self._on_failed, job)
        view.load_uri(net.rewrite(job.url))
        if show_now:
            self._show(job)
            return
        wait = self.known_wait(job.key) or DEFAULT_WAIT
        job.timer = GLib.timeout_add(int(wait * 1000), self._timed_out, job)

    def _on_load(self, view, event, job: _Job):
        from gi.repository import WebKit
        if job.done or event != WebKit.LoadEvent.FINISHED:
            return
        job.loads += 1
        view.evaluate_javascript(INPUT_JS, -1, None, None, None, None, None)
        view.evaluate_javascript(PAGE_JS, -1, None, None, None, self._check, job)

    def _on_failed(self, view, _event, _uri, error, job: _Job):
        if job.done or job.window is not None:
            return False
        # A failed page can still recover (Chance waits 3 s before giving up).
        GLib.timeout_add(3000, lambda: (job.loads == 0 and self._finish(job, FAILED), False)[1])
        return False

    def _check(self, view, res, job: _Job):
        if job.done:
            return
        try:
            text = view.evaluate_javascript_finish(res).to_string()
        except GLib.Error:
            return
        title, _sep, html = text.partition("\n")
        if net.is_disclaimer(view.get_uri() or ""):
            # 8chan's "I agree" page, after its proof of work: the person agrees
            job.pow = False
            if job.window is None:
                if job.interactive:
                    self._show(job)
                else:
                    self._finish(job, NEEDS_USER)
            return
        if any(m in html for m in POW_MARKERS):
            job.pow = True
        if not title and not re.sub(r"<[^>]*>", "", html).strip():
            return                 # an empty error page is not a passed check
        if net.looks_blocked(html.encode("utf-8", "replace")):
            self._finish(job, BLOCKED)
        elif not is_challenge(title, html):
            self._finish(job, OK)

    def _timed_out(self, job: _Job):
        job.timer = 0
        if job.done:
            return False
        if job.pow and time.monotonic() - job.started < POW_WAIT:
            job.timer = GLib.timeout_add(2000, self._timed_out, job)   # still counting
            return False
        if job.interactive:
            self._show(job)
        else:
            self._finish(job, NEEDS_USER)
        return False

    def _show(self, job: _Job):
        if job.timer:
            GLib.source_remove(job.timer)
            job.timer = 0
        job.window = webpost.GatewayWindow(self.window, job.view, job.site_name,
                                           on_close=lambda: self._finish(job, CANCELLED),
                                           on_done=lambda: self._finish(job, OK))
        job.window.present()

    def _finish(self, job: _Job, result):
        if job.done:
            return
        job.done = True
        if job.timer:
            GLib.source_remove(job.timer)
        self.jobs.pop(job.key, None)
        if job.window is not None:
            job.window.release()
        view = job.view

        def tell(_n=0):
            for on_done in job.waiters:
                on_done(result)
        if result == OK:
            self._learn(job, job.window is not None)
            origin = net.origin(job.url)
            self.cleared_at[origin] = time.monotonic()
            old = self.views.pop(origin, None)
            if old is not None and old is not view:
                old.try_close()
            self.views[origin] = view
            while len(self.views) > 4:
                self.views.pop(next(iter(self.views))).try_close()
            webpost.copy_cookies(view, net.rewrite(job.url), tell)
            return
        view.stop_loading()
        view.try_close()
        tell()

    # --- requests through the browser -------------------------------------------
    def browser_fetch(self, url, headers, timeout):
        """net.fetch() for origins in browser mode. Runs on a worker thread."""
        done = threading.Event()
        box = {}
        GLib.idle_add(lambda: (self._fetch_main(url, headers, box, done), False)[1])
        if not done.wait(timeout + 10):
            raise TimeoutError(f"timed out: {url}")
        if "error" in box:
            raise box["error"]
        status, b64, retry_after = box["result"]
        body = base64.b64decode(b64)   # raw bytes: pictures and non-UTF-8 pages too
        if status in (403, 429, 503) and net.looks_blocked(body):
            raise net.Blocked(status, url, body)
        if status in (403, 429, 503) and net.looks_like_gateway(body) or status == 403 and retry_after:
            raise net.GatewayRequired(url, status, body)
        if status >= 400:
            raise net.HTTPError(status, url, body)
        return body

    # --- pages that answer through their scripts ------------------------------
    def page_message(self, url, key, referer, timeout):
        """net.page_message(): load url in a hidden view (its scripts run, and
        any browser check on the way passes as usual) and return the first
        message it posts whose data has `key`. Runs on a worker thread."""
        done = threading.Event()
        box = {}
        GLib.idle_add(lambda: (self._page_main(url, key, referer, box, done), False)[1])
        finished = done.wait(timeout)
        GLib.idle_add(lambda: (self._page_close(box), False)[1])
        if not finished or "result" not in box:
            raise TimeoutError(f"no answer from the page: {url}")
        return box["result"]

    def _page_main(self, url, key, referer, box, done):
        from gi.repository import WebKit
        view = box["view"] = webpost.make_view()
        ucm = view.get_user_content_manager()
        ucm.add_script(WebKit.UserScript.new(
            MESSAGE_JS % json.dumps(key), WebKit.UserContentInjectedFrames.TOP_FRAME,
            WebKit.UserScriptInjectionTime.START, None, None))
        ucm.register_script_message_handler("brightPage", None)

        def got(_m, value):
            if "result" in box:
                return
            try:
                box["result"] = json.loads(value.to_string())
            except ValueError:
                return
            done.set()
        ucm.connect("script-message-received::brightPage", got)
        req = WebKit.URIRequest.new(net.rewrite(url))
        hdrs = req.get_http_headers()
        if referer and hdrs is not None:
            hdrs.append("Referer", referer)
        view.load_request(req)

    def _page_close(self, box):
        view = box.pop("view", None)
        if view is not None:
            view.try_close()

    def _fetch_main(self, url, headers, box, done):
        from gi.repository import WebKit
        origin = net.origin(url)
        view = self.views.get(origin)

        def run(view):
            hdrs = {k: v for k, v in headers.items() if k.lower() not in FORBIDDEN}
            args = GLib.Variant("a{sv}", {"url": GLib.Variant("s", net.rewrite(url)),
                                          "headers": GLib.Variant("s", json.dumps(hdrs)),
                                          # the site's own cookies (karachan's rules), set on the page
                                          "cookie": GLib.Variant("s", next(
                                              (v for k, v in headers.items() if k.lower() == "cookie"), ""))})

            def got(v, res, _d):
                try:
                    box["result"] = json.loads(v.call_async_javascript_function_finish(res).to_string())
                except (GLib.Error, ValueError) as e:
                    print("bright: fetch through the browser failed:", url, e, flush=True)
                    box["error"] = net.HTTPError(0, url, str(e).encode())
                done.set()
            try:
                view.call_async_javascript_function(FETCH_JS, -1, args, None, None, None, got, None)
            except Exception as e:  # noqa: BLE001 - never leave the worker waiting
                box["error"] = e
                done.set()

        if view is not None and not view.is_loading():
            run(view)
            return
        if view is None:
            view = self.views[origin] = webpost.make_view()
            view.load_uri(net.rewrite(origin + "/"))

        def loaded(v, event):
            if event != WebKit.LoadEvent.FINISHED:
                return

            def titled(vv, res, _d):
                try:
                    title = vv.evaluate_javascript_finish(res).to_string()
                except GLib.Error:
                    title = ""
                if box.get("ran") or challenge_title(title) or net.is_disclaimer(vv.get_uri() or ""):
                    return             # a check page: wait for the page it leads to
                box["ran"] = True
                vv.disconnect(hid)
                run(vv)
            v.evaluate_javascript("document.title", -1, None, None, None, titled, None)
        hid = view.connect("load-changed", loaded)

