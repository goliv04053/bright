![Bright](docs/banner.png)

# Bright

**English** · [Português (Brasil)](README.pt-BR.md)

Browse imageboards, forums, Reddit and Hacker News with a native GNOME app.

![The catalog of 4chan's papercraft and origami board, shown as a grid](docs/screenshots/en/catalog.png)

Bright is a GTK 4 + Libadwaita app written in Python. It is based on
[Chance](https://github.com/moffatman/chan), the imageboard browser made in Flutter by
Callum Moffat: the site logic follows Chance, and so does the list of sites it knows. Bright is a
separate project with its own name, not an official version of Chance. Licensed under GPL-3.0,
like Chance.

Current version: **2.1.0**. This README already describes the next version: what changed in each
version, and what is new since 2.1.0, is in [CHANGELOG.md](CHANGELOG.md).

## Install (AppImage)

1. Get `Bright-x86_64.AppImage`.
2. Install the dependencies (GNOME already ships most of them). Bright needs Python 3.10 or newer,
   GTK 4 and Libadwaita 1.5 or newer, so it runs on Fedora 40, Ubuntu 24.04 LTS, Debian 13 and
   newer, and on the distros based on them (Linux Mint 22, Pop!_OS 24.04, Zorin OS 18,
   elementary OS 8 and others).

   Fedora:

   ```sh
   sudo dnf install python3-gobject gtk4 libadwaita gstreamer1-plugins-good webkitgtk6.0
   ```

   Debian, Ubuntu and distros based on them:

   ```sh
   sudo apt install python3-gi gir1.2-gtk-4.0 gir1.2-adw-1 gstreamer1.0-plugins-good \
       libgtk-4-media-gstreamer gir1.2-webkit-6.0
   ```

   On other distros, install PyGObject, GTK 4, Libadwaita, GStreamer's "good" plugins and
   WebKitGTK 6.0 from your package manager.

3. Make the file executable and open it:

   ```sh
   chmod +x Bright-x86_64.AppImage
   ./Bright-x86_64.AppImage
   ```

With [Gear Lever](https://flathub.org/apps/it.mijorus.gearlever) you can add the AppImage to the
app menu with one click. The AppImage tells Gear Lever where new versions are published (the
repository's GitHub releases), so Gear Lever can find and install updates.

From the version after 2.1.0 on, the AppImage is built on GitHub from the tagged code, with a signed record of where
it came from. To check a downloaded file:
`gh attestation verify Bright-x86_64.AppImage --repo goliv04053/bright`.

The AppImage uses the system's own Python, GTK 4 and Libadwaita (1.5 or newer).
WebKitGTK 6.0 (`webkitgtk6.0` on Fedora, `gir1.2-webkit-6.0` on Debian and Ubuntu) is optional,
but most sites behind a browser check (Cloudflare, 8chan's POWBlock)
only open with it. Without it, the app opens those checks, and pages that require a browser
captcha, in your browser, and copies your reply so you can paste it there.

## Run from source

Install the dependencies from step 2 above, then:

```sh
git clone https://github.com/goliv04053/bright
cd bright
./bright-dev
```

To build the AppImage, run the tests or work on the code, see [CONTRIBUTING.md](CONTRIBUTING.md).

## What the app does

### Sites

- **4chan** is set up out of the box. In Preferences > Sites you can add any site from the list
  that ships with the app (the same sites Chance knows), or one by hand.
- All 19 of Chance's site types work:
  - vichan imageboards and their variants (lainchan, lainchan.org, wizchan, frenschan, erischan,
    soyjak, 8kun), 4chan, jschan, LynxChan, 8chan, 2ch, Futaba (2chan.net) and Karachan;
  - **Reddit** and **Hacker News**, with threaded comments and scores;
  - **XenForo** and **JForum** forums (the first and last pages are loaded; the pages in between
    link to the site).
- **Archives**: when a thread is gone from the site, the app looks for a copy in an archive
  (FoolFuuka, Fuuka or Ayase Quart; 4chan comes with desuarchive, archived.moe, 4plebs, b4k and
  palanq). A banner at the top says where the copy came from. The catalog search has **Search the
  Archives**, with filters for board, threads only, media and order.
- **Browser checks** (Cloudflare, DDoS-Guard, etc.) are passed on their own, like in Chance: the
  check runs in a hidden browser and the page loads once it is done. Each site learns how long its
  check takes. Only when the check wants a click does it show up: in a window, for something you
  just opened, or behind a banner with **Verify**, for a page that refreshes on its own. Sites that
  only accept the browser that passed the check get their requests through it. Proof-of-work
  checks, like 8chan's POWBlock, are left to finish out of sight; after it, 8chan's "I agree" page
  opens in a window, and agreeing is up to you. If a site blocks the connection outright, the app
  says so. Needs WebKitGTK 6.0.

### Reading

![A papercraft thread asking which glue to use, with images and replies](docs/screenshots/en/thread.png)

- Sidebar with the site's boards, a filter and favorites.
- **Go to Board** (Ctrl+K, the main menu, or a click on the board's name at the top of the
  catalog) searches the boards of all your sites at once, like Chance's board switcher. Results
  show up as you type and forgive a wrong or missing letter; favorites and the boards you use most
  come first. On Reddit it also searches subreddits, and you can open any subreddit by name.
  Enter opens the board, Ctrl+Enter opens it in a new tab.
- **Catalog** as a grid or a list (catalog menu > Show As), with thumbnail, subject, excerpt,
  replies, images and page. Search with Ctrl+F (or just start typing) and sort by bump order,
  replies, images, newest and oldest.
- **Thread** with names, colored poster IDs, flags, relative times, images next to the text,
  greentext, spoilers, code, links, quotes marked (OP) and the list of replies. Clicking a quote
  shows the quoted post in a popover; a quote to another thread opens that thread.
- **Tree mode** (thread menu > Show as Tree), after Chance's: each reply sits under the post it
  answers, with a line for each level. The arrow next to a post hides or shows its replies, and a
  hidden branch says how many replies it holds. The app remembers the choice and the hidden
  branches of each thread. Going to a hidden post opens its branch. Reddit and Hacker News always
  show a tree.
- **Search in the thread**: Ctrl+F, then Ctrl+G for the next result and Shift+Ctrl+G for the
  previous one.
- The open thread refreshes by itself (every 60 s by default). When you come back to a thread, it
  opens at the first new post, marked "● new".
- Links without an image (Reddit, HN) show as a card with the domain and open in the browser.

### Gallery and media

- Zoom (Ctrl+scroll, pinch, + and −, 1 = actual size, 0 = fit, double click), drag to move,
  rotate (R), thumbnail strip (T) and a grid with all the media (G in the gallery, Shift+Ctrl+M in
  the thread).
- WEBM and MP4 videos and audio through GStreamer, with the sound setting remembered (M);
  fullscreen (F).
- Save (Ctrl+S), save all into a folder with a progress bar and a stop button, copy the image
  (Ctrl+C), copy the link, reverse search (Google Lens, Yandex, SauceNAO, IQDB, TinEye) and
  "Go to the Post".

### Tabs, lists and filters

- **Tabs**: Ctrl+T, Ctrl+W, Ctrl+PgUp and Ctrl+PgDn, Alt+1 to Alt+9; middle click opens in a new
  tab. The tab menu has Pin, Duplicate, Reload and Close; on narrow windows, a button shows the
  tab overview. Tabs come back as they were when the app opens.
- Sidebar with **Boards**, **Watched**, **Saved** and **History** (Ctrl+1 to Ctrl+4), with search
  and a menu on each row.
- **Watch threads** (alarm button): the app checks every N minutes, shows how many posts are new
  and sends a GNOME notification. Clicking the notification opens the thread.
- **Save threads** (star, Ctrl+D) with a local copy that stays readable after the thread is gone
  from the site; **save posts** from the post menu.
- Post menu (right click, long press, Shift+F10 or the Menu key): copy text or link, save, hide,
  filter or highlight the ID, the trip or the image (md5).
- Card menu in the catalog: new tab, watch, save, hide thread, open in the browser.
- **Regex filters** in the Chance and 4chan X format, in Preferences > Filters, to hide,
  highlight or pin to the top.
- Hiding, removing from saved or clearing the history shows **Undo** instead of asking for
  confirmation.

### Posting

- **Reply box** under the thread (Reply or Ctrl+E) and **new thread** in the catalog (Ctrl+N).
  Ctrl+Enter sends and Esc closes.
- Clicking a post's "No." quotes it (>>123); with some text selected, it quotes that text too.
- Name, options (sage…) and subject; **attachments** from the button or by dragging files, with
  spoiler and a maximum size warning. **Drafts** are kept per thread.
- vichan and lainchan sites post directly from the app, with the anti-spam question in a small
  dialog. jschan and LynxChan post directly with the grid or image captcha inside the app.
- **4chan posts directly too**, with 4chan's own captcha in a dialog, after Chance's: the slider
  captcha opens already lined up so the text is easy to read (you can still move it), the answer
  field fixes look-alike letters (O becomes 0, B becomes 8), and the pick-the-picture captcha shows
  its choices as buttons. The dialog shows when the captcha expires and when 4chan lets you ask for
  another one. 4chan's own messages (a wait, a request to verify your e-mail) show with working
  links, and the dialog remembers 4chan's wait instead of asking again, since every new request
  starts the wait over. You solve the captcha yourself: Bright doesn't use Chance's cloud solver,
  which is closed source.
- When the site asks for a browser captcha (hCaptcha, reCAPTCHA, Turnstile, or 4chan asking for
  more than its own captcha), the **site's own page opens inside the app** (WebKitGTK) with your reply already filled in. You solve the
  captcha and send, and the app recognizes the post and closes the window. 2ch and Karachan post
  through the site's page. Reddit, Hacker News, forums and Futaba are read-only, as in Chance.
- Your posts are marked **(You)**, and so are quotes of them. A thread you post in becomes
  watched, and the notification tells you when someone **replies to you**.
- Delete your own post (or just its file) from the post menu, on vichan and lainchan sites.

### Preferences

- **Appearance**: language; Chance's themes (Chance Light and Dark, Yotsuba, Yotsuba B, Tomorrow,
  Photon), Adwaita following the system (or forced light or dark) or a **custom theme**; text
  size; thumbnail and card sizes; absolute or relative dates; show or hide poster IDs, flags and
  default names ("Anonymous"); the layout of new threads (linear or tree) and the tree options:
  hide nested replies at first, show the text of hidden posts, replies to the OP at the top level,
  and new replies at the bottom until you refresh.
- **Behavior**: 18+ boards, thread refresh, the thread watcher, looping videos, sound, a fixed
  folder for saving, default name when posting, watching threads you post in.
- **Data**: cache size and a button to clear it, how long to keep history, deleting history,
  **backup** of the settings (sites, favorites, filters) as JSON, and shortcuts to the app's
  folders.

### The GNOME way

The app follows the GNOME Human Interface Guidelines (HIG):

- **Languages**: English (the source texts, as in the original Chance), Brazilian Portuguese and
  Spanish. It follows the system language; Preferences > Appearance > Language picks another one
  (it applies the next time the app opens). Dates and file sizes follow the language ("797.2 KB"
  in English, "797,2 KB" in Portuguese and Spanish). To translate into another language, see
  [TRANSLATING.md](TRANSLATING.md).
- Errors in plain words, with the technical text behind the **Details** button; a "No internet
  connection" banner when the network drops; banners for archived, deleted or archive-copied
  threads.
- **Keyboard shortcuts** window (Ctrl+?), F9 shows or hides the sidebar, F10 opens the main menu,
  Ctrl+K goes to a board, Ctrl+L opens a pasted address and Ctrl+, opens Preferences.
- **Text zoom** with Ctrl++, Ctrl+− and Ctrl+0 (or Ctrl+scroll).
- Screen reader names on cards, thumbnails and badges; fixed colors and no colored theme in high
  contrast mode.
- The app remembers the window size and whether it was maximized. On narrow windows it shows one
  screen at a time, like on a phone.

## Frequently asked questions

### Does Bright run on my distro?

If your distro has Libadwaita 1.5 or newer, yes. Ubuntu 22.04 and Debian 12 ship older versions
(1.1 and 1.2), so the app won't start there and the AppImage says what is missing. Ubuntu 24.04,
Debian 13, Fedora 40 and anything newer work. The AppImage is for 64-bit PCs (x86_64).

### How do I add more sites?

The app starts on **4chan**. In Preferences > Sites you can add sites from the list that ships
with the app, or one by hand, and switch sites with the selector at the top of the sidebar.
To add a site that isn't in the list, for you or for everyone, see
[Adding your own site](docs/adding-a-site.md).

### Why do some sites open their own page for posting?

Some sites (sites with hCaptcha, reCAPTCHA or Cloudflare Turnstile) only accept a captcha solved in
a browser. 4chan's own captcha works inside the app, but when 4chan asks for hCaptcha or for
e-mail verification, its page opens too. With WebKitGTK 6.0 installed, the site's page opens inside the
app with your reply already filled in. Without it, it opens in your browser and the app copies the
reply for you to paste.

### Why does 4chan tell me to wait, or to verify my e-mail?

That message comes from 4chan, not from Bright. 4chan decides, by your connection, whether to give
a captcha: it can ask you to wait a few minutes (every new captcha request starts that wait over)
or to verify an e-mail at sys.4chan.org. It is stricter with new threads than with replies.
Bright shows the wait and doesn't ask again before it ends.

### A site says it refused access or blocked the connection. What now?

Some sites block apps on their own side (Reddit, for example, refuses many connections that don't
come from a regular browser), and passing a check doesn't change that. Try again later, or open
the site in your browser from the thread menu. If the site works in a browser but not in Bright,
report it (see below).

### A thread is gone from the site. Is it lost?

If you saved the thread (star or Ctrl+D), the local copy stays readable. If you didn't, the app
looks for the thread in the site's archives and shows the copy with a banner saying where it came
from.

### How do I jump to the end of a thread?

From the thread menu (⋮) > Go to the End. When you come back to a thread, it already opens at the
first new post.

### Where is my data?

- Settings: `~/.config/bright/settings.json` (Preferences > Data exports a backup).
- History, saved items, watched threads and drafts: `~/.local/share/bright`.
- Image and video cache: `~/.cache/bright` (Preferences > Data > Clear).

### I found a bug. Where do I report it?

Report it in [this repository's issues](https://github.com/goliv04053/bright/issues), not to
Chance: Bright is a separate project. Say the version (About window), the site and what
happened; the **Details** button on error messages shows the technical text, which helps find the
cause.

## Credits

Bright is based on Chance, by Callum Moffat (https://github.com/moffatman/chan). Bright was
written in Python by Claude (Anthropic) in 2026, at Gabriel's request. The list of known sites
(`bright/data/sites.json`) was copied from Chance's site list with its author's permission.

The icon and the README banner were designed by Gabriel and Luis Felipe, and drawn
as SVG from basic shapes (`tools/icon.py` and `tools/banner.py`), with no artwork taken from
elsewhere. They are free: GPL-3.0-or-later, like the code, or CC BY-SA 4.0, at your choice. The
banner's name uses the Inter font (SIL Open Font License).
