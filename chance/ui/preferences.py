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

        # --- behaviour --------------------------------------------------
        g2 = Adw.PreferencesGroup(title="Threads")
        view.add(g2)
        auto = Adw.SpinRow.new_with_range(0, 600, 10)
        auto.set_title("Atualizar a thread aberta a cada (segundos)")
        auto.set_subtitle("0 desliga")
        auto.set_value(self.settings["thread_autoupdate_seconds"])
        auto.connect("notify::value", lambda r, _p: self.settings.__setitem__(
            "thread_autoupdate_seconds", int(r.get_value())))
        g2.add(auto)
        g3 = Adw.PreferencesGroup(title="Vigia de threads")
        view.add(g3)
        interval = Adw.SpinRow.new_with_range(1, 120, 1)
        interval.set_title("Verificar threads vigiadas a cada (minutos)")
        interval.set_value(self.settings["watch_interval_minutes"])
        interval.connect("notify::value", self._on_interval)
        g3.add(interval)
        notif = Adw.SwitchRow(title="Mostrar notificação quando houver posts novos",
                              active=self.settings["watch_notifications"])
        notif.connect("notify::active", lambda r, _p: self.settings.__setitem__("watch_notifications",
                                                                                 r.get_active()))
        g3.add(notif)

        # --- filters ----------------------------------------------------
        fpage = Adw.PreferencesPage(title="Filtros", icon_name="view-conceal-symbolic")
        self.add(fpage)
        fg = Adw.PreferencesGroup(
            title="Filtros",
            description="Uma regra por linha, no formato do Chance e do 4chan X: "
                        "<tt>nome/regex/flags;opções</tt>. Sem opções, o que casar fica escondido.")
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
        apply_btn = Gtk.Button(label="Aplicar filtros", halign=Gtk.Align.END, margin_top=6)
        apply_btn.add_css_class("suggested-action")
        apply_btn.add_css_class("pill")
        apply_btn.connect("clicked", self._apply_filters)
        fg.add(apply_btn)
        self._show_filter_status()
        help_g = Adw.PreferencesGroup(title="Exemplos")
        fpage.add(help_g)
        for code, desc in (
            ("/spoiler/i", "esconde posts e threads com “spoiler” (sem diferenciar maiúsculas)"),
            ("Linux/\\blinux\\b/i;highlight", "destaca em vez de esconder"),
            ("/gato/i;boards:g,v;top", "põe no topo do catálogo de /g/ e /v/ as threads com “gato”"),
            ("/^$/;type:text;file:only", "posts só com imagem e sem texto"),
            ("/.*/;minReplyCount:300;thread", "threads com 300 respostas ou mais"),
            ("Nome/^Fulano$/;type:name;hideReplies", "esconde o Fulano e as respostas a ele"),
            ("#/desligado/", "linha começando com # fica desligada"),
        ):
            row = Adw.ActionRow(title=GLib.markup_escape_text(code), subtitle=desc)
            row.add_css_class("monospace")
            row.set_title_selectable(True)
            help_g.add(row)
        opts = Adw.ActionRow(
            title="Opções",
            subtitle="highlight[:cor], top, show, collapse, hideThumbnails, hideReplies, type:campos "
                     "(subject, name, filename, text, posterID, trip, md5, flag, capcode, email, postID, "
                     "dimensions), boards:a,b ou site/board, exclude:, site:, file:only|no, thread, reply, "
                     "minReplyCount:n, maxReplyCount:n, minReplied:n, repliesToOP:only|no")
        opts.set_subtitle_selectable(True)
        help_g.add(opts)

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
        # --- behaviour --------------------------------------------------
        g2 = Adw.PreferencesGroup(title="Threads")
        view.add(g2)
        auto = Adw.SpinRow.new_with_range(0, 600, 10)
        auto.set_title("Atualizar a thread aberta a cada (segundos)")
        auto.set_subtitle("0 desliga")
        auto.set_value(self.settings["thread_autoupdate_seconds"])
        auto.connect("notify::value", lambda r, _p: self.settings.__setitem__(
            "thread_autoupdate_seconds", int(r.get_value())))
        g2.add(auto)
        g3 = Adw.PreferencesGroup(title="Vigia de threads")
        view.add(g3)
        interval = Adw.SpinRow.new_with_range(1, 120, 1)
        interval.set_title("Verificar threads vigiadas a cada (minutos)")
        interval.set_value(self.settings["watch_interval_minutes"])
        interval.connect("notify::value", self._on_interval)
        g3.add(interval)
        notif = Adw.SwitchRow(title="Mostrar notificação quando houver posts novos",
                              active=self.settings["watch_notifications"])
        notif.connect("notify::active", lambda r, _p: self.settings.__setitem__("watch_notifications",
                                                                                 r.get_active()))
        g3.add(notif)

        # --- filters ----------------------------------------------------
        fpage = Adw.PreferencesPage(title="Filtros", icon_name="view-conceal-symbolic")
        self.add(fpage)
        fg = Adw.PreferencesGroup(
            title="Filtros",
            description="Uma regra por linha, no formato do Chance e do 4chan X: "
                        "<tt>nome/regex/flags;opções</tt>. Sem opções, o que casar fica escondido.")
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
        apply_btn = Gtk.Button(label="Aplicar filtros", halign=Gtk.Align.END, margin_top=6)
        apply_btn.add_css_class("suggested-action")
        apply_btn.add_css_class("pill")
        apply_btn.connect("clicked", self._apply_filters)
        fg.add(apply_btn)
        self._show_filter_status()
        help_g = Adw.PreferencesGroup(title="Exemplos")
        fpage.add(help_g)
        for code, desc in (
            ("/spoiler/i", "esconde posts e threads com “spoiler” (sem diferenciar maiúsculas)"),
            ("Linux/\\blinux\\b/i;highlight", "destaca em vez de esconder"),
            ("/gato/i;boards:g,v;top", "põe no topo do catálogo de /g/ e /v/ as threads com “gato”"),
            ("/^$/;type:text;file:only", "posts só com imagem e sem texto"),
            ("/.*/;minReplyCount:300;thread", "threads com 300 respostas ou mais"),
            ("Nome/^Fulano$/;type:name;hideReplies", "esconde o Fulano e as respostas a ele"),
            ("#/desligado/", "linha começando com # fica desligada"),
        ):
            row = Adw.ActionRow(title=GLib.markup_escape_text(code), subtitle=desc)
            row.add_css_class("monospace")
            row.set_title_selectable(True)
            help_g.add(row)
        opts = Adw.ActionRow(
            title="Opções",
            subtitle="highlight[:cor], top, show, collapse, hideThumbnails, hideReplies, type:campos "
                     "(subject, name, filename, text, posterID, trip, md5, flag, capcode, email, postID, "
                     "dimensions), boards:a,b ou site/board, exclude:, site:, file:only|no, thread, reply, "
                     "minReplyCount:n, maxReplyCount:n, minReplied:n, repliesToOP:only|no")
        opts.set_subtitle_selectable(True)
        help_g.add(opts)

        self._fill_mine()
        self.window.reload_sites()

    def _add(self, key, data):
        base = key
        i = 2
        while key in self.settings["sites"]:
            key = f"{base}-{i}"
            i += 1
        self.settings.add_site(key, data)
        # --- behaviour --------------------------------------------------
        g2 = Adw.PreferencesGroup(title="Threads")
        view.add(g2)
        auto = Adw.SpinRow.new_with_range(0, 600, 10)
        auto.set_title("Atualizar a thread aberta a cada (segundos)")
        auto.set_subtitle("0 desliga")
        auto.set_value(self.settings["thread_autoupdate_seconds"])
        auto.connect("notify::value", lambda r, _p: self.settings.__setitem__(
            "thread_autoupdate_seconds", int(r.get_value())))
        g2.add(auto)
        g3 = Adw.PreferencesGroup(title="Vigia de threads")
        view.add(g3)
        interval = Adw.SpinRow.new_with_range(1, 120, 1)
        interval.set_title("Verificar threads vigiadas a cada (minutos)")
        interval.set_value(self.settings["watch_interval_minutes"])
        interval.connect("notify::value", self._on_interval)
        g3.add(interval)
        notif = Adw.SwitchRow(title="Mostrar notificação quando houver posts novos",
                              active=self.settings["watch_notifications"])
        notif.connect("notify::active", lambda r, _p: self.settings.__setitem__("watch_notifications",
                                                                                 r.get_active()))
        g3.add(notif)

        # --- filters ----------------------------------------------------
        fpage = Adw.PreferencesPage(title="Filtros", icon_name="view-conceal-symbolic")
        self.add(fpage)
        fg = Adw.PreferencesGroup(
            title="Filtros",
            description="Uma regra por linha, no formato do Chance e do 4chan X: "
                        "<tt>nome/regex/flags;opções</tt>. Sem opções, o que casar fica escondido.")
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
        apply_btn = Gtk.Button(label="Aplicar filtros", halign=Gtk.Align.END, margin_top=6)
        apply_btn.add_css_class("suggested-action")
        apply_btn.add_css_class("pill")
        apply_btn.connect("clicked", self._apply_filters)
        fg.add(apply_btn)
        self._show_filter_status()
        help_g = Adw.PreferencesGroup(title="Exemplos")
        fpage.add(help_g)
        for code, desc in (
            ("/spoiler/i", "esconde posts e threads com “spoiler” (sem diferenciar maiúsculas)"),
            ("Linux/\\blinux\\b/i;highlight", "destaca em vez de esconder"),
            ("/gato/i;boards:g,v;top", "põe no topo do catálogo de /g/ e /v/ as threads com “gato”"),
            ("/^$/;type:text;file:only", "posts só com imagem e sem texto"),
            ("/.*/;minReplyCount:300;thread", "threads com 300 respostas ou mais"),
            ("Nome/^Fulano$/;type:name;hideReplies", "esconde o Fulano e as respostas a ele"),
            ("#/desligado/", "linha começando com # fica desligada"),
        ):
            row = Adw.ActionRow(title=GLib.markup_escape_text(code), subtitle=desc)
            row.add_css_class("monospace")
            row.set_title_selectable(True)
            help_g.add(row)
        opts = Adw.ActionRow(
            title="Opções",
            subtitle="highlight[:cor], top, show, collapse, hideThumbnails, hideReplies, type:campos "
                     "(subject, name, filename, text, posterID, trip, md5, flag, capcode, email, postID, "
                     "dimensions), boards:a,b ou site/board, exclude:, site:, file:only|no, thread, reply, "
                     "minReplyCount:n, maxReplyCount:n, minReplied:n, repliesToOP:only|no")
        opts.set_subtitle_selectable(True)
        help_g.add(opts)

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
            self.filter_status.set_label(f"{n} filtro{'s' if n != 1 else ''} ativo{'s' if n != 1 else ''}.")

    def _apply_filters(self, *_):
        buf = self.filter_view.get_buffer()
        self.settings["filters"] = buf.get_text(buf.get_start_iter(), buf.get_end_iter(), False)
        self.window.refilter_pages()
        self._show_filter_status()
        if not self.window.filter_errors:
            self.add_toast(Adw.Toast(title="Filtros aplicados"))

    def _on_nsfw(self, row, _p):
        self.settings["show_nsfw_boards"] = row.get_active()
        if self.window.boards:
            self.window._fill_boards()
