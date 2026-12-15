# SPDX-License-Identifier: GPL-3.0-or-later
"""Translations of the interface.

They live in standard gettext .po files in chance/locale/ (pt_BR.po, es.po, …),
read directly at start-up, so there is no compilation step. To add a language,
see TRANSLATING.md.

The language is, in order: $CHANCE_LANG (handy for testing a translation), the
one picked in Preferences (the "language" key of ~/.config/chance-gtk/settings.json),
then the usual LANGUAGE / LC_ALL / LC_MESSAGES / LANG variables. English is the source language, as in
the original Chance."""
from __future__ import annotations

import ast
import json
import os

LOCALE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "locale")

# Names shown in the language list, in the language itself.
LANGUAGE_NAMES = {
    "en": "English", "pt_BR": "Português (Brasil)", "pt": "Português", "pt_PT": "Português (Portugal)",
    "es": "Español", "fr": "Français", "de": "Deutsch", "it": "Italiano", "ja": "日本語",
    "nl": "Nederlands", "pl": "Polski", "ru": "Русский", "uk": "Українська", "cs": "Čeština",
    "sv": "Svenska", "ca": "Català", "gl": "Galego", "eu": "Euskara", "tr": "Türkçe",
    "zh_CN": "中文（简体）", "zh_TW": "中文（繁體）", "ko": "한국어", "el": "Ελληνικά", "hu": "Magyar",
}

# Plural rule per language: n -> index of the form. Default: English-like.
PLURALS = {
    "pt_BR": lambda n: 1 if n > 1 else 0,
    "fr": lambda n: 1 if n > 1 else 0,
    "ja": lambda n: 0, "zh_CN": lambda n: 0, "zh_TW": lambda n: 0, "ko": lambda n: 0,
}


# -- .po files ------------------------------------------------------------------------------------
def po_quote(s: str) -> str:
    s = s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\t", "\\t")
    return '"%s"' % s


def _unquote(s):
    try:
        return ast.literal_eval(s.strip())
    except (ValueError, SyntaxError):
        return s.strip().strip('"')


def parse_po(text: str) -> dict:
    """{msgid: msgstr} of a .po file; plural entries become
    {(msgid, msgid_plural): [forms]}. Fuzzy and obsolete entries are skipped."""
    out = {}
    cur = {}
    field = None
    fuzzy = False

    def flush():
        mid = cur.get("id")
        if not mid or fuzzy:
            return
        if cur.get("ctx"):
            mid = cur["ctx"] + "\x04" + mid
        if "plural" in cur:
            forms = [cur[k] for k in sorted(k for k in cur if isinstance(k, int))]
            if forms and all(forms):
                out[(mid, cur["plural"])] = forms
        elif cur.get("str"):
            out[mid] = cur["str"]

    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#~"):
            if not line:
                flush()
                cur, field, fuzzy = {}, None, False
            continue
        if line.startswith("#"):
            if line.startswith("#,") and "fuzzy" in line:
                fuzzy = True
            continue
        if line.startswith("msgctxt "):
            if cur.get("id") is not None:
                flush()
                cur, fuzzy = {}, False
            field = "ctx"
            cur[field] = _unquote(line[8:])
        elif line.startswith("msgid_plural "):
            field = "plural"
            cur[field] = _unquote(line[13:])
        elif line.startswith("msgid "):
            if cur.get("id") is not None and field != "ctx":
                flush()
                cur, fuzzy = {}, False
            field = "id"
            cur[field] = _unquote(line[6:])
        elif line.startswith("msgstr["):
            field = int(line[7:line.index("]")])
            cur[field] = _unquote(line[line.index("]") + 1:])
        elif line.startswith("msgstr "):
            field = "str"
            cur[field] = _unquote(line[7:])
        elif line.startswith('"') and field is not None:
            cur[field] = cur.get(field, "") + _unquote(line)
    flush()
    return out


