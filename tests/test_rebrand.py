"""Bright's own name: data of the old name, sites in the repository, no testchan."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from bright import migrate  # noqa: E402
from bright.settings import Settings  # noqa: E402
from bright.sites import is_supported, known_sites  # noqa: E402


class MigrateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.cfg, self.data = root / "config", root / "data"
        self.env = mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": str(self.cfg),
                                                "XDG_DATA_HOME": str(self.data)})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def old_files(self):
        (self.cfg / "chance-gtk").mkdir(parents=True)
        (self.cfg / "chance-gtk" / "settings.json").write_text('{"current_site": "4chan"}')
        (self.data / "chance-gtk").mkdir(parents=True)
        (self.data / "chance-gtk" / "chance.db").write_bytes(b"db")
        (self.data / "chance-gtk" / "chance.db-wal").write_bytes(b"wal")

    def test_copies_old_folders(self):
        self.old_files()
        self.assertEqual(len(migrate.migrate()), 2)
        self.assertEqual((self.cfg / "bright" / "settings.json").read_text(), '{"current_site": "4chan"}')
        self.assertEqual((self.data / "bright" / "bright.db").read_bytes(), b"db")
        self.assertEqual((self.data / "bright" / "bright.db-wal").read_bytes(), b"wal")
        self.assertFalse((self.data / "bright" / "chance.db").exists())
        # the old folders stay, for older versions
        self.assertTrue((self.data / "chance-gtk" / "chance.db").exists())

    def test_never_overwrites(self):
        self.old_files()
        (self.cfg / "bright").mkdir(parents=True)
        (self.cfg / "bright" / "settings.json").write_text("{}")
        migrate.migrate()
        self.assertEqual((self.cfg / "bright" / "settings.json").read_text(), "{}")
        self.assertEqual(migrate.migrate(), [])     # second start: nothing left to do

    def test_nothing_to_copy(self):
        self.assertEqual(migrate.migrate(), [])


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
