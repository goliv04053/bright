# SPDX-License-Identifier: GPL-3.0-or-later
import unittest

from chance.util import fold


class FoldTest(unittest.TestCase):
    def test_accents_and_case(self):
        self.assertEqual(fold("Ação É Ótima"), "acao e otima")
        self.assertIn(fold("tecnologia"), fold("TECNOLÓGIA e mais"))

    def test_empty(self):
        self.assertEqual(fold(None), "")
        self.assertEqual(fold(""), "")


if __name__ == "__main__":
    unittest.main()
