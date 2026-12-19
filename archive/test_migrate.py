"""Tests of the archived migration. Run with: python3 archive/test_migrate.py"""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import migrate  # noqa: E402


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


if __name__ == "__main__":
    unittest.main()
