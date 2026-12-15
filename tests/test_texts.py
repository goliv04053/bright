# SPDX-License-Identifier: GPL-3.0-or-later
import unittest

from chance.models import Attachment, AttachmentType


def att(**kw):
    return Attachment(board="g", id="1", type=AttachmentType.IMAGE, url="u", thumbnail_url="t", **kw)


class SizeLabelTest(unittest.TestCase):
    def test_brazilian_number_and_narrow_space(self):
        a = att(size_in_bytes=816333, width=1024, height=1024)
        self.assertEqual(a.size_label, "797,2 KB · 1024×1024")

    def test_bytes(self):
        self.assertEqual(att(size_in_bytes=512).size_label, "512 B")


if __name__ == "__main__":
    unittest.main()
