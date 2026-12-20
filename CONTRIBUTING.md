# Contributing

This guide is for people working on the code: running it, testing it, building the AppImage and
sending changes. To translate the interface, see [TRANSLATING.md](TRANSLATING.md).

## Set up

On Fedora:

```sh
sudo dnf install python3-gobject gtk4 libadwaita gstreamer1-plugins-good webkitgtk6.0 \
    python3-flake8 python3-pillow xorg-x11-server-Xvfb squashfs-tools zsync
```

On Debian, Ubuntu and distros based on them (Ubuntu 24.04 or Debian 13 and newer; the tests
also pass on Ubuntu 24.04):

```sh
sudo apt install python3-gi gir1.2-gtk-4.0 gir1.2-adw-1 gstreamer1.0-plugins-good \
    libgtk-4-media-gstreamer gir1.2-webkit-6.0 flake8 python3-pil xvfb squashfs-tools zsync
```

Then:

```sh
git clone https://github.com/goliv04053/bright
cd bright
./bright-dev
```

The app needs Python 3.10 or newer, GTK 4 and Libadwaita 1.5 or newer. Features from newer
versions (such as `Adw.Spinner` and `Adw.ShortcutsDialog`) are only used when they exist, checked
with `hasattr`, so the app keeps running on 1.5.

## How the code is organized

| Folder or file | What it holds |
|---|---|
| `bright/app.py` | the `Adw.Application`: actions, global shortcuts, theme, About window |
| `bright/ui/` | the screens: `window.py` (sidebar and tabs), `catalog.py`, `thread.py`, `post.py`, `viewer.py` (gallery), `composer.py` (reply box), `preferences.py` and `prefs_pages.py`, `lists.py` (Watched, Saved, History), `search.py` (archive search), `webpost.py` (the site's page in WebKitGTK), `clearance.py` (passing browser checks in a hidden WebKitGTK view), `captcha4.py` (4chan's captcha dialog) |
| `bright/sites/` | one engine per site type, all with the interface in `base.py`; `archives.py` holds the archives |
| `bright/models.py` | data shared by every site (Board, Thread, Post, Attachment) |
| `bright/net.py` | HTTP in the background, media cache, cookies and the site's browser check |
| `bright/captcha4chan.py` | 4chan's captcha without GTK: reading the challenge, cleaning the answer, lining up the slider |
| `bright/storage.py` | SQLite database in `~/.local/share/bright` (history, saved, watched, drafts) |
| `bright/settings.py` | settings in `~/.config/bright/settings.json` |
| `bright/i18n.py`, `bright/locale/` | translations (see TRANSLATING.md) |
| `packaging/`, `build-appimage.sh` | `.desktop`, metainfo, AppRun and the AppImage |
| `tests/` | unit tests (`test_*.py`) and scripted runs with screenshots (`drive*.py`) |

Bright is based on Chance. Each site engine and each screen names, at the top of the file, the
file of Chance it follows (for example `lib/sites/lainchan.dart`). When fixing how a site behaves,
check what Chance does first. To see what changed upstream, compare with the
[Chance commit history](https://github.com/moffatman/chan/commits/master); fixes brought over are
listed in the CHANGELOG with the Chance commit they come from.

The list of sites the app knows is `bright/data/sites.json`, a copy of Chance's site list made
with its author's permission, so the app doesn't depend on Chance's server. To refresh it, download
`https://api.chance.surf/preferences/sites`, drop the `testchan` entry (a test server that exists
only for app store review), keep the `about` text and update its date. How to add one site, and
the settings an entry can have, is in [docs/adding-a-site.md](docs/adding-a-site.md).

## Testing

Unit tests (fast, no network):

```sh
python3 -m unittest discover -s tests
python3 -m flake8 --select=F bright tools tests
```

Open the app with sample data, offline:

```sh
python3 tests/make_fixtures.py /tmp/fx
python3 tests/make_more_fixtures.py /tmp/fx
BRIGHT_FIXTURES=/tmp/fx ./bright-dev
```

The `tests/drive*.py` scripts open the app on a virtual screen, click through the screens, check
the result and save screenshots. The texts they check are in Portuguese, so run them with
`BRIGHT_LANG=pt_BR` (`drive11.py` is the language one and runs in any language):

```sh
cd tests
BRIGHT_LANG=pt_BR BRIGHT_FIXTURES=/tmp/fx XDG_CONFIG_HOME=/tmp/t/c XDG_DATA_HOME=/tmp/t/d \
    XDG_CACHE_HOME=/tmp/t/k xvfb-run -a -s '-screen 0 1400x900x24' python3 drive9.py /tmp/shots
```

Each script ends with `ERRORS []` when everything passed.

Browser checks can't be tested against real sites in the tests, so `tests/cfserver.py` is a small
local server that plays the part of a site behind one: a check that passes by itself, one that
wants a click, one that only accepts the browser, a blocked connection, a refusal with no page,
and a stand-in 8chan (a proof of work slower than the usual wait, a script refusal a browser would
download, and an "I agree" page). `test_clearance.py` uses it for the app's own requests and
`drive15.py` for the hidden browser (it needs WebKitGTK 6.0). The `BRIGHT_REWRITE`
variable used there sends some addresses to that server.

### Testing against the real sites

Two scripts check the real sites on a person's own computer (the build machines can't reach
them). Both use a throwaway profile and never post anything:

