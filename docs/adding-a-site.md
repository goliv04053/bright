# Adding your own site

Bright opens imageboards that run on software it knows. There are two ways to add one:

1. **Just for you:** add it in the app, in Preferences > Sites. Nothing to edit, nothing to send.
2. **For everyone:** put it in the list that ships with the app (`bright/data/sites.json`), so
   every Bright user can add it with one click.

Before either, find out which software the site runs (the next section). Bright can't open a
site whose software it doesn't know, whatever you type.

[Leia em português](adding-a-site.pt-BR.md)

## 1. Which software does the site run?

| Software | Clues | Type in Bright |
|---|---|---|
| vichan, Tinyboard or lainchan | Pages end in `/res/123.html`; `https://SITE/boards.json` opens a list of boards | `lainchan` |
| vichan with no `boards.json` | Like above, but `boards.json` gives an error | `lainchan_org` (reads the board list from the home page) or `lainchan2` (board list written in the entry, see below) |
| jschan | Pages end in `/thread/123.html`; footer says jschan | `jschan` |
| LynxChan | `https://SITE/boards.js` opens a table of boards; footer says LynxChan | `lynxchan` |

The other types (`4chan`, `8chan`, `8kun`, `dvach`, `futaba`, `karachan`, `soyjak`, `wizchan`,
`frenschan`, `erischan`, `reddit`, `hackernews`, `xenforo`, `jforum`) are made for one site
each. Use them only for that site or an exact copy of it.

If you run the site yourself, you already know the software. If you only use it, the footer of
the page or its source (Ctrl+U in the browser) usually names it.

## 2. Add it just for you (in the app)

1. Open **Preferences** (Ctrl+,) and go to **Sites**.
2. Under **Add a site**, open **Add manually**.
3. In **Type**, pick the type from the table above.
4. In **Name**, type how the site should appear in the app (for example `My Chan`).
5. In **Address**, type the site's address without `https://`, for example `mychan.org`.
   If the boards live in a folder, include it: `mychan.org/forum`.
6. Press **Add**, at the end of the address. A message says the site was added.
7. Pick the site in the selector at the top of the sidebar. Its boards should appear.

If the boards don't appear, see [When it doesn't work](#when-it-doesnt-work).

Sites added this way are saved in `~/.config/bright/settings.json` (in the `sites` section). If
the site needs one of the extra settings below (a board list, another picture server, etc.),
close Bright, add them to the site's entry in that file, and open Bright again.

## 3. Add it for everyone (the built-in list)

The built-in list is `bright/data/sites.json`. Each site is one entry under `"sites"`, keyed by a
short id in lower case:

```json
"mychan": {
  "type": "lainchan",
  "name": "My Chan",
  "baseUrl": "mychan.org"
}
```

1. Add the entry in alphabetical order of its id.
2. Check that it opens: run Bright from the source (see [CONTRIBUTING](../CONTRIBUTING.md)),
   add the site from **Preferences > Sites > Known sites**, open a board and a thread.
3. Run the tests: `python3 -m unittest discover -s tests`.
4. Open a pull request on the Bright repository with the change. Say what the site is about and
   whether its boards are safe for work. Sites that exist mainly for illegal content, harassment
   or spam are not added.

The list started as a copy of [Chance](https://github.com/moffatman/chan)'s site list, with its
author's permission. A site that is also in Chance's list keeps the same id and settings, so the
two stay easy to compare.

## Settings an entry can have

Only `type`, `name` and `baseUrl` are needed. The rest is for sites that differ from the default.

| Setting | Types | What it does | Example |
|---|---|---|---|
| `type` | all | The software (see the table above) | `"jschan"` |
| `name` | all | Name shown in the app | `"My Chan"` |
| `baseUrl` | all | Address without `https://` | `"mychan.org"` |
| `basePath` | lainchan types | Folder the boards live in | `"/forum"` |
| `imageUrl` | lainchan types, jschan | Another server for pictures | `"media.mychan.org"` |
| `defaultUsername` | lainchan types, jschan, lynxchan | Name shown when a post has none | `"Anônimo"` |
| `faviconPath` | lainchan types, jschan | Where the site's icon is | `"/static/favicon.png"` |
| `filesPerPost` | lainchan types, lynxchan | How many files a post can carry | `3` |
| `maxUploadSizeBytes` | lainchan types, lynxchan | Biggest file allowed, in bytes | `8000000` |
| `boardsPath` | `lainchan_org`, `lainchan2` | Page that lists the boards | `"/"` |
| `boards` | `lainchan2`, `lynxchan` | The board list itself, when the site has no list to read | see below |
| `imageThumbnailExtension` | `lainchan2` | Extension of the thumbnails when it differs from the picture's | `".webp"` |
| `res` | `lainchan2` | Folder of the thread pages, when it isn't `res` | `"thread"` |
| `postingCaptcha` | jschan | Captcha for posting: `none`, `grid` or `text` | `"grid"` |
| `gridCaptchaQuestion` | jschan | Question shown over a grid captcha | `"Where are the animals?"` |

A board list for `lainchan2` or `lynxchan`:

```json
"boards": [
  {"name": "b", "title": "Random", "isWorksafe": false},
  {"name": "tech", "title": "Technology", "isWorksafe": true}
]
```

The entries in `bright/data/sites.json` are the best examples: look for a site on the same
software as yours and start from its entry.

## When it doesn't work

- **"This kind of site is not supported yet"**: the type is wrong or not one Bright knows. Check
  the table in section 1.
- **No boards appear:** open `https://SITE/boards.json` (vichan, jschan) or
  `https://SITE/boards.js` (LynxChan) in a browser. If it gives an error, try `lainchan_org`, or
  write the board list in the entry with `lainchan2`.
- **The site asks for a browser check (Cloudflare, DDoS-Guard, POWBlock and others):** Bright
  passes it by itself or opens a small window where you click the box or agree to the site's
  terms. Proof-of-work checks can take a minute. This needs WebKitGTK 6.0 (`webkitgtk6.0` on Fedora, `gir1.2-webkit-6.0` on Debian and Ubuntu).
- **"The site refused access" or "blocked this connection":** the site turns apps away on its
  own side (Reddit does this to many connections). If the address opens in a browser, open an
  issue with what you see.
- **Pictures don't load:** the site keeps them on another server. Set `imageUrl`.
- **Posting fails:** some sites only accept captchas solved in a browser. Bright then opens the
  site's own page with your reply filled in.

If none of this helps, open an issue on the Bright repository with the site's address and what
you see.
