# SPDX-License-Identifier: GPL-3.0-or-later
import unittest

from chance.models import Attachment, AttachmentType
from langs import InLanguage


def att(**kw):
    return Attachment(board="g", id="1", type=AttachmentType.IMAGE, url="u", thumbnail_url="t", **kw)


class SizeLabelTest(InLanguage, unittest.TestCase):
    def test_brazilian_number_and_narrow_space(self):
        a = att(size_in_bytes=816333, width=1024, height=1024)
        self.assertEqual(a.size_label, "797,2 KB · 1024×1024")

    def test_bytes(self):
        self.assertEqual(att(size_in_bytes=512).size_label, "512 B")


class EnglishSizeLabelTest(InLanguage, unittest.TestCase):
    LANGUAGE = "en"

    def test_decimal_point(self):
        a = att(size_in_bytes=816333, width=1024, height=1024)
        self.assertEqual(a.size_label, "797.2\u202fKB · 1024×1024")


class SpanishSizeLabelTest(InLanguage, unittest.TestCase):
    LANGUAGE = "es"

    def test_decimal_comma(self):
        self.assertEqual(att(size_in_bytes=1536).size_label, "1,5\u202fKB")


if __name__ == "__main__":
    unittest.main()
