# SPDX-License-Identifier: GPL-3.0-or-later
"""Keyboard shortcuts window (Ctrl+?)."""
from __future__ import annotations

from html import escape

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gtk  # noqa: E402

SECTIONS = [
    ("Geral", [
        ("<Control>comma", "Preferências"),
        ("<Control>question", "Atalhos de teclado"),
        ("<Control>l", "Abrir endereço"),
        ("F10", "Menu principal"),
        ("<Control>q", "Sair"),
    ]),
    ("Abas", [
        ("<Control>t", "Nova aba"),
        ("<Control>w", "Fechar aba"),
        ("<Control>Tab <Control>Page_Down", "Próxima aba"),
        ("<Shift><Control>Tab <Control>Page_Up", "Aba anterior"),
        ("<Control>Home <Control>End", "Primeira / última aba"),
        ("<Alt>1...<Alt>9", "Ir para a aba 1 a 9"),
    ]),
    ("Barra lateral", [
        ("F9", "Mostrar ou esconder"),
        ("<Control>1", "Boards"),
        ("<Control>2", "Threads vigiadas"),
        ("<Control>3", "Salvos"),
        ("<Control>4", "Histórico"),
    ]),
    ("Catálogo", [
        ("<Control>f", "Buscar no catálogo (ou só começar a digitar)"),
        ("<Control>r F5", "Recarregar"),
        ("<Control>n", "Nova thread"),
        ("<Shift>F10 Menu", "Menu do cartão"),
    ]),
    ("Texto", [
        ("<Control>plus", "Aumentar o texto"),
        ("<Control>minus", "Diminuir o texto"),
        ("<Control>0", "Tamanho normal do texto"),
    ]),
    ("Thread", [
        ("<Control>f", "Buscar na thread"),
        ("<Control>g", "Próximo resultado"),
        ("<Shift><Control>g", "Resultado anterior"),
        ("<Shift>F10 Menu", "Menu do post"),
        ("<Control>e", "Responder"),
        ("<Control>Return", "Enviar o post"),
        ("Escape", "Fechar a caixa de resposta"),
        ("<Shift><Control>m", "Mídia da thread"),
        ("<Control>r F5", "Recarregar"),
        ("<Control>d", "Salvar a thread"),
        ("<Alt>Left", "Voltar"),
    ]),
    ("Galeria", [
        ("Left Right", "Anterior / próxima"),
        ("Home End", "Primeira / última"),
        ("plus minus", "Mais / menos zoom"),
        ("1 0", "Tamanho real / ajustar"),
        ("r", "Girar"),
        ("t", "Faixa de miniaturas"),
        ("g", "Grade com toda a mídia"),
        ("m", "Som liga/desliga"),
        ("f F11", "Tela cheia"),
        ("<Control>s", "Salvar"),
        ("<Control>c", "Copiar imagem"),
        ("Escape <Control>w", "Fechar"),
    ]),
]


def build_xml() -> str:
    groups = []
    for title, items in SECTIONS:
        rows = "".join(
            f'<child><object class="GtkShortcutsShortcut"><property name="accelerator">{escape(acc)}</property>'
            f'<property name="title">{escape(label)}</property></object></child>' for acc, label in items)
        groups.append(f'<child><object class="GtkShortcutsGroup"><property name="title">{escape(title)}</property>'
                      f"{rows}</object></child>")
    return ('<interface><object class="GtkShortcutsWindow" id="win"><property name="modal">1</property>'
            '<child><object class="GtkShortcutsSection"><property name="section-name">main</property>'
            '<property name="max-height">16</property>' + "".join(groups) + "</object></child></object></interface>")


def _show_adw(parent) -> bool:
    """Libadwaita 1.8+ (GNOME 49): the new shortcuts dialog. GtkShortcutsWindow
    is deprecated since GTK 4.18."""
    if not (hasattr(Adw, "ShortcutsDialog") and hasattr(Adw, "ShortcutsItem")):
        return False
    dlg = Adw.ShortcutsDialog()
    for title, items in SECTIONS:
        sec = Adw.ShortcutsSection(title=title)
        for acc, label in items:
            sec.add(Adw.ShortcutsItem(title=label, accelerator=acc))
        dlg.add(sec)
    dlg.present(parent)
    return True


def show(parent):
    if _show_adw(parent):
        return None
    builder = Gtk.Builder.new_from_string(build_xml(), -1)
    win = builder.get_object("win")
    win.set_transient_for(parent)
    win.present()
    return win
