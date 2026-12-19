"""Bright's own name: sites in the repository, no testchan."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from bright.settings import Settings  # noqa: E402
from bright.sites import is_supported, known_sites  # noqa: E402


class SitesTests(unittest.TestCase):
    def test_list_ships_with_the_app(self):
        sites = known_sites()
        self.assertIn("4chan", sites)
        self.assertIn("lainchan", sites)
        self.assertNotIn("testchan", sites)
        self.assertGreater(sum(1 for d in sites.values() if is_supported(d)), 30)
        for d in sites.values():
            self.assertNotIn("chance.surf", json.dumps(d))

    def test_testchan_leaves_old_settings(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {"BRIGHT_FIXTURES": ""}):
            path = Path(tmp) / "settings.json"
            path.write_text(json.dumps({
                "sites": {"testchan": {"type": "lainchan", "name": "testchan", "baseUrl": "x"},
                          "4chan": {"type": "4chan", "name": "4chan"}},
                "site_order": ["testchan", "4chan"], "current_site": "testchan"}))
            s = Settings(path)
            self.assertNotIn("testchan", s["sites"])
            self.assertEqual(s["site_order"], ["4chan"])
            self.assertEqual(s["current_site"], "4chan")

    def test_new_settings_start_on_4chan(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {"BRIGHT_FIXTURES": ""}):
            s = Settings(Path(tmp) / "settings.json")
            self.assertEqual(s["current_site"], "4chan")
            self.assertEqual(list(s["sites"]), ["4chan"])


if __name__ == "__main__":
    unittest.main()
