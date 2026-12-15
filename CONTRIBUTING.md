# Contributing

This guide is for people working on the code: running it, testing it, building the AppImage and
sending changes. To translate the interface, see [TRANSLATING.md](TRANSLATING.md).

## Set up

On Fedora:

```sh
sudo dnf install python3-gobject gtk4 libadwaita gstreamer1-plugins-good webkitgtk6.0 \
    python3-pyflakes xorg-x11-server-Xvfb squashfs-tools
git clone https://github.com/goliv04053/chance-gtk
cd chance-gtk
./chance-dev
```

The app needs Python 3.10 or newer, GTK 4 and Libadwaita 1.5 or newer. Features from newer
versions (such as `Adw.Spinner` and `Adw.ShortcutsDialog`) are only used when they exist, checked
with `hasattr`, so the app keeps running on 1.5.

## How the code is organized

| Folder or file | What it holds |
|---|---|
| `chance/app.py` | the `Adw.Application`: actions, global shortcuts, theme, About window |
| `chance/ui/` | the screens: `window.py` (sidebar and tabs), `catalog.py`, `thread.py`, `post.py`, `viewer.py` (gallery), `composer.py` (reply box), `preferences.py` and `prefs_pages.py`, `lists.py` (Watched, Saved, History), `search.py` (archive search), `webpost.py` (the site's page in WebKitGTK) |
| `chance/sites/` | one engine per site type, all with the interface in `base.py`; `archives.py` holds the archives |
| `chance/models.py` | data shared by every site (Board, Thread, Post, Attachment) |
| `chance/net.py` | HTTP in the background, media cache, cookies and the site's browser check |
| `chance/storage.py` | SQLite database in `~/.local/share/chance-gtk` (history, saved, watched, drafts) |
| `chance/settings.py` | settings in `~/.config/chance-gtk/settings.json` |
| `chance/i18n.py`, `chance/locale/` | translations (see TRANSLATING.md) |
| `packaging/`, `build-appimage.sh` | `.desktop`, metainfo, AppRun and the AppImage |
| `tests/` | unit tests (`test_*.py`) and scripted runs with screenshots (`drive*.py`) |

Each site engine and each screen names, at the top of the file, the file of the original Chance
it follows (for example `lib/sites/lainchan.dart`). When fixing how a site behaves, check what
Chance does first. To see what changed upstream, compare with the
[Chance commit history](https://github.com/moffatman/chan/commits/master); fixes brought over are
listed in the CHANGELOG with the Chance commit they come from.

## Testing

Unit tests (fast, no network):

```sh
python3 -m unittest discover -s tests
python3 -m pyflakes chance tools tests
```

Open the app with sample data, offline:

```sh
python3 tests/make_fixtures.py /tmp/fx
python3 tests/make_more_fixtures.py /tmp/fx
CHANCE_FIXTURES=/tmp/fx ./chance-dev
```

The `tests/drive*.py` scripts open the app on a virtual screen, click through the screens, check
the result and save screenshots. The texts they check are in Portuguese, so run them with
`CHANCE_LANG=pt_BR` (`drive11.py` is the language one and runs in any language):

```sh
cd tests
CHANCE_LANG=pt_BR CHANCE_FIXTURES=/tmp/fx XDG_CONFIG_HOME=/tmp/t/c XDG_DATA_HOME=/tmp/t/d \
    XDG_CACHE_HOME=/tmp/t/k xvfb-run -a -s '-screen 0 1400x900x24' python3 drive9.py /tmp/shots
```

Each script ends with `ERRORS []` when everything passed.

## Interface texts

- Every text shown on screen goes through `_()`, `ngettext()` or `C_()`, in English, with named
  fields: `_("Saved to {path}").format(path=p)`. Details in TRANSLATING.md.
- After changing texts, run `python3 tools/i18n.py update` and translate the new ones in
  `chance/locale/pt_BR.po` and `chance/locale/es.po`. The `test_i18n` test fails while any
  translation is missing.
- Write the way the [GNOME HIG](https://developer.gnome.org/hig/guidelines/writing-style.html)
  asks: short sentences, in the user's words, without technical jargon. Button and menu labels
  use *Header Capitalization*; everything else uses *sentence case*.

## Building the AppImage

```sh
# once: download the runtime from https://github.com/AppImage/type2-runtime/releases
./build-appimage.sh runtime-x86_64
```

The result is `Chance-x86_64.AppImage`, which uses the system's Python, GTK and Libadwaita.

## Releasing a version

1. Bump `VERSION` in `chance/__init__.py`.
2. Move the "Unreleased" entries of [CHANGELOG.md](CHANGELOG.md) to the new version, with the date.
3. Add the version to `<releases>` in the metainfo, with a summary of what changed for users.
4. Check the metadata: `appstreamcli validate --no-net packaging/*.metainfo.xml` and
   `desktop-file-validate packaging/*.desktop`.
5. Build the AppImage. With `zsyncmake` installed (package `zsync`), the build also writes
   `Chance-x86_64.AppImage.zsync`.
6. Create a GitHub release with the tag `v` + the version (for example `v1.2.1`), the CHANGELOG
   section as its text, and both files attached: `Chance-x86_64.AppImage` and
   `Chance-x86_64.AppImage.zsync`. The AppImage's update information
   (`gh-releases-zsync|goliv04053|chance-gtk|latest|Chance-*x86_64.AppImage.zsync`, see
   `tools/update_info.py`) points AppImage managers such as Gear Lever to the latest release, and
   they compare its `.zsync` with the installed file. Don't mark it as a pre-release, or they
   won't see it.

## Sending changes

- One topic per pull request, with a description of what changes for users and how it was
  tested (tests, scripts, screenshots).
- Commit messages short and in the imperative on the first line; details on the following lines.
- Changes someone can see in the app go into CHANGELOG.md, under "Unreleased".
- Changed a behavior described in the README? Update both READMEs (English and Portuguese) in the
  same pull request.
- Changed the look? Replace the README screenshots in `docs/screenshots/en/` and
  `docs/screenshots/pt_BR/`. They come from `tests/drive11.py`, run once with `CHANCE_LANG=en` and
  once with `CHANCE_LANG=pt_BR` (files `80-catalogo-*.png` and `81-thread-*.png`).
- Changed the icon? Run `python3 tools/banner.py` to redraw `docs/banner.svg`, the README banner,
  and render it again to `docs/banner.png` (the steps are at the top of the script).

## Credits and license

The code is GPL-3.0, like Chance. Chance is by Callum Moffat; this port was made by Claude
(Anthropic), at Gabriel's request. Don't copy code or art from other projects without checking
that the license allows it, and credit the source.