- `tools/real_check_sites.py OUTDIR` runs first, without a window: it compares
  `bright/data/sites.json` with Chance's live list, asks each site for its boards and one catalog
  with the app's own requests (OK, browser check, blocked, or the error), and reads one 4chan
  captcha. It writes `OUTDIR/sites.json`.
- `tools/real_check_gui.py OUTDIR` reads that file, opens the app, goes through the sites that
  asked for a check, then opens
  4chan's captcha dialog over /po/ without sending it. `REAL_SITES` picks the sites (for example
  `REAL_SITES=8chan.moe`, or `4chan` for the captcha), `REAL_WAIT` how many seconds each one gets,
  `REAL_PAUSE` the pause between sites and `REAL_THREAD` a /po/ thread, to ask for a reply's
  captcha instead of a new thread's. The report lists, for each site, the boards it loaded and
  every check the app ran.

Be gentle with the sites: one site per run, minutes between runs, and don't retry a site that
keeps asking. Each new 4chan captcha request starts 4chan's wait over. The scripts save pictures
of check windows and of the captcha dialog only, never of the sites' content.

4chan's captcha (`bright/captcha4chan.py`, no GTK) is tested with made-up captchas:
`tests/captcha_fixture.py` draws them with Pillow, `test_captcha4chan.py` checks the challenge
reading and posting, and `drive16.py` the dialog. The slider alignment is a port of Chance's
`_alignImage`; `test_captcha4chan.py` keeps the answers that Chance's own Dart code gave for the same
pictures, so a change to `align()` that gives different answers fails there.

## Interface texts

- Every text shown on screen goes through `_()`, `ngettext()` or `C_()`, in English, with named
  fields: `_("Saved to {path}").format(path=p)`. Details in TRANSLATING.md.
- After changing texts, run `python3 tools/i18n.py update` and translate the new ones in
  `bright/locale/pt_BR.po` and `bright/locale/es.po`. The `test_i18n` test fails while any
  translation is missing.
