# SPDX-License-Identifier: GPL-3.0-or-later
"""Keyboard shortcuts window (Ctrl+?)."""
from __future__ import annotations

from html import escape

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gtk  # noqa: E402

SECTIONS = [
    ("Geral", [
        ("<Control>comma", "Preferências"),
        ("<Control>question", "Atalhos de teclado"),
        ("<Control>q", "Sair"),
    ]),
    ("Abas e barra lateral", [
        ("<Control>t", "Nova aba"),
        ("<Control>w", "Fechar aba"),
        ("<Control>Page_Down", "Próxima aba"),
        ("<Control>Page_Up", "Aba anterior"),
        ("<Alt>1", "Boards"),
        ("<Alt>2", "Threads vigiadas"),
        ("<Alt>3", "Salvos"),
        ("<Alt>4", "Histórico"),
    ]),
    ("Catálogo", [
        ("<Control>f", "Buscar no catálogo"),
        ("<Control>r F5", "Recarregar"),
        ("<Control>n", "Nova thread"),
    ]),
    ("Thread", [
        ("<Control>e", "Responder"),
        ("<Control>Return", "Enviar o post"),
        ("Escape", "Fechar a caixa de resposta"),
        ("<Control>g", "Mídia da thread"),
        ("<Control>r", "Recarregar"),
        ("<Control>d", "Salvar a thread"),
    ]),
    ("Galeria", [
        ("Left Right", "Anterior / próxima"),
        ("Home End", "Primeira / última"),
        ("plus minus", "Mais / menos zoom"),
        ("1 0", "Tamanho real / ajustar"),
        ("r", "Girar"),
        ("t", "Miniaturas"),
        ("g", "Ir para o post"),
        ("m", "Som liga/desliga"),
        ("f F11", "Tela cheia"),
        ("<Control>s", "Salvar"),
        ("<Control>c", "Copiar imagem"),
        ("Escape", "Fechar"),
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
            '<property name="max-height">12</property>' + "".join(groups) + "</object></child></object></interface>")


def show(parent) -> Gtk.Window:
    builder = Gtk.Builder.new_from_string(build_xml(), -1)
    win = builder.get_object("win")
    win.set_transient_for(parent)
    win.present()
    return win
