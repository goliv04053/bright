# SPDX-License-Identifier: GPL-3.0-or-later
"""Preferences: which sites are configured (Chance keeps this on its web page;
here it lives in the app)."""
from __future__ import annotations

import re

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gtk  # noqa: E402

from .. import net  # noqa: E402
from ..sites import SITE_LIST_URL, TYPES, is_supported  # noqa: E402


def fetch_site_list() -> dict:
    data = net.get_json(SITE_LIST_URL, headers={"User-Agent": "Chance/1.2.9"})
    return data.get("data", data)


class PreferencesDialog(Adw.PreferencesDialog):
    def __init__(self, window):
        super().__init__(title="Preferências")
        self.window = window
        self.settings = window.settings

        page = Adw.PreferencesPage(title="Sites", icon_name="network-server-symbolic")
        self.add(page)
        self.mine = Adw.PreferencesGroup(title="Meus sites",
                                         description="Os sites que aparecem no seletor da barra lateral.")
        page.add(self.mine)
        self.mine_rows = []

        add = Adw.PreferencesGroup(title="Adicionar site")
        page.add(add)
        self.catalog_row = Adw.ExpanderRow(title="Sites conhecidos pelo Chance",
                                           subtitle="Lista oficial do Chance (precisa de internet)")
        self.catalog_row.connect("notify::expanded", self._maybe_fetch)
        add.add(self.catalog_row)
        self._fetched = False

        manual = Adw.ExpanderRow(title="Adicionar manualmente", subtitle="Para sites vichan/lainchan ou 4chan")
        self.m_type = Adw.ComboRow(title="Tipo", model=Gtk.StringList.new(sorted(TYPES)))
        self.m_name = Adw.EntryRow(title="Nome")
        self.m_url = Adw.EntryRow(title="Endereço (ex.: lainchan.org)")
        btn = Gtk.Button(label="Adicionar", valign=Gtk.Align.CENTER)
        btn.add_css_class("suggested-action")
        btn.connect("clicked", self._add_manual)
        self.m_url.add_suffix(btn)
        for r in (self.m_type, self.m_name, self.m_url):
            manual.add_row(r)
        add.add(manual)

        view = Adw.PreferencesPage(title="Exibição", icon_name="preferences-desktop-appearance-symbolic")
        self.add(view)
        g = Adw.PreferencesGroup(title="Conteúdo")
        view.add(g)
        nsfw = Adw.SwitchRow(title="Mostrar boards 18+", active=self.settings["show_nsfw_boards"])
        nsfw.connect("notify::active", self._on_nsfw)
        g.add(nsfw)

        self._fill_mine()

    def _fill_mine(self):
        for r in self.mine_rows:
            self.mine.remove(r)
        self.mine_rows = []
        for key in self.settings["site_order"]:
            data = self.settings["sites"][key]
            row = Adw.ActionRow(title=data.get("name", key),
                                subtitle=f"{data.get('type')} · {data.get('baseUrl', '')}".rstrip(" ·"))
            rm = Gtk.Button(icon_name="user-trash-symbolic", valign=Gtk.Align.CENTER, tooltip_text="Remover")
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
        self.add_toast(Adw.Toast(title=f"{data.get('name', key)} adicionado"))

    def _add_manual(self, *_):
        url = self.m_url.get_text().strip()
        url = re.sub(r"^https?://", "", url).rstrip("/")
        if not url:
            return
        host, _, path = url.partition("/")
        typ = self.m_type.get_selected_item().get_string()
        name = self.m_name.get_text().strip() or host
        data = {"type": typ, "name": name}
        if typ == "lainchan":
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
        spinner = Adw.ActionRow(title="Carregando…")
        row.add_row(spinner)

        def ok(sites):
            row.remove(spinner)
            n = 0
            for key, data in sorted(sites.items(), key=lambda kv: kv[1].get("name", kv[0]).lower()):
                if not is_supported(data):
                    continue
                r = Adw.ActionRow(title=data.get("name", key), subtitle=data.get("baseUrl", data.get("type")))
                b = Gtk.Button(icon_name="list-add-symbolic", valign=Gtk.Align.CENTER, tooltip_text="Adicionar")
                b.add_css_class("flat")
                b.connect("clicked", lambda _b, k=key, d=data: self._add(k, d))
                r.add_suffix(b)
                row.add_row(r)
                n += 1
            others = sum(1 for d in sites.values() if not is_supported(d))
            if others:
                row.add_row(Adw.ActionRow(title=f"Mais {others} sites de tipos que chegam nas próximas fases"))

        def fail(exc):
            self._fetched = False
            spinner.set_title("Não foi possível carregar a lista")
            spinner.set_subtitle(str(exc))

        net.submit(fetch_site_list, callback=ok, error=fail)

    def _on_nsfw(self, row, _p):
        self.settings["show_nsfw_boards"] = row.get_active()
        if self.window.boards:
            self.window._fill_boards()
