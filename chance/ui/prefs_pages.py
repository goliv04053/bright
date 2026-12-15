# SPDX-License-Identifier: GPL-3.0-or-later
"""Preferences pages added in phase 6: appearance, behaviour extras and data
(Chance's settings pages "Appearance", "Behaviour" and "Data")."""
from __future__ import annotations

from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk  # noqa: E402

from .. import net, themes  # noqa: E402
from ..settings import export_backup, import_backup  # noqa: E402

SCHEMES = [("default", "Seguir o sistema"), ("light", "Claro"), ("dark", "Escuro")]
THEME_KEYS = ["system"] + list(themes.THEMES) + ["custom"]
THEME_NAMES = (["Adwaita (padrão do GNOME)"] + [t.name for t in themes.THEMES.values()] + ["Personalizado"])
CARD_SIZES = [(150, "Pequenos"), (190, "Médios"), (240, "Grandes")]
THUMB_SIZES = [(90, "Pequenas"), (120, "Médias"), (170, "Grandes")]
HISTORY_DAYS = [(0, "Para sempre"), (7, "1 semana"), (30, "1 mês"), (90, "3 meses"), (365, "1 ano")]


def _rgba(hexcolor):
    c = Gdk.RGBA()
    c.parse(hexcolor)
    return c


def _hex(rgba):
    return "#%02x%02x%02x" % (round(rgba.red * 255), round(rgba.green * 255), round(rgba.blue * 255))


def _threads(n):
    return "1 thread" if n == 1 else f"{n} threads"


def _human(n):
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return str(n)


class _Combo(Adw.ComboRow):
    """ComboRow over (value, label) pairs bound to one settings key."""

    def __init__(self, dlg, key, choices, title, subtitle="", on_change=None):
        super().__init__(title=title, subtitle=subtitle,
                         model=Gtk.StringList.new([label for _v, label in choices]))
        self.values = [v for v, _l in choices]
        cur = dlg.settings.data.get(key)
        if cur in self.values:
            self.set_selected(self.values.index(cur))
        else:   # a value saved by hand: pick the nearest number, or the first
            try:
                self.set_selected(min(range(len(self.values)), key=lambda i: abs(self.values[i] - cur)))
            except TypeError:
                self.set_selected(0)

        def changed(row, _p):
            i = row.get_selected()
            if 0 <= i < len(self.values):
                dlg.settings[key] = self.values[i]
                if on_change:
                    on_change()
        self.connect("notify::selected", changed)


def _switch(dlg, key, title, subtitle="", on_change=None):
    row = Adw.SwitchRow(title=title, subtitle=subtitle, active=bool(dlg.settings.data.get(key)))

    def changed(r, _p):
        dlg.settings[key] = r.get_active()
        if on_change:
            on_change()
    row.connect("notify::active", changed)
    return row


