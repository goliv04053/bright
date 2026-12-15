import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from chance.models import Post, Thread
from chance.storage import Storage


class _Site:
    key = "s"

    def spans(self, post):
        from chance.spans import make_spans
        return make_spans(post.text, post.board, post.thread_id, "lainchan")


def _thread(i):
    now = datetime.now(timezone.utc)
    return Thread(board="b", id=i, time=now, title=f"T{i}",
                  posts=[Post(board="b", id=i, thread_id=i, time=now, text="oi")])


class UndoTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.s = Storage(Path(self.tmp.name) / "t.db")

    def tearDown(self):
        self.s.db.close()
        self.tmp.cleanup()

    def test_clear_and_restore_history(self):
        for i in (1, 2):
            self.s.thread_opened(_Site(), _thread(i))
        keys = self.s.clear_history()
        self.assertEqual(self.s.history_count(), 0)
        self.s.restore_history(keys)
        self.assertEqual(self.s.history_count(), 2)

    def test_restore_saved(self):
        self.s.set_saved(_Site(), _thread(3), True)
        before = self.s.get("s", "b", 3)
        self.s.set_saved(_Site(), _thread(3), False)
        self.assertIsNone(self.s.get("s", "b", 3).saved_at)
        self.s.restore_state(before, "saved")
        after = self.s.get("s", "b", 3)
        self.assertEqual(after.saved_at, before.saved_at)
        self.assertIsNotNone(after.snapshot)


if __name__ == "__main__":
    unittest.main()
