import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import update_info  # noqa: E402


class UpdateInfoTests(unittest.TestCase):
    def test_finds_sections_by_name(self):
        with open(sys.executable, "rb") as f:
            offset, size = update_info.find_section(f, ".text")
        self.assertGreater(offset, 0)
        self.assertGreater(size, 0)

    def test_desktop_file_gets_the_version(self):
        # the same sed line as build-appimage.sh
        src = os.path.join(ROOT, "packaging", "io.github.goliv04053.Bright.desktop")
        out = subprocess.run(["sed", "/^\\[Desktop Entry\\]/a X-AppImage-Version=9.9.9", src],
                             capture_output=True, text=True, check=True).stdout
        self.assertTrue(out.startswith("[Desktop Entry]\nX-AppImage-Version=9.9.9\n"))
        self.assertIn("StartupWMClass=io.github.goliv04053.Bright\n", out)

    def test_rejects_non_elf(self):
        with tempfile.TemporaryFile() as f:
            f.write(b"not an elf" * 10)
            with self.assertRaises(SystemExit):
                update_info.find_section(f, ".upd_info")


if __name__ == "__main__":
    unittest.main()