def appearance_page(dlg) -> Adw.PreferencesPage:
    s = dlg.settings
    app = dlg.window.app
    page = Adw.PreferencesPage(title="Aparência", icon_name="applications-graphics-symbolic")

    def restyle():
        app.apply_theme()
        dlg.window.refilter_pages()

    g = Adw.PreferencesGroup(title="Tema", description="Os temas recolorem o app, como os temas do Chance.")
    page.add(g)
    theme_row = _Combo(dlg, "theme", list(zip(THEME_KEYS, THEME_NAMES)), "Tema de cores")
    g.add(theme_row)
    scheme_row = _Combo(dlg, "color_scheme", SCHEMES, "Claro ou escuro",
                        "Só para o tema Adwaita; os outros já têm o seu", on_change=restyle)
    g.add(scheme_row)

    custom = Adw.ExpanderRow(title="Tema personalizado", subtitle="Escolha as quatro cores, como no Chance")
    g.add(custom)
    ct = dict(s["custom_theme"])
    color_rows = {}
    for key, label in (("background", "Fundo"), ("bar", "Barras"), ("text", "Texto"), ("accent", "Destaque")):
        row = Adw.ActionRow(title=label)
        btn = Gtk.ColorDialogButton(dialog=Gtk.ColorDialog(with_alpha=False), valign=Gtk.Align.CENTER)
        btn.set_rgba(_rgba(ct.get(key, "#888888")))
        row.add_suffix(btn)
        custom.add_row(row)
        color_rows[key] = btn
    dark_row = Adw.SwitchRow(title="Tema escuro", subtitle="Usa os ícones e controles escuros do GNOME",
                             active=bool(ct.get("dark")))
    custom.add_row(dark_row)

    def save_custom(*_):
        new = {k: _hex(b.get_rgba()) for k, b in color_rows.items()}
        new["dark"] = dark_row.get_active()
        s["custom_theme"] = new
        if s["theme"] == "custom":
            restyle()
    for b in color_rows.values():
        b.connect("notify::rgba", save_custom)
    dark_row.connect("notify::active", save_custom)

    def theme_changed(*_):
        is_system = s["theme"] == "system"
        scheme_row.set_sensitive(is_system)
        custom.set_expanded(s["theme"] == "custom")
        restyle()
    theme_row.connect("notify::selected", theme_changed)
    scheme_row.set_sensitive(s["theme"] == "system")

    g2 = Adw.PreferencesGroup(title="Tamanhos")
    page.add(g2)
    scale = Adw.SpinRow.new_with_range(70, 160, 5)
    scale.set_title("Tamanho do texto dos posts (%)")
    scale.set_value(s["text_scale"])

    def scale_changed(r, _p):
        s["text_scale"] = int(r.get_value())
        app.apply_theme()
    scale.connect("notify::value", scale_changed)
    g2.add(scale)
    g2.add(_Combo(dlg, "thumb_size", THUMB_SIZES, "Miniaturas nos posts", on_change=dlg.window.refilter_pages))
    g2.add(_Combo(dlg, "card_width", CARD_SIZES, "Cartões do catálogo", "Vale para catálogos abertos depois"))

    g3 = Adw.PreferencesGroup(title="Posts")
    page.add(g3)
    refresh = dlg.window.refilter_pages
    g3.add(_switch(dlg, "absolute_time", "Mostrar data e hora", "Em vez de “há 5 min”", refresh))
    g3.add(_switch(dlg, "show_ids", "Mostrar IDs dos autores", on_change=refresh))
    g3.add(_switch(dlg, "show_flags", "Mostrar bandeiras", on_change=refresh))
    g3.add(_switch(dlg, "hide_default_names", "Esconder o nome padrão",
                   "Não mostra “Anonymous” e parecidos; nomes e tripcodes continuam", refresh))
    g3.add(_switch(dlg, "hide_spoilers", "Esconder imagens com spoiler", "Ficam borradas até abrir", refresh))
    return page


def behaviour_groups(dlg, page: Adw.PreferencesPage) -> None:
    s = dlg.settings
    g = Adw.PreferencesGroup(title="Mídia")
    page.add(g)
    g.add(_switch(dlg, "gallery_muted", "Começar vídeos sem som"))
    g.add(_switch(dlg, "video_loop", "Repetir vídeos"))
    row = Adw.ActionRow(title="Pasta para salvar", subtitle=s["download_dir"] or "Perguntar sempre")
    pick = Gtk.Button(icon_name="folder-open-symbolic", valign=Gtk.Align.CENTER, tooltip_text="Escolher pasta")
    pick.add_css_class("flat")
    clear = Gtk.Button(icon_name="edit-clear-symbolic", valign=Gtk.Align.CENTER, tooltip_text="Perguntar sempre",
                       visible=bool(s["download_dir"]))
    clear.add_css_class("flat")
    row.add_suffix(pick)
    row.add_suffix(clear)
    g.add(row)

    def set_dir(path):
        s["download_dir"] = path
        row.set_subtitle(path or "Perguntar sempre")
        clear.set_visible(bool(path))

    def choose(*_):
        fd = Gtk.FileDialog(title="Pasta para salvar imagens e vídeos")

        def done(d, res):
            try:
                f = d.select_folder_finish(res)
            except GLib.Error:
                return
            set_dir(f.get_path())
        fd.select_folder(dlg.window, None, done)
    pick.connect("clicked", choose)
    clear.connect("clicked", lambda *_: set_dir(""))

    g2 = Adw.PreferencesGroup(title="Postar")
    page.add(g2)
    name = Adw.EntryRow(title="Nome padrão nos posts", text=s["post_name"], show_apply_button=True)
    name.connect("apply", lambda r: s.__setitem__("post_name", r.get_text().strip()))
    g2.add(name)
    g2.add(_switch(dlg, "watch_on_post", "Vigiar as threads em que eu postar"))