# -- language choice ------------------------------------------------------------------------------
def available_languages() -> list[str]:
    """Language codes that have a .po file, plus English."""
    langs = ["en"]
    if os.path.isdir(LOCALE_DIR):
        langs += sorted(f[:-3] for f in os.listdir(LOCALE_DIR) if f.endswith(".po"))
    return langs


def language_name(code: str) -> str:
    return LANGUAGE_NAMES.get(code) or LANGUAGE_NAMES.get(code.split("_")[0]) or code


def _settings_file():
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return os.path.join(base, "chance-gtk", "settings.json")


def saved_language() -> str:
    try:
        with open(_settings_file(), encoding="utf-8") as f:
            return str(json.load(f).get("language") or "")
    except (OSError, ValueError, AttributeError):
        return ""


def _clean(codes):
    return [x.split(".")[0].split("@")[0] for x in codes if x and x not in ("C", "POSIX")]


def _wanted_system():
    for var in ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG"):
        v = os.environ.get(var)
        if v:
            return _clean(v.split(":"))
    return []


def _wanted():
    return _clean([v for v in (os.environ.get("CHANCE_LANG"), saved_language()) if v]) + _wanted_system()


def _pick(wanted, have):
    for w in wanted:
        if w == "en" or w.startswith("en_"):
            return "en"
        if w in have:
            return w
        base = w.split("_")[0]
        if base in have:
            return base
        for h in have:          # pt_PT asks, only pt_BR exists: still better than English
            if h.split("_")[0] == base:
                return h
    return "en"


def _read(lang):
    try:
        with open(os.path.join(LOCALE_DIR, lang + ".po"), encoding="utf-8") as f:
            return parse_po(f.read())
    except OSError:
        return {}


def _load():
    have = [x for x in available_languages() if x != "en"]
    lang = _pick(_wanted(), have)
    return lang, ({} if lang == "en" else _read(lang))


LANG, _TABLE = _load()


def set_language(code: str) -> str:
    """Switch the interface language for strings translated from now on (used
    by the tests; the app itself picks the language once, at start-up).
    Returns the previous language."""
    global LANG, _TABLE
    old = LANG
    have = [x for x in available_languages() if x != "en"]
    LANG = _pick(_clean([code]), have) if code else _pick(_wanted(), have)
    _TABLE = {} if LANG == "en" else _read(LANG)
    return old


def system_language() -> str:
    return _pick(_wanted_system(), [x for x in available_languages() if x != "en"])


def translate_to(code: str, s: str) -> str:
    """s in another language (used to confirm a language change in that language)."""
    code = code or system_language()
    return s if code == "en" else _read(code).get(s, s)


def _(s: str) -> str:
    """Translate an interface string (also one marked with NC_)."""
    t = _TABLE.get(s)
    if t:
        return t
    return s.split("\x04", 1)[1] if "\x04" in s else s


def N_(s: str) -> str:
    """Mark a string for translation without translating it yet."""
    return s


def NC_(context: str, s: str) -> str:
    """Like N_, with a context for words that translate differently in different
    places ("Saved" thread vs. the "Saved" list). Translate later with _()."""
    return context + "\x04" + s


def C_(context: str, s: str) -> str:
    """Translate a string that has a context (msgctxt in the .po files)."""
    return _(NC_(context, s))


def ngettext(singular: str, plural: str, n: int) -> str:
    """The form for n of a string with a plural ("{n} reply" / "{n} replies")."""
    forms = _TABLE.get((singular, plural))
    if forms:
        i = PLURALS.get(LANG, lambda k: 0 if k == 1 else 1)(n)
        return forms[min(i, len(forms) - 1)]
    return singular if n == 1 else plural


def locale_tag() -> str:
    """BCP 47 tag of the interface language, for dates and numbers ("pt-BR")."""
    return LANG.replace("_", "-")


def decimal_point() -> str:
    """Decimal separator of the interface language: a comma in Portuguese and
    Spanish ("797,2 KB"), a point in English ("797.2 KB")."""
    return "." if LANG.split("_")[0] == "en" else ","
