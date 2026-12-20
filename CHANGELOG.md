# Changelog

Every change that people using the app can notice goes here, newest first. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/).

When releasing a version, also update `VERSION` in `bright/__init__.py` and the `<releases>` list
in `packaging/io.github.goliv04053.Bright.metainfo.xml` (that is what GNOME Software shows).
Fixes brought over from Chance name the Chance commit they come from.

## [Unreleased]

## [2.1.2] - 2026-12-20

### Fixed
- 4chan's pick-the-picture captcha is easier to read. It shows one question at a time, with
  "Question 1 of 4", **Next** and a back button, as 4chan's own page does. The pictures show at
  their own size, one wide strip per row, instead of squeezed into small squares, and the one you
  pick is clearly marked. The picture a question talks about ("the object on the right") now
  shows on the right of the question; 4chan sends it inside the question's text, and Bright
  dropped it. When the captcha comes after 4chan's posting wait, the window now grows to fit the
  pictures instead of keeping the wait's small size.
- An expired 4chan captcha no longer fetches another by itself. A captcha window left open asked
  4chan for a new captcha every two minutes, which spends your requests and can make 4chan ask you
  to wait. Now it says the captcha expired and waits for you to get another.

## [2.1.1] - 2026-12-20

### Added
- **Verify E-mail** for 4chan, after Chance's login helper: when 4chan asks you to wait or check
  your e-mail before posting, the captcha window offers 4chan's e-mail check in the app's own
  browser, with **Paste Link** for the link 4chan e-mails you. The "here" link in 4chan's message
  opens there too. Before, it opened in your web browser, which verified that browser and not
  Bright.

### Fixed
- 4chan's posting wait no longer starts over when it ends. 4chan sends a new ticket along with
  the wait, and Bright threw it away, so the next try did not count the time already waited. Bright now
  keeps it, as 4chan's own page and Chance do.
- 4chan's captcha works again where 4chan answered "Please unblock spur.us and mcl.io": 4chan now
  gives the captcha only after a script from Spur (mcl.spur.us) ran in a browser. Like Chance,
  Bright loads that page in its hidden browser and takes the captcha from it. If that doesn't
  work, the reply goes through 4chan's own page in the app.

### Changed
- Releases are built by GitHub Actions from the version's tag, with a pinned AppImage runtime and a
  signed provenance attestation, so anyone can check a download with
  `gh attestation verify Bright-x86_64.AppImage --repo goliv04053/bright`.

## [2.1.0] - 2026-12-19

### Added
- **Go to Board** (Ctrl+K), after Chance's board switcher: a search over the boards of every
  site you have, with results as you type, tolerance for typos, favorites and the most used
  boards first, and Reddit's subreddit search. It also opens from the main menu and from the
  board's name at the top of the catalog. Ctrl+Enter opens the board in a new tab.
- **Tree mode** for threads, after Chance's: from the thread menu (Show as Tree) or for every new
  thread in Preferences > Appearance > Thread Layout. Each reply sits under the post it answers;
  the arrow next to a post hides its replies and shows how many there are. Each thread remembers
  its layout and hidden branches. Four options from Chance: hide nested replies at first, show
  the text of collapsed posts, replies to the OP at the top level, and new replies at the bottom
  until you refresh. Reddit and Hacker News comments can now be collapsed too.
- **Browser checks pass on their own** (Cloudflare, DDoS-Guard, POWBlock…), after Chance's
  Cloudflare handler: the check runs in a hidden WebKitGTK view and the request is retried when
  it is done. Each site learns how long its check takes (up to 14 s). A check that wants a click
  shows in a window for something you just opened, or behind the page's Verify banner for pages
  that refresh on their own, and the window keeps the check where it was. Requests to the same
  site wait for one check. Sites that refuse the app's own requests after the check get them
  through the browser that passed it.
- **4chan posting from the app**, with 4chan's own captcha in a dialog, after Chance's: the slider
  captcha opens already lined up (Chance's local alignment, ported and checked against Chance's
  own code), look-alike letters are fixed as you type, the pick-the-picture captcha has a button
  per choice, and the dialog counts down the captcha's expiry and 4chan's wait before another one.
  When 4chan wants hCaptcha or e-mail verification, the reply goes through 4chan's page as before.
  No cloud solver: you solve the captcha yourself.