def data_page(dlg) -> Adw.PreferencesPage:
    s = dlg.settings
    w = dlg.window
    page = Adw.PreferencesPage(title="Dados", icon_name="drive-harddisk-symbolic")

    g = Adw.PreferencesGroup(title="Cache de imagens e vídeos")
    page.add(g)
    cache = Adw.ActionRow(title="Espaço usado", subtitle="Calculando…")
    btn = Gtk.Button(label="Limpar", valign=Gtk.Align.CENTER)
    btn.add_css_class("destructive-action")
    cache.add_suffix(btn)
    g.add(cache)

    def show_size(n):
        cache.set_subtitle(_human(n))
    net.submit(net.media_cache_size, callback=show_size, error=lambda e: cache.set_subtitle("?"))

    def cleared(_r):
        show_size(0)
        dlg.add_toast(Adw.Toast(title="Cache limpo"))
    btn.connect("clicked", lambda *_: net.submit(net.clear_media_cache, callback=cleared,
                                                    error=lambda e: dlg.add_toast(Adw.Toast(title=str(e)))))

    g2 = Adw.PreferencesGroup(title="Histórico")
    page.add(g2)

    def prune():
        n = w.storage.prune_history(s["history_days"])
        if n:
            dlg.add_toast(Adw.Toast(title=f"{n} threads antigas saíram do histórico"))
    g2.add(_Combo(dlg, "history_days", HISTORY_DAYS, "Guardar histórico por",
                  "Threads salvas e vigiadas ficam sempre", on_change=prune))
    hist = Adw.ActionRow(title="Apagar todo o histórico", subtitle=_threads(w.storage.history_count()))
    hbtn = Gtk.Button(label="Apagar", valign=Gtk.Align.CENTER)
    hbtn.add_css_class("destructive-action")
    hist.add_suffix(hbtn)
    g2.add(hist)

    def ask_clear(*_):
        a = Adw.AlertDialog(heading="Apagar o histórico?",
                            body="As threads somem da lista Histórico. Salvas e vigiadas continuam.")
        a.add_response("cancel", "Cancelar")
        a.add_response("clear", "Apagar")
        a.set_response_appearance("clear", Adw.ResponseAppearance.DESTRUCTIVE)

        def resp(_a, r):
            if r == "clear":
                w.storage.clear_history()
                hist.set_subtitle(_threads(0))
        a.connect("response", resp)
        a.present(dlg)
    hbtn.connect("clicked", ask_clear)

    g3 = Adw.PreferencesGroup(title="Backup das configurações",
                              description="Sites, boards favoritos, filtros e preferências num arquivo JSON. "
                                          "Não leva histórico, cookies nem senhas.")
    page.add(g3)
    exp = Adw.ActionRow(title="Exportar", activatable=True)
    exp.add_suffix(Gtk.Image(icon_name="document-save-symbolic"))
    imp = Adw.ActionRow(title="Importar", activatable=True)
    imp.add_suffix(Gtk.Image(icon_name="document-open-symbolic"))
    g3.add(exp)
    g3.add(imp)

    def json_filter():
        f = Gtk.FileFilter(name="Backup do Chance (JSON)")
        f.add_pattern("*.json")
        store = Gio.ListStore.new(Gtk.FileFilter)
        store.append(f)
        return store

    def do_export(*_):
        fd = Gtk.FileDialog(title="Exportar configurações", initial_name="chance-backup.json",
                            filters=json_filter())

        def done(d, res):
            try:
                f = d.save_finish(res)
            except GLib.Error:
                return
            Path(f.get_path()).write_text(export_backup(s), encoding="utf-8")
            dlg.add_toast(Adw.Toast(title="Configurações exportadas"))
        fd.save(w, None, done)

    def do_import(*_):
        fd = Gtk.FileDialog(title="Importar configurações", filters=json_filter())

        def done(d, res):
            try:
                f = d.open_finish(res)
            except GLib.Error:
                return
            try:
                n = import_backup(s, Path(f.get_path()).read_text(encoding="utf-8"))
            except (OSError, ValueError) as e:
                dlg.add_toast(Adw.Toast(title=f"Não deu para importar: {e}"))
                return
            w.app.apply_theme()
            w.reload_sites()
            w.refilter_pages()
            dlg.add_toast(Adw.Toast(title=f"{n} configurações importadas"))
        fd.open(w, None, done)
    exp.connect("activated", do_export)
    imp.connect("activated", do_import)

    g4 = Adw.PreferencesGroup(title="Onde ficam os arquivos")
    page.add(g4)
    from ..settings import config_dir
    from ..storage import data_dir
    for title, path in (("Configurações", config_dir()), ("Histórico, salvos e rascunhos", data_dir()),
                        ("Cache", net.cache_dir())):
        r = Adw.ActionRow(title=title, subtitle=str(path), subtitle_selectable=True)
        o = Gtk.Button(icon_name="folder-open-symbolic", valign=Gtk.Align.CENTER, tooltip_text="Abrir pasta")
        o.add_css_class("flat")
        o.connect("clicked", lambda _b, p=path: Gtk.FileLauncher.new(Gio.File.new_for_path(str(p)))
                  .launch(w, None, None, None))
        r.add_suffix(o)
        g4.add(r)
    return page
