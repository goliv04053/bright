#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Translation helper for Chance (needs only Python, no gettext tools).

  python3 tools/i18n.py extract     rebuild chance/locale/chance.pot from the code
  python3 tools/i18n.py update      extract, then bring every .po up to date
                                    (new strings are added empty, strings no longer
                                    used are kept at the end as obsolete)
  python3 tools/i18n.py new xx      start chance/locale/xx.po for a new language
  python3 tools/i18n.py stats       show how much of each language is translated

Translatable strings are the string literals given to _(), N_(), ngettext(),
NC_() and C_() in chance/**/*.py. A "# Translators:" comment on the line just
above goes into the files as a note for translators. The .po files are standard
gettext files: Poedit, Gtranslator, Lokalize or Weblate open them directly.
"""

import ast
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "chance")
LOCALE = os.path.join(SRC, "locale")
sys.path.insert(0, ROOT)
from chance.i18n import parse_po, po_quote  # noqa: E402

PLURAL_FORMS = {
    "pt_BR": "nplurals=2; plural=(n > 1);",
    "fr": "nplurals=2; plural=(n > 1);",
    "ja": "nplurals=1; plural=0;", "ko": "nplurals=1; plural=0;",
    "zh_CN": "nplurals=1; plural=0;", "zh_TW": "nplurals=1; plural=0;",
}


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def header(lang):
    plural = PLURAL_FORMS.get(lang, "nplurals=2; plural=(n != 1);")
    return ('msgid ""\nmsgstr ""\n'
            '"Project-Id-Version: Chance\\n"\n'
            '"Language: %s\\n"\n'
            '"MIME-Version: 1.0\\n"\n'
            '"Content-Type: text/plain; charset=UTF-8\\n"\n'
            '"Content-Transfer-Encoding: 8bit\\n"\n'
            '"Plural-Forms: %s\\n"\n' % (lang, plural))


def _str(node):
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None


def extract():
    """{key: {"refs": [...], "notes": [...]}} in source order. A key is the
    msgid, "context\\x04msgid", or (msgid, msgid_plural)."""
    found = {}
    for folder, dirs, files in sorted(os.walk(SRC)):
        dirs.sort()
        for name in sorted(files):
            if not name.endswith(".py"):
                continue
            path = os.path.join(folder, name)
            rel = os.path.relpath(path, ROOT)
            text = read(path)
            lines = text.splitlines()
            calls = [n for n in ast.walk(ast.parse(text, path))
                     if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)]
            for node in sorted(calls, key=lambda n: (n.lineno, n.col_offset)):
                f, a = node.func.id, node.args
                key = None
                if f in ("_", "N_") and a and _str(a[0]) is not None:
                    key = _str(a[0])
                elif f in ("NC_", "C_") and len(a) >= 2 and _str(a[0]) is not None and _str(a[1]) is not None:
                    key = _str(a[0]) + "\x04" + _str(a[1])
                elif f == "ngettext" and len(a) >= 2 and _str(a[0]) is not None and _str(a[1]) is not None:
                    key = (_str(a[0]), _str(a[1]))
                if key is None:
                    continue
                e = found.setdefault(key, {"refs": [], "notes": []})
                e["refs"].append("%s:%d" % (rel, node.lineno))
                above = lines[node.lineno - 2].strip() if node.lineno >= 2 else ""
                if above.startswith("# Translators:"):
                    note = above[2:].strip()
                    if note not in e["notes"]:
                        e["notes"].append(note)
    return found


def _entry(key, refs=(), notes=(), translation=None, nplurals=2, obsolete=False):
    p = "#~ " if obsolete else ""
    out = [""]
    out += ["#. " + n for n in notes]
    if refs:
        out.append("#: " + " ".join(refs))
    if isinstance(key, tuple):
        out.append(p + "msgid " + po_quote(key[0]))
        out.append(p + "msgid_plural " + po_quote(key[1]))
        forms = list(translation or [])
        for i in range(max(nplurals, len(forms))):
            out.append(p + "msgstr[%d] " % i + po_quote(forms[i] if i < len(forms) else ""))
        return out
    if "\x04" in key:
        ctx, key = key.split("\x04", 1)
        out.append(p + "msgctxt " + po_quote(ctx))
    out.append(p + "msgid " + po_quote(key))
    out.append(p + "msgstr " + po_quote(translation or ""))
    return out


def write_po(path, lang, entries, old=None, obsolete=()):
    old = old or {}
    plural = PLURAL_FORMS.get(lang, "nplurals=2;")
    nplurals = int(plural.split("nplurals=")[1].split(";")[0])
    out = [header(lang)]
    for key, e in entries.items():
        out += _entry(key, e["refs"], e["notes"], old.get(key), nplurals)
    for key in obsolete:
        out += _entry(key, translation=old[key], nplurals=nplurals, obsolete=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(out) + "\n")


def po_files():
    return sorted(f for f in os.listdir(LOCALE) if f.endswith(".po"))


def main(argv):
    cmd = argv[1] if len(argv) > 1 else "update"
    entries = extract()
    os.makedirs(LOCALE, exist_ok=True)
    if cmd in ("extract", "update"):
        write_po(os.path.join(LOCALE, "chance.pot"), "", entries)
        print("chance.pot: %d strings" % len(entries))
    if cmd == "update":
        for name in po_files():
            path = os.path.join(LOCALE, name)
            old = parse_po(read(path))
            gone = [k for k in old if k not in entries]
            write_po(path, name[:-3], entries, old, gone)
            print("%s: updated" % name)
    if cmd == "new":
        lang = argv[2]
        path = os.path.join(LOCALE, lang + ".po")
        if os.path.exists(path):
            sys.exit("%s already exists" % path)
        write_po(path, lang, entries)
        print("created %s: translate the msgstr lines" % path)
    if cmd in ("stats", "update", "new"):
        for name in po_files():
            tr = parse_po(read(os.path.join(LOCALE, name)))
            done = sum(1 for k in entries if tr.get(k))
            print("  %-8s %4d/%d translated" % (name[:-3], done, len(entries)))


if __name__ == "__main__":
    main(sys.argv)