- `tools/readme_shots.py` takes the README screenshots from a real board, with a throwaway
  profile.
- A guide to adding your own site, in English and Portuguese (`docs/adding-a-site.md`).
- `tools/real_check_sites.py` and `tools/real_check_gui.py` check the real sites, their browser
  checks and 4chan's captcha on a person's own computer, with a throwaway profile and without
  posting anything (see CONTRIBUTING).

### Fixed
- Boards with non-ASCII names, like lainchan's /λ/, failed to open ("'ascii' codec can't
  encode character").
- Cloudflare checks (karachan, soyjak, 4chan's captcha) kept restarting and never passed: the
  built-in browser said it was Chrome. It now uses WebKit's own user agent, and so does the rest
  of the app, so the clearance it gets still fits.
- Cloudflare checks that only show up in the `cf-mitigated` header (holotower) were reported as
  plain HTTP 403 errors instead of asking for the check.
- On sites that only let the browser in, thumbnails and pictures stayed empty, and pages that are
  not UTF-8 came out garbled.
- Sites that set a cookie of their own (karachan's rules, vichan settings) lost the Cloudflare
  clearance on every request, so they showed no boards even after the check passed. karachan's
  rules cookie now also goes into the built-in browser, so its check window no longer stops at
  the rules page.
- karachan showed no boards: its board menu moved from `/search.php` (now gone) to the home
  page, and the file line changed to "Plik: name (size, WxH)". Both layouts are read.
- 4chan's messages in the captcha dialog showed raw HTML ("<a href=...>here</a>"); links are
  now links. Reopening the dialog during 4chan's wait asked again and started the wait over; the
  dialog now remembers the wait and shows it without asking.
- 8chan.moe said "The site refused access": its proof-of-work check (POWBlock, 40 s or more in
  Chrome) was cut off after a few seconds, the check ran on the refused `boards.js` (which the
  browser downloaded instead of showing, leaving a blank window), and 8chan's refusals with no
  page weren't taken as a check. The check now runs on the home page and is left to finish out of
  sight, and a window shows only for 8chan's "I agree" page. The stand-in pictures 8chan sends
  once the pass runs out ask for the check too.

### Changed
- The README and CONTRIBUTING now give the install commands for Debian, Ubuntu and the distros
  based on them, next to Fedora's, and say which versions work (Ubuntu 24.04, Debian 13, Fedora 40
  or newer). The app's messages and the AppImage's "missing libraries" message no longer name
  Fedora's package only. The AppImage was checked on Ubuntu 24.04.
- Cloudflare's "you have been blocked" page is reported as such instead of as a check.
- The app's color in GNOME Software is now the purple of Bright's icon, not Chance's green.
- `webkitgtk6.0` is still optional, but the README now says that most sites behind a browser check
  only open with it.
- Bright no longer copies the data of the old name (`chance-gtk`) on its first start. The code
  moved to `archive/`.
- The README screenshots now show a real board: 4chan's /po/ (papercraft and origami).

## [2.0.0] - 2026-12-16

### Changed
- The app is now called **Bright**, with its own app id (`io.github.goliv04053.Bright`), at the
  request of Chance's author. Bright is based on Chance and says so in the About window, but it
  is a separate project. The repository is now `goliv04053/bright`.
- The first time Bright opens, it copies the settings, history, saved and watched threads from
  the old `chance-gtk` folders to the new `bright` folders. The old folders are kept.
- The list of sites in Preferences > Sites ships with the app (`bright/data/sites.json`, copied
  from Chance's list with its author's permission) instead of being downloaded from Chance's
  server, so it also works offline.
- The app starts on 4chan.
- New icon and README banner: a light bulb whose glass is a globe, with stars, on purple. Designed
  by Gabriel and Luis Felipe, drawn from basic shapes and free (GPL-3.0-or-later or CC BY-SA 4.0).

### Removed
- The **testchan** site, Chance's test server for app store review. It is also removed from
  existing settings.

### Added
- Gear Lever support: the AppImage carries update information pointing to the GitHub releases,
  ships a `.zsync` file and has its version in the desktop file.

### Fixed
- GNOME Shell matches the window to the app (`StartupWMClass`), also when an AppImage manager
  renames the desktop file.

## [1.2.1] - 2026-12-15

### Fixed
- Posting through the normal form (vichan, lainchan, jschan, LynxChan) failed before sending,
  with `UnboundLocalError`. The tests missed it because they use recorded answers; a new test
  posts to a real local server.
- Hacker News uses the same reply count in the catalog and in the thread, so the counters no
  longer show phantom new replies (Chance a4ba7374).
- Reddit link texts with escaped HTML entities, such as `&amp;`, now show the real character
  (Chance a8b993a6).
- When no archive has a thread, the Details button lists the error from every archive instead of
  only the last one (Chance 8c3ebe43).
- A few texts that stayed in Portuguese in every language: deleted Hacker News comments, a
  missing attachment, empty search results, "no archives", replies to filtered posts, and
  "N of M" in the gallery and in the download progress.

### Changed
- Documentation reviewed: README organized by topic, with screenshots and frequently asked
  questions (like the original Chance's README), in English with a Brazilian Portuguese copy
  (`README.pt-BR.md`); new CONTRIBUTING.md and CHANGELOG.md.
- App metadata (metainfo) with brand colors, repository links and what the app supports
  (keyboard, mouse, touch and screens from 360 px wide).

## [1.2.0] - 2026-12-15

### Added
- Interface in English (the source texts, as in the original Chance), Brazilian Portuguese and
  Spanish. It follows the system language and can be changed in Preferences > Appearance >
  Language.
- `TRANSLATING.md` and `tools/i18n.py` to translate into other languages.

### Changed
- Dates, relative times and the decimal separator of file sizes follow the language.

## [1.1.0] - 2026-12-15

Improvements from the GNOME Human Interface Guidelines (HIG).

### Added
- Tab menu (Pin, Duplicate, Reload, Close), tabs that show when they are loading or have news,
  the tab overview and GNOME's standard shortcuts (Ctrl+1 to Ctrl+4 for the sidebar, Alt+1 to
  Alt+9 for tabs, F9, F10, Ctrl+L).
- The app remembers the window size; phone-sized minimum size (360 × 294).
- Undo instead of asking for confirmation; banners for "No connection", for archived, deleted or
  archive-copied threads and for the site's browser check; errors in plain words with a Details
  button.
- "Save All" with a progress bar and a stop button.
- Search in the thread (Ctrl+F, Ctrl+G, Shift+Ctrl+G); typing starts a catalog search; search in
  Preferences.
- Shift+F10 and the Menu key open the post and card menus; names for screen readers; high
  contrast mode; text zoom (Ctrl++, Ctrl+−, Ctrl+0).
- Catalog as a list, besides the grid; menus on the rows of Watched, Saved and History.
- SVG icon made from the original Chance artwork, with a symbolic version.

### Changed
- File sizes shown as "797.2 KB · 1024×1024" (with a comma in Portuguese and Spanish); texts
  reviewed.

## [1.0.0] - 2026-12-15

First version: the complete port of Chance to GNOME.

### Added
- Reading: sites, boards, catalog, threads and quotes.
- Gallery: zoom, videos, thumbnail strip, saving in bulk, reverse image search.
- Tabs, history, saved threads and posts, a thread watcher with notifications and regex filters.
- Posting: replies and new threads, attachments, drafts, captchas (with WebKitGTK) and (You).
- All 19 of Chance's site types and the FoolFuuka, Fuuka and Ayase Quart archives.
- Preferences, Chance's themes, the shortcuts window, the About window and the AppImage.

[Unreleased]: https://github.com/goliv04053/bright/compare/v2.1.2...main
[2.1.2]: https://github.com/goliv04053/bright/compare/v2.1.1...v2.1.2
[2.1.1]: https://github.com/goliv04053/bright/compare/v2.1.0...v2.1.1
[2.1.0]: https://github.com/goliv04053/bright/compare/2cbb909...v2.1.0
[2.0.0]: https://github.com/goliv04053/bright/compare/e9b01c5...2cbb909
[1.2.1]: https://github.com/goliv04053/bright/compare/9e30866...e9b01c5
[1.2.0]: https://github.com/goliv04053/bright/compare/5327664...9e30866
[1.1.0]: https://github.com/goliv04053/bright/compare/f3c48c3...5327664
[1.0.0]: https://github.com/goliv04053/bright/tree/f3c48c3
