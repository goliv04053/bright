# SPDX-License-Identifier: GPL-3.0-or-later
"""Posting through the site's own page in an embedded WebKitGTK view
(Chance's "web posting fallback"). The reply is filled in for the user, who
solves the captcha and presses the site's button; the window notices the
success page and closes."""
from __future__ import annotations

import json

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, GLib, Gtk  # noqa: E402
from ..i18n import _  # noqa: E402

try:
    gi.require_version("WebKit", "6.0")
    from gi.repository import WebKit  # noqa: E402
except (ValueError, ImportError):  # WebKitGTK 6 not installed
    WebKit = None

_session = None


def match_user_agent():
    """Make the app's own requests use the embedded browser's user agent.

    cf_clearance is tied to the user agent, so both must send the same one.
    The browser keeps WebKit's own (Safari-like) string: Cloudflare compares
    what the page says it is with what the engine really does, and a WebKit
    view that claims to be Chrome never passes its check (it loops)."""
    from .. import net
    if WebKit is not None:
        net.USER_AGENT = WebKit.Settings().get_user_agent()


def available() -> bool:
    return WebKit is not None


def close_on_escape(window):
    """Modal windows close on Esc and Ctrl+W (HIG Windows)."""
    ctl = Gtk.ShortcutController()
    for accel in ("Escape", "<Control>w"):
        ctl.add_shortcut(Gtk.Shortcut.new(Gtk.ShortcutTrigger.parse_string(accel),
                                          Gtk.CallbackAction.new(lambda *_a: (window.close(), True)[1])))
    window.add_controller(ctl)


def make_view():
    from .. import net
    view = WebKit.WebView(network_session=network_session())
    if net.USER_AGENT != view.get_settings().get_user_agent():
        match_user_agent()   # cf_clearance is tied to the user agent
    return view


def copy_cookies(view, uri, done=None):
    """Copy the browser's cookies for uri into the app's own cookie jar."""
    from .. import net
    mgr = view.get_network_session().get_cookie_manager()

    def got(m, res):
        try:
            cookies = m.get_cookies_finish(res)
        except GLib.Error:
            cookies = []
        rows = []
        for c in cookies:
            exp = c.get_expires()
            rows.append((c.get_domain(), c.get_path(), c.get_name(), c.get_value(), c.get_secure(),
                         int(exp.to_unix()) if exp is not None else None))
        net.import_cookies(rows)
        if done:
            done(len(rows))
    mgr.get_cookies(uri, None, got)


def network_session():
    """One persistent session, so logins and Cloudflare clearance survive restarts."""
    global _session
    if _session is None:
        from ..net import cache_dir
        from ..storage import data_dir
        data = data_dir() / "webkit"
        cache = cache_dir() / "webkit"
        data.mkdir(parents=True, exist_ok=True)
        cache.mkdir(parents=True, exist_ok=True)
        _session = WebKit.NetworkSession.new(str(data), str(cache))
        _session.get_cookie_manager().set_persistent_storage(
            str(data / "cookies.sqlite"), WebKit.CookiePersistentStorage.SQLITE)
        from .. import net
        for entry in net.site_cookies():
            _push_site_cookie(*entry)
        net._site_cookie_hooks.append(lambda *e: GLib.idle_add(lambda: (_push_site_cookie(*e), False)[1]))
    return _session


def _push_site_cookie(host, name, value):
    """Put a site's own cookie (karachan's rules) in the built-in browser."""
    gi.require_version("Soup", "3.0")
    from gi.repository import Soup
    cookie = Soup.Cookie.new(name, value, host, "/", 365 * 24 * 3600)
    _session.get_cookie_manager().add_cookie(cookie, None, None, None)


FILL_JS = """
(function(fields) {
  const forms = Array.from(document.querySelectorAll('form[name="post"], form#postform, form#qrForm, form'));
  let filled = 0;
  for (const form of forms) {
    for (const [name, value] of Object.entries(fields)) {
      if (!value) continue;
      const el = form.querySelector('[name="' + name + '"]');
      if (el && !el.value) { el.value = value; el.dispatchEvent(new Event('input', {bubbles: true})); filled++; }
    }
    if (filled) {
      const box = form.querySelector('textarea');
      if (box) { box.scrollIntoView({block: 'center'}); box.focus(); }
      return filled;
    }
  }
  return filled;
})(%s);
"""


class WebPostWindow(Adw.Window):
    def __init__(self, parent, site, draft, reason: str, on_success):
        super().__init__(transient_for=parent, modal=True, default_width=900, default_height=760,
                         title=_("Post Through the Site's Page"))
        self.site = site
        self.draft = draft
        self.on_success = on_success
        self.done = False

        tv = Adw.ToolbarView()
        header = Adw.HeaderBar()
        self.wtitle = Adw.WindowTitle(title=_("Post Through the Site's Page"), subtitle=site.name)
        header.set_title_widget(self.wtitle)
        tv.add_top_bar(header)
        banner = Adw.Banner(revealed=True)
        msg = _("{reason}. Your reply is already filled in: solve the captcha and send it with the site's button.").format(
            reason=reason)
        if draft.files:
            msg += " " + _("Attach the file again in the site's form.")
        banner.set_title(msg)
        tv.add_top_bar(banner)

        self.view = make_view()
        self.view.connect("load-changed", self._on_load)
        self.view.connect("notify::title", lambda v, _p: self.wtitle.set_subtitle(v.get_title() or site.name))
        tv.set_content(self.view)
        self.progress = Gtk.ProgressBar()
        self.progress.add_css_class("osd")
        self.view.bind_property("estimated-load-progress", self.progress, "fraction")
        tv.add_bottom_bar(self.progress)
        self.set_content(tv)
        close_on_escape(self)
        self.view.load_uri(site.web_post_url(draft))

    def _on_load(self, view, event):
        self.progress.set_visible(event != WebKit.LoadEvent.FINISHED)
        if event != WebKit.LoadEvent.FINISHED:
            return
        view.evaluate_javascript("document.documentElement.outerHTML", -1, None, None, None,
                                 self._got_html, None)

    def _got_html(self, view, res, _data):
        try:
            html = view.evaluate_javascript_finish(res).to_string()
        except GLib.Error:
            html = ""
        uri = view.get_uri() or ""
        found = self.site.web_post_success(uri, html)
        if found and not self.done:
            self.done = True
            thread_id, post_id = found
            copy_cookies(view, uri)
            self.on_success(thread_id, post_id)
            GLib.timeout_add(400, lambda: (self.close(), False)[1])
            return
        fields = {k: v for k, v in self.site.web_form_fields(self.draft).items() if v}
        view.evaluate_javascript(FILL_JS % json.dumps(fields), -1, None, None, None, None, None)


