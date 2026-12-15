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

try:
    gi.require_version("WebKit", "6.0")
    from gi.repository import WebKit  # noqa: E402
except (ValueError, ImportError):  # WebKitGTK 6 not installed
    WebKit = None

_session = None


def available() -> bool:
    return WebKit is not None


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
    return _session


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
                         title="Postar pela página do site")
        self.site = site
        self.draft = draft
        self.on_success = on_success
        self.done = False

        tv = Adw.ToolbarView()
        header = Adw.HeaderBar()
        self.wtitle = Adw.WindowTitle(title="Postar pela página do site", subtitle=site.name)
        header.set_title_widget(self.wtitle)
        tv.add_top_bar(header)
        banner = Adw.Banner(revealed=True)
        msg = f"{reason}. Sua resposta já foi preenchida: resolva o captcha e envie pelo botão do site."
        if draft.files:
            msg += " Anexe o arquivo de novo no formulário do site."
        banner.set_title(msg)
        tv.add_top_bar(banner)

        self.view = WebKit.WebView(network_session=network_session())
        self.view.connect("load-changed", self._on_load)
        self.view.connect("notify::title", lambda v, _p: self.wtitle.set_subtitle(v.get_title() or site.name))
        tv.set_content(self.view)
        self.progress = Gtk.ProgressBar()
        self.progress.add_css_class("osd")
        self.view.bind_property("estimated-load-progress", self.progress, "fraction")
        tv.add_bottom_bar(self.progress)
        self.set_content(tv)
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
            self.on_success(thread_id, post_id)
            GLib.timeout_add(400, lambda: (self.close(), False)[1])
            return
        fields = {k: v for k, v in self.site.web_form_fields(self.draft).items() if v}
        view.evaluate_javascript(FILL_JS % json.dumps(fields), -1, None, None, None, None, None)