- Write the way the [GNOME HIG](https://developer.gnome.org/hig/guidelines/writing-style.html)
  asks: short sentences, in the user's words, without technical jargon. Button and menu labels
  use *Header Capitalization*; everything else uses *sentence case*.

## Building the AppImage

```sh
# once: download the runtime from https://github.com/AppImage/type2-runtime/releases
./build-appimage.sh runtime-x86_64
```

The result is `Bright-x86_64.AppImage`, which uses the system's Python, GTK and Libadwaita.

## Releasing a version

1. In a pull request (the `main` branch only takes changes through pull requests):
   - bump `VERSION` in `bright/__init__.py`;
   - move the "Unreleased" entries of [CHANGELOG.md](CHANGELOG.md) to the new version, with the
     date, and update the compare links at the bottom;
   - add the version to `<releases>` in the metainfo, with a summary of what changed for users;
   - check the metadata: `appstreamcli validate --no-net packaging/*.metainfo.xml` and
     `desktop-file-validate packaging/*.desktop`.
2. Merge it, then tag the merge on `main` with `v` + the version and push the tag:
   `git tag v1.2.1 && git push origin v1.2.1`. (Or create the tag on GitHub's "Draft a new
   release" page, choosing `main`, and leave that draft unsaved.)
3. The **Release** workflow (`.github/workflows/release.yml`) checks that the tag matches
   `VERSION` and has a CHANGELOG section, builds `Bright-x86_64.AppImage` and its `.zsync` on
   GitHub with a pinned, checksummed AppImage runtime, signs a provenance attestation for both
   files, and creates a **draft** release with the CHANGELOG section as its text.
4. Open the draft under Releases, read it, add anything you want at the top, and click
   **Publish release**. Leave "Set as the latest release" on and "pre-release" off, or AppImage
   managers won't see it. Published releases are immutable: the files and the tag can't change
   afterwards, so check the draft first.

The AppImage's update information
(`gh-releases-zsync|goliv04053|bright|latest|Bright-*x86_64.AppImage.zsync`, see
`tools/update_info.py`) points AppImage managers such as Gear Lever to the latest release, and
they compare its `.zsync` with the installed file.

Anyone can check that a downloaded AppImage was built by that workflow from this repository:

```sh
gh attestation verify Bright-x86_64.AppImage --repo goliv04053/bright
```

To build the AppImage on your own computer instead, see "Building the AppImage" above.

## Before you open a pull request

Bright is kept by one person in their free time, so reviewing is the slow part. These rules keep
the review queue small enough for every pull request to get a real look:

- **Talk first.** For a new feature, a new site engine, a redesign or anything bigger than a small
  fix, open an issue (or a discussion) first and wait for a go-ahead. Typo fixes, translations and
  small, obvious bug fixes can go straight to a pull request.
- **Small and focused.** One topic per pull request. Pull requests that change many unrelated
  files, reformat code or rename things "for consistency" are closed.
- **Tested by you.** Run the unit tests and flake8, then use the change in the app. Say in the
  pull request how you tested it.
- **Fill in the template.** Pull requests that skip it may be closed without review.
- **A few at a time.** People new to the project can have only a few pull requests open at once.
  Wait for one to be merged or closed before opening the next.

### Using AI tools

Bright itself is written with an AI (see [Credits and license](#credits-and-license)), so AI tools
are welcome. What matters is that a person stands behind every change:

- Say in the pull request whether you used AI tools and for what.
- Read and understand every line you send, and be ready to explain it. Answer review comments in
  your own words.
- Don't point agents or bots at this repository to open issues or pull requests on their own.
- Pull requests that look generated without care (made-up APIs, code that doesn't run, changes
  nobody asked for, descriptions that don't match the diff) are closed without a detailed review.

Security problems are not reported here: see [SECURITY.md](SECURITY.md).

## Sending changes

- One topic per pull request, with a description of what changes for users and how it was
  tested (tests, scripts, screenshots).
- Commit messages short and in the imperative on the first line; details on the following lines.
- Changes someone can see in the app go into CHANGELOG.md, under "Unreleased".
- Changed a behavior described in the README? Update both READMEs (English and Portuguese) in the
  same pull request.
- Changed the look? Replace the README screenshots in `docs/screenshots/en/` and
  `docs/screenshots/pt_BR/`. They show a real, safe-for-work board (4chan's /po/, papercraft
  and origami) and come from `tools/readme_shots.py`, which needs internet and uses a throwaway
  profile. Run it with `BRIGHT_LANG=en`, then with `BRIGHT_LANG=pt_BR` and the same thread number,
  and read the `posts-*.txt` it writes before using the pictures: nothing NSFW, gory or offensive.
- Changed the icon? Edit `tools/icon.py` and run it, render the PNG sizes again, then run
  `python3 tools/banner.py` to redraw `docs/banner.svg` and render it to `docs/banner.png` (the
  steps are at the top of each script). Draw art yourself or use art under a free license, and
  say where it came from.

## Credits and license

The code is GPL-3.0, like Chance. Bright is based on Chance, by Callum Moffat; Bright was
written by Claude (Anthropic), at Gabriel's request. Don't copy code or art from other projects without checking
that the license allows it, and credit the source.
