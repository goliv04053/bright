# Translating Bright

The interface is written in English (as in Chance, the app Bright is based on) and translated
with standard gettext `.po` files in `bright/locale/`:

| File | Language |
|------|----------|
| `bright.pot` | template with every string (do not translate this one) |
| `pt_BR.po` | Português (Brasil) |
| `es.po` | Español |

The app reads the `.po` files directly when it starts, so there is nothing to
compile. Only Python is needed; no gettext tools.

## Add a language

1. Start the file (use the usual code: `fr`, `de`, `it`, `pt_PT`, `zh_CN`…):

   ```sh
   python3 tools/i18n.py new fr
   ```

2. Open `bright/locale/fr.po` in Poedit, Gtranslator or Lokalize (or any text
   editor) and fill in the `msgstr` lines.
3. Try it without changing your system: `BRIGHT_LANG=fr ./bright-dev`
4. Run the tests (`python3 -m unittest discover -s tests`): they check that every
   string is translated and that the `{placeholders}` are kept. To add the
   language to that check, put its code in `FilesTests` in `tests/test_i18n.py`.

The language list in Preferences shows every `.po` file it finds. If the name of
the new language is missing from `LANGUAGE_NAMES` in `bright/i18n.py`, add it
there, written in the language itself.

If the language does not use English-style plurals (one / more than one), add
its rule to `PLURALS` in `bright/i18n.py` and to `PLURAL_FORMS` in
`tools/i18n.py`.

## Things to know when translating

- Keep everything in braces as it is: `{n}`, `{site}`, `{error}`… They are
  filled in by the app and can move anywhere in the sentence.
- Strings with a plural (`msgid_plural`) have one `msgstr[N]` per form.
- `msgctxt` tells apart words that are the same in English but not in other
  languages, such as *Saved* (the list of saved items) and *Saved* (a thread
  that is saved).
- Lines starting with `#.` are notes for translators. The date formats use
  [strftime codes](https://docs.python.org/3/library/datetime.html#format-codes)
  (`%d/%m/%Y %H:%M`).
- The filter examples (`/cat/i;boards:g,v;top`…) can be translated, but the
  words after `;` (`boards`, `type`, `hideReplies`…) are the filter syntax and
  stay in English.
- Follow the GNOME writing style: short, plain sentences, in the user's words.

## For developers

Mark interface strings in the code with:

- `_("Text")` — translated where it is used;
- `N_("Text")` — marked only (lists built when the module loads), translated
  later with `_(value)`;
- `ngettext("{n} reply", "{n} replies", n).format(n=n)` — plurals;
- `NC_("context", "Text")` / `C_("context", "Text")` — strings with a context.

Use named placeholders with `.format()`, never f-strings, inside `_()`. A
`# Translators:` comment on the line just above a string goes into the `.po`
files.

After adding or changing strings, run `python3 tools/i18n.py update`: it
rebuilds `bright.pot` and adds the new strings to every `.po` (strings no
longer used are kept at the end of the file, commented out).
`python3 tools/i18n.py stats` shows how complete each language is.
