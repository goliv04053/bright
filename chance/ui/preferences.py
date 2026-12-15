# SPDX-License-Identifier: GPL-3.0-or-later
"""Preferences: which sites are configured (Chance keeps this on its web page;
here it lives in the app)."""
from __future__ import annotations

import re

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, GLib, Gtk  # noqa: E402

from .. import net  # noqa: E402
from ..sites import SITE_LIST_URL, TYPES, is_supported  # noqa: E402
from ..i18n import _, ngettext  # noqa: E402


def fetch_site_list() -> dict:
    data = net.get_json(SITE_LIST_URL, headers={"User-Agent": "Chance/1.2.9"})
    return data.get("data", data)


class PreferencesDialog(Adw.PreferencesDialog):
    def __init__(self, window):
        super().__init__(title=_("Preferences"))
        self.set_search_enabled(True)
        self.window = window
        self.settings = window.settings

        page = Adw.PreferencesPage(title=_("Sites"), icon_name="network-server-symbolic")
        self.add(page)
        self.mine = Adw.PreferencesGroup(title=_("My sites"),
                                         description=_("The sites shown in the sidebar's site switcher"))
        page.add(self.mine)
        self.mine_rows = []

        add = Adw.PreferencesGroup(title=_("Add a site"))
        page.add(add)
        self.catalog_row = Adw.ExpanderRow(title=_("Sites known to Chance"),
                                           subtitle=_("Chance's official list (needs internet)"))
        self.catalog_row.connect("notify::expanded", self._maybe_fetch)
        add.add(self.catalog_row)
        self._fetched = False

        manual = Adw.ExpanderRow(title=_("Add manually"), subtitle=_("For vichan/lainchan or 4chan sites"))
        self.m_type = Adw.ComboRow(title=_("Type"), model=Gtk.StringList.new(sorted(TYPES)))
        self.m_name = Adw.EntryRow(title=_("Name"))
        self.m_url = Adw.EntryRow(title=_("Address (e.g. lainchan.org)"))
        btn = Gtk.Button(label=_("Add"), valign=Gtk.Align.CENTER)
        btn.add_css_class("suggested-action")
        btn.connect("clicked", self._add_manual)
        self.m_url.add_suffix(btn)
        for r in (self.m_type, self.m_name, self.m_url):
            manual.add_row(r)
        add.add(manual)

        from .prefs_pages import appearance_page, behaviour_groups, data_page
        self.add(appearance_page(self))
        view = Adw.PreferencesPage(title=_("Behavior"), icon_name="preferences-system-symbolic")
        self.add(view)
        g = Adw.PreferencesGroup(title=_("Content"))
        view.add(g)
        nsfw = Adw.SwitchRow(title=_("Show 18+ boards"), active=self.settings["show_nsfw_boards"])
        nsfw.connect("notify::active", self._on_nsfw)
        g.add(nsfw)

        # --- behaviour --------------------------------------------------
        g2 = Adw.PreferencesGroup(title=_("Threads"))
        view.add(g2)
        auto = Adw.SpinRow.new_with_range(0, 600, 10)
        auto.set_title(_("Refresh the open thread every (seconds)"))
        auto.set_subtitle("0 desliga")
        auto.set_value(self.settings["thread_autoupdate_seconds"])
        auto.connect("notify::value", lambda r, _p: self.settings.__setitem__(
            "thread_autoupdate_seconds", int(r.get_value())))
        g2.add(auto)
        g3 = Adw.PreferencesGroup(title=_("Thread watcher"))
        view.add(g3)
        interval = Adw.SpinRow.new_with_range(1, 120, 1)
        interval.set_title(_("Check watched threads every (minutes)"))
        interval.set_value(self.settings["watch_interval_minutes"])
        interval.connect("notify::value", self._on_interval)
        g3.add(interval)
        notif = Adw.SwitchRow(title=_("Show a notification when there are new posts"),
                              active=self.settings["watch_notifications"])
        notif.connect("notify::active", lambda r, _p: self.settings.__setitem__("watch_notifications",
                                                                                 r.get_active()))
        g3.add(notif)
        behaviour_groups(self, view)

        # --- filters ----------------------------------------------------
        fpage = Adw.PreferencesPage(title=_("Filters"), icon_name="view-conceal-symbolic")
        self.add(fpage)
        fg = Adw.PreferencesGroup(
            title=_("Filters"),
            description=_("One rule per line, in Chance and 4chan X format: "
                          "<tt>name/regex/flags;options</tt>. Without options, whatever matches is hidden."))
        fpage.add(fg)
        self.filter_view = Gtk.TextView(monospace=True, wrap_mode=Gtk.WrapMode.WORD_CHAR, top_margin=8,
                                        bottom_margin=8, left_margin=8, right_margin=8)
        self.filter_view.get_buffer().set_text(self.settings["filters"])
        self.filter_view.add_css_class("card")
        fsw = Gtk.ScrolledWindow(min_content_height=220, hscrollbar_policy=Gtk.PolicyType.NEVER)
        fsw.set_child(self.filter_view)
        fsw.add_css_class("card")
        fg.add(fsw)
        self.filter_status = Gtk.Label(xalign=0, wrap=True, margin_top=6)
        self.filter_status.add_css_class("caption")
        fg.add(self.filter_status)
        apply_btn = Gtk.Button(label=_("Apply Filters"), halign=Gtk.Align.END, margin_top=6)
        apply_btn.add_css_class("suggested-action")
        apply_btn.add_css_class("pill")
        apply_btn.connect("clicked", self._apply_filters)
        fg.add(apply_btn)
        self._show_filter_status()
        help_g = Adw.PreferencesGroup(title=_("Examples"))
        fpage.add(help_g)
        for code, desc in (
            ("/spoiler/i", _("hides posts and threads with “spoiler” (any case)")),
            ("Linux/\\blinux\\b/i;highlight", _("highlights instead of hiding")),
            (_("/cat/i;boards:g,v;top"), _("puts threads with “cat” at the top of the /g/ and /v/ catalogs")),
            ("/^$/;type:text;file:only", _("posts with only an image and no text")),
            ("/.*/;minReplyCount:300;thread", _("threads with 300 replies or more")),
            (_("Name/^John$/;type:name;hideReplies"), _("hides John and the replies to him")),
            (_("#/off/"), _("a line starting with # is turned off")),
        ):
            row = Adw.ActionRow(title=GLib.markup_escape_text(code), subtitle=desc)
            row.add_css_class("monospace")
            row.set_title_selectable(True)
            help_g.add(row)
        opts = Adw.ActionRow(
            title=_("Options"),
            subtitle=_("highlight[:color], top, show, collapse, hideThumbnails, hideReplies, type:fields "
                       "(subject, name, filename, text, posterID, trip, md5, flag, capcode, email, postID, "
                       "dimensions), boards:a,b or site/board, exclude:, site:, file:only|no, thread, reply, "
                       "minReplyCount:n, maxReplyCount:n, minReplied:n, repliesToOP:only|no"))
        opts.set_subtitle_selectable(True)
        help_g.add(opts)

        self.add(data_page(self))
        self._fill_mine()

    def _fill_mine(self):
        for r in self.mine_rows:
            self.mine.remove(r)
        self.mine_rows = []
        for key in self.settings["site_order"]:
            data = self.settings["sites"][key]
            row = Adw.ActionRow(title=data.get("name", key),
                                subtitle=f"{data.get('type')} · {data.get('baseUrl', '')}".rstrip(" ·"))
            rm = Gtk.Button(icon_name="user-trash-symbolic", valign=Gtk.Align.CENTER, tooltip_text=_("Remove"))
            rm.add_css_class("flat")
            rm.set_sensitive(len(self.settings["site_order"]) > 1)
            rm.connect("clicked", lambda _b, k=key: self._remove(k))
            row.add_suffix(rm)
            self.mine.add(row)
            self.mine_rows.append(row)

    def _remove(self, key):
        self.settings.remove_site(key)
        self._fill_mine()
        self.window.reload_sites()

    def _add(self, key, data):
        base = key
        i = 2
        while key in self.settings["sites"]:
            key = f"{base}-{i}"
            i += 1
        self.settings.add_site(key, data)
        self._fill_mine()
        self.window.reload_sites()
        self.add_toast(Adw.Toast(title=_("{site} added").format(site=data.get('name', key))))

    def _add_manual(self, *_):
        url = self.m_url.get_text().strip()
        url = re.sub(r"^https?://", "", url).rstrip("/")
        if not url:
            return
        host, _, path = url.partition("/")
        typ = self.m_type.get_selected_item().get_string()
        name = self.m_name.get_text().strip() or host
        data = {"type": typ, "name": name}
        data["baseUrl"] = host
        if path:
            data["basePath"] = "/" + path
        self._add(re.sub(r"\W+", "", name.lower()) or "site", data)
        self.m_url.set_text("")
        self.m_name.set_text("")

    def _maybe_fetch(self, row, _p):
        if not row.get_expanded() or self._fetched:
            return
        self._fetched = True
        spinner = Adw.ActionRow(title=_("Loading…"))
        row.add_row(spinner)

        def ok(sites):
            row.remove(spinner)
            n = 0
            for key, data in sorted(sites.items(), key=lambda kv: kv[1].get("name", kv[0]).lower()):
                if not is_supported(data):
                    continue
                r = Adw.ActionRow(title=data.get("name", key), subtitle=data.get("baseUrl", data.get("type")))
                b = Gtk.Button(icon_name="list-add-symbolic", valign=Gtk.Align.CENTER, tooltip_text=_("Add"))
                b.add_css_class("flat")
                b.connect("clicked", lambda _b, k=key, d=data: self._add(k, d))
                r.add_suffix(b)
                row.add_row(r)
                n += 1
            others = sum(1 for d in sites.values() if not is_supported(d))
            if others:
                row.add_row(Adw.ActionRow(title=ngettext("{n} more site of a type this port can't open yet", "{n} more sites of types this port can't open yet", others).format(n=others)))

        def fail(exc):
            self._fetched = False
            spinner.set_title(_("Could not load the list"))
            from ..errors import describe
            spinner.set_subtitle(describe(exc))

        net.submit(fetch_site_list, callback=ok, error=fail)

    def _on_interval(self, row, _p):
        self.settings["watch_interval_minutes"] = int(row.get_value())
        self.window.app.watcher.start()

    def _show_filter_status(self):
        w = self.window
        if w.filter_errors:
            self.filter_status.set_markup("<span foreground='#e01b24'>"
                                          + GLib.markup_escape_text("\n".join(w.filter_errors)) + "</span>")
        else:
            n = len(w.filters)
            self.filter_status.set_label(ngettext("{n} active filter", "{n} active filters", n).format(n=n))

    def _apply_filters(self, *_a):
        buf = self.filter_view.get_buffer()
        self.settings["filters"] = buf.get_text(buf.get_start_iter(), buf.get_end_iter(), False)
        self.window.refilter_pages()
        self._show_filter_status()
        if not self.window.filter_errors:
            self.add_toast(Adw.Toast(title=_("Filters applied")))

    def _on_nsfw(self, row, _p):
        self.settings["show_nsfw_boards"] = row.get_active()
        if self.window.boards:
            self.window._fill_boards()
