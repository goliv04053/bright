# Como contribuir

Este guia é para quem vai mexer no código: rodar, testar, gerar o AppImage e mandar mudanças.
Para traduzir a interface, veja [TRANSLATING.md](TRANSLATING.md).

## Preparar

No Fedora:

```sh
sudo dnf install python3-gobject gtk4 libadwaita gstreamer1-plugins-good webkitgtk6.0 \
    python3-pyflakes xorg-x11-server-Xvfb squashfs-tools
git clone https://github.com/goliv04053/chance-gtk
cd chance-gtk
./chance-dev
```

O app precisa de Python 3.10 ou mais novo, GTK 4 e Libadwaita 1.5 ou mais nova. Recursos de versões
mais novas (por exemplo `Adw.Spinner` e `Adw.ShortcutsDialog`) são usados só quando existem, com
`hasattr`, para o app continuar rodando na 1.5.

## Como o código está organizado

| Pasta ou arquivo | O que tem |
|---|---|
| `chance/app.py` | o `Adw.Application`: ações, atalhos globais, tema, janela Sobre |
| `chance/ui/` | as telas: `window.py` (barra lateral e abas), `catalog.py`, `thread.py`, `post.py`, `viewer.py` (galeria), `composer.py` (caixa de resposta), `preferences.py` e `prefs_pages.py`, `lists.py` (Vigiadas, Salvos, Histórico), `search.py` (busca nos arquivos), `webpost.py` (página do site no WebKitGTK) |
| `chance/sites/` | um motor por tipo de site, todos com a interface de `base.py`; `archives.py` são os arquivos |
| `chance/models.py` | dados comuns a todos os sites (Board, Thread, Post, Attachment) |
| `chance/net.py` | HTTP em segundo plano, cache de mídia, cookies e verificação do site |
| `chance/storage.py` | banco SQLite em `~/.local/share/chance-gtk` (histórico, salvos, vigiadas, rascunhos) |
| `chance/settings.py` | configurações em `~/.config/chance-gtk/settings.json` |
| `chance/i18n.py`, `chance/locale/` | traduções (ver TRANSLATING.md) |
| `packaging/`, `build-appimage.sh` | `.desktop`, metainfo, AppRun e o AppImage |
| `tests/` | testes de unidade (`test_*.py`) e roteiros com capturas de tela (`drive*.py`) |

Cada motor de site e cada tela diz no começo do arquivo qual arquivo do Chance original ele segue
(por exemplo `lib/sites/lainchan.dart`). Ao corrigir o comportamento de um site, confira primeiro
o que o Chance faz.

## Testar

Testes de unidade (rápidos, sem rede):

```sh
python3 -m unittest discover -s tests
python3 -m pyflakes chance tools tests
```

Abrir o app com dados de exemplo, sem internet:

```sh
python3 tests/make_fixtures.py /tmp/fx
python3 tests/make_more_fixtures.py /tmp/fx
CHANCE_FIXTURES=/tmp/fx ./chance-dev
```

Os roteiros `tests/drive*.py` abrem o app numa tela virtual, clicam pelas telas, conferem o
resultado e salvam capturas. Os textos que eles conferem estão em português, então rode com
`CHANCE_LANG=pt_BR` (o `drive11.py` é o dos idiomas e roda em qualquer um):

```sh
cd tests
CHANCE_LANG=pt_BR CHANCE_FIXTURES=/tmp/fx XDG_CONFIG_HOME=/tmp/t/c XDG_DATA_HOME=/tmp/t/d \
    XDG_CACHE_HOME=/tmp/t/k xvfb-run -a -s '-screen 0 1400x900x24' python3 drive9.py /tmp/capturas
```

Cada roteiro termina com `ERRORS []` quando tudo passou.

## Textos da interface

- Todo texto que aparece na tela passa por `_()`, `ngettext()` ou `C_()`, em inglês, com campos
  nomeados: `_("Saved to {path}").format(path=p)`. Detalhes em TRANSLATING.md.
- Depois de mudar textos, rode `python3 tools/i18n.py update` e traduza os novos em
  `chance/locale/pt_BR.po` e `chance/locale/es.po`. O teste `test_i18n` falha enquanto faltar
  alguma tradução.
- Escreva como o [HIG do GNOME](https://developer.gnome.org/hig/guidelines/writing-style.html)
  pede: frases curtas, nas palavras de quem usa, sem jargão técnico. Títulos de botões e menus em
  inglês usam *Title Case*; o resto, *sentence case*.

## Gerar o AppImage

```sh
# uma vez: baixe o runtime de https://github.com/AppImage/type2-runtime/releases
./build-appimage.sh runtime-x86_64
```

O resultado é `Chance-x86_64.AppImage`, que usa o Python, o GTK e a Libadwaita do sistema.

## Lançar uma versão

1. Suba `VERSION` em `chance/__init__.py`.
2. Mova as entradas de "Não lançado" do [CHANGELOG.md](CHANGELOG.md) para a versão nova, com a data.
3. Acrescente a versão em `<releases>` no metainfo, com um resumo do que mudou para quem usa.
4. Confira os metadados: `appstreamcli validate --no-net packaging/*.metainfo.xml` e
   `desktop-file-validate packaging/*.desktop`.
5. Gere o AppImage.

## Mandar mudanças

- Um assunto por pull request, com uma descrição do que muda para quem usa e de como foi testado
  (testes, roteiros, capturas).
- Mensagens de commit no imperativo e curtas na primeira linha; detalhes nas linhas seguintes.
- Mudanças que alguém vê no app entram no CHANGELOG.md, em "Não lançado".
- Mudou um comportamento descrito no README? Atualize o README no mesmo PR.
- Mudou o visual? Troque as capturas do README em `docs/screenshots/`. Elas saem do
  `tests/drive11.py` rodado com `CHANCE_LANG=pt_BR` (`80-catalogo-pt_BR.png` e `81-thread-pt_BR.png`).

## Créditos e licença

O código é GPL-3.0, como o Chance. O Chance é de Callum Moffat; este porte foi feito pelo Claude
(Anthropic), a pedido do Gabriel. Não copie código ou arte de outros projetos sem conferir que a
licença permite, e cite a origem.