class GatewayWindow(Adw.Window):
    """Shows a site's browser check (Cloudflare, POWBlock, disclaimer…) that
    could not be passed in the background, so the user can pass it. It takes
    the hidden view as it is, so the check does not start over. The
    clearance job (clearance.py) watches the page and closes the window."""

    def __init__(self, parent, view, site_name: str, on_close, on_done):
        super().__init__(transient_for=parent, modal=True, default_width=900, default_height=720,
                         title=_("Site Check"))
        self.view = view
        self._on_close = on_close
        tv = Adw.ToolbarView()
        header = Adw.HeaderBar()
        header.set_title_widget(Adw.WindowTitle(title=_("Site Check"), subtitle=site_name))
        ok = Gtk.Button(label=_("Done"), tooltip_text=_("Use the page as it is now"))
        ok.add_css_class("suggested-action")
        ok.connect("clicked", lambda *_: on_done())
        header.pack_end(ok)
        tv.add_top_bar(header)
        banner = Adw.Banner(revealed=True, title=_("Pass the site's check; when the normal page shows up, "
                                                   "this window closes by itself (or press Done)."))
        tv.add_top_bar(banner)
        self.tv = tv
        tv.set_content(view)
        self.set_content(tv)
        close_on_escape(self)
        self.connect("close-request", self._closing)

    def release(self):
        """Close and give the view back (it stays alive for later requests)."""
        self._on_close = None
        self.tv.set_content(None)
        self.close()

    def _closing(self, *_a):
        self.tv.set_content(None)
        if self._on_close is not None:
            cb, self._on_close = self._on_close, None
            cb()
        return False


class SignInWindow(Adw.Window):
    """The site's e-mail check (4chan's sys.4chan.org/signin, Chance's
    showAuthPageHelperPopup) in the app's browser. The site e-mails a link;
    opened in another browser it would verify only that browser, so the person
    copies it and presses Paste Link. On closing, the browser's cookies go to
    the app's own requests and on_close() runs."""

    def __init__(self, parent, site, url, on_close):
        super().__init__(transient_for=parent, modal=True, default_width=900, default_height=720,
                         title=_("Verify E-mail"))
        self.site = site
        self.start_url = url
        self._on_close = on_close
        tv = Adw.ToolbarView()
        header = Adw.HeaderBar()
        self.wtitle = Adw.WindowTitle(title=_("Verify E-mail"), subtitle=site.name)
        header.set_title_widget(self.wtitle)
        paste = Gtk.Button(label=_("Paste Link"),
                           tooltip_text=_("Open the link from the site's e-mail here"))
        paste.add_css_class("suggested-action")
        paste.connect("clicked", lambda *_: self._paste())
        header.pack_end(paste)
        tv.add_top_bar(header)
        banner = Adw.Banner(revealed=True, title=_(
            "Type your e-mail in the site's page. When its e-mail arrives, copy the link in it and press "
            "Paste Link: opening it in another browser does not verify Bright."))
        tv.add_top_bar(banner)
        self.toasts = Adw.ToastOverlay()
        self.view = make_view()
        self.view.connect("load-changed", self._on_load)
        self.view.connect("notify::title", lambda v, _p: self.wtitle.set_subtitle(v.get_title() or site.name))
        self.toasts.set_child(self.view)
        tv.set_content(self.toasts)
        self.progress = Gtk.ProgressBar()
        self.progress.add_css_class("osd")
        self.view.bind_property("estimated-load-progress", self.progress, "fraction")
        tv.add_bottom_bar(self.progress)
        self.set_content(tv)
        close_on_escape(self)
        self.connect("close-request", self._closing)
        self.view.load_uri(url)

    def _on_load(self, _view, event):
        self.progress.set_visible(event != WebKit.LoadEvent.FINISHED)

    def _paste(self):
        self.get_clipboard().read_text_async(None, self._pasted)

    def _pasted(self, clipboard, res):
        from ..posting import find_link
        try:
            text = clipboard.read_text_finish(res)
        except GLib.Error:
            text = None
        url = find_link(text or "")
        if url is None or not self.site.is_auth_link(url):
            self.toasts.add_toast(Adw.Toast(title=_("The copied text has no link to {site}").format(
                site=self.site.name)))
            return
        self.view.load_uri(url)

    def _closing(self, *_a):
        urls = list(self.site.auth_cookie_urls())
        view = self.view

        def next_url(_n=0):
            if urls:
                copy_cookies(view, urls.pop(0), next_url)
            elif self._on_close is not None:
                cb, self._on_close = self._on_close, None
                cb()
        next_url()
        return False
