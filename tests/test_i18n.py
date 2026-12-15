# SPDX-License-Identifier: GPL-3.0-or-later
"""Translations: the .po reader, language choice, plurals and the files themselves."""
import os
import re
import sys
import unittest
from datetime import datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

from chance import i18n, util  # noqa: E402
from langs import InLanguage  # noqa: E402

PO = r'''
msgid ""
msgstr ""
"Language: xx\n"

#: a.py:1
msgid "Save"
msgstr "Salvar"

msgctxt "thread"
msgid "Saved"
msgstr "Salva"

msgid "{n} reply"
msgid_plural "{n} replies"
msgstr[0] "{n} resposta"
msgstr[1] "{n} respostas"

#, fuzzy
msgid "Maybe"
msgstr "Talvez"

msgid "Long"
msgstr ""
"two "
"lines \"quoted\""

#~ msgid "Gone"
#~ msgstr "Foi"
'''


class ParsePoTests(unittest.TestCase):
    def test_entries(self):
        t = i18n.parse_po(PO)
        self.assertEqual(t["Save"], "Salvar")
        self.assertEqual(t["thread\x04Saved"], "Salva")
        self.assertEqual(t[("{n} reply", "{n} replies")], ["{n} resposta", "{n} respostas"])
        self.assertEqual(t["Long"], 'two lines "quoted"')
        self.assertNotIn("Maybe", t)          # fuzzy
        self.assertNotIn("Gone", t)           # obsolete
        self.assertNotIn("", t)               # header


class PickTests(unittest.TestCase):
    def test_pick(self):
        have = ["es", "pt_BR"]
        self.assertEqual(i18n._pick(["pt_BR"], have), "pt_BR")
        self.assertEqual(i18n._pick(["pt_PT"], have), "pt_BR")     # same base language
        self.assertEqual(i18n._pick(["es_MX"], have), "es")
        self.assertEqual(i18n._pick(["fr", "es_AR"], have), "es")
        self.assertEqual(i18n._pick(["en_GB", "pt_BR"], have), "en")
        self.assertEqual(i18n._pick(["de"], have), "en")

    def test_clean(self):
        self.assertEqual(i18n._clean(["pt_BR.UTF-8", "C", "es_ES@euro"]), ["pt_BR", "es_ES"])


class PortugueseTests(InLanguage, unittest.TestCase):
    def test_plural_rule(self):
        # Portuguese: 0 and 1 take the singular.
        for n, want in ((0, "há 0 dia"), (1, "há 1 dia"), (2, "há 2 dias")):
            self.assertEqual(i18n.ngettext("{n} day ago", "{n} days ago", n).format(n=n), want)

    def test_context(self):
        self.assertEqual(i18n.C_("thread", "Saved"), "Salva")
        self.assertEqual(i18n._("Saved"), "Salvos")
        self.assertEqual(i18n._(i18n.NC_("cards", "Large")), "Grandes")

    def test_relative_time(self):
        now = datetime(2026, 12, 15, tzinfo=timezone.utc)
        self.assertEqual(util.relative_time(now - timedelta(minutes=5), now), "há 5 min")
        self.assertEqual(util.relative_time(now - timedelta(days=40), now), "há 1 mês")


class SpanishTests(InLanguage, unittest.TestCase):
    LANGUAGE = "es"

    def test_texts(self):
        now = datetime(2026, 12, 15, tzinfo=timezone.utc)
        self.assertEqual(util.relative_time(now - timedelta(days=3), now), "hace 3 días")
        self.assertEqual(i18n.ngettext("{n} reply", "{n} replies", 0).format(n=0), "0 respuestas")
        self.assertEqual(i18n._("Undo"), "Deshacer")


class EnglishTests(InLanguage, unittest.TestCase):
    LANGUAGE = "en"

    def test_source_texts(self):
        self.assertEqual(i18n._("Undo"), "Undo")
        self.assertEqual(i18n.C_("thread", "Saved"), "Saved")
        self.assertEqual(i18n.ngettext("{n} reply", "{n} replies", 1), "{n} reply")
        now = datetime(2026, 12, 15, tzinfo=timezone.utc)
        self.assertEqual(util.relative_time(now - timedelta(days=1), now), "1 day ago")


class FilesTests(unittest.TestCase):
    """Every language file translates every string, and keeps the {placeholders}."""

    @classmethod
    def setUpClass(cls):
        import importlib
        cls.tool = importlib.import_module("i18n")      # tools/i18n.py
        cls.keys = cls.tool.extract()

    def test_pot_is_current(self):
        pot = self.tool.read(os.path.join(i18n.LOCALE_DIR, "chance.pot"))
        ids = set(re.findall(r'^msgid "(.+)"$', pot, re.M))
        for key in self.keys:
            first = key[0] if isinstance(key, tuple) else key.split("\x04")[-1]
            self.assertIn(i18n.po_quote(first)[1:-1], ids, "run: python3 tools/i18n.py update")

    def test_complete_and_placeholders(self):
        ph = re.compile(r"\{[a-z_]*\}|%[a-zA-Z]")
        for lang in ("pt_BR", "es"):
            table = i18n._read(lang)
            for key in self.keys:
                self.assertIn(key, table, f"{lang}: {key!r} not translated")
                srcs = list(key) if isinstance(key, tuple) else [key.split("\x04")[-1]]
                forms = table[key] if isinstance(key, tuple) else [table[key]]
                for i, form in enumerate(forms):
                    src = srcs[min(i, len(srcs) - 1)]
                    self.assertEqual(sorted(set(ph.findall(src))), sorted(set(ph.findall(form))),
                                     f"{lang}: {form!r}")

    def test_languages_listed(self):
        self.assertEqual(i18n.available_languages()[:1], ["en"])
        self.assertIn("es", i18n.available_languages())
        self.assertIn("pt_BR", i18n.available_languages())


if __name__ == "__main__":
    unittest.main()
