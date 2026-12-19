# SPDX-License-Identifier: GPL-3.0-or-later
"""Thread tree layout (Chance's tree mode)."""
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from bright import tree  # noqa: E402
from bright.models import Post, Thread  # noqa: E402

T = datetime(2026, 12, 16, tzinfo=timezone.utc)


def thread(quotes: dict[int, list[int]], parents: dict[int, int] | None = None) -> Thread:
    """quotes: post id -> ids it quotes; the first id is the OP."""
    posts = []
    for pid, qs in quotes.items():
        p = Post(board="g", id=pid, thread_id=1, time=T, parent_id=(parents or {}).get(pid))
        p.quotes = list(qs)
        posts.append(p)
    return Thread(board="g", id=1, time=T, posts=posts)


def shape(rows):
    return [(r.post.id, r.depth) for r in rows]


class BuildTest(unittest.TestCase):
    def test_replies_go_under_what_they_quote(self):
        t = thread({1: [], 2: [1], 3: [2], 4: [], 5: [3], 6: [2]})
        rows = tree.rows(tree.build(t))
        # replies to the OP are top-level by default
        self.assertEqual(shape(rows), [(1, 0), (2, 0), (3, 1), (5, 2), (6, 1), (4, 0)])

    def test_replies_to_op_under_op(self):
        t = thread({1: [], 2: [1], 3: [2], 4: []})
        rows = tree.rows(tree.build(t, replies_to_op_top_level=False))
        self.assertEqual(shape(rows), [(1, 0), (2, 1), (3, 2), (4, 0)])

    def test_post_quoting_two_posts_shows_under_both(self):
        t = thread({1: [], 2: [], 3: [], 4: [2, 3]})
        self.assertEqual(shape(tree.rows(tree.build(t))), [(1, 0), (2, 0), (4, 1), (3, 0), (4, 1)])

    def test_ancestor_parent_dropped(self):
        # 4 quotes 2 and 3, and 3 is a reply to 2: 4 only goes under 3
        t = thread({1: [], 2: [], 3: [2], 4: [2, 3]})
        self.assertEqual(shape(tree.rows(tree.build(t))), [(1, 0), (2, 0), (3, 1), (4, 2)])

    def test_op_dropped_when_quoting_others(self):
        t = thread({1: [], 2: [], 3: [1, 2]})
        self.assertEqual(shape(tree.rows(tree.build(t, replies_to_op_top_level=False))),
                         [(1, 0), (2, 0), (3, 1)])

    def test_later_and_foreign_quotes_ignored(self):
        t = thread({1: [], 2: [3, 999], 3: [2]})
        self.assertEqual(shape(tree.rows(tree.build(t))), [(1, 0), (2, 0), (3, 1)])

    def test_reddit_parents(self):
        # link_replies puts parent_id first in quotes; top-level comments have the thread as parent
        t = thread({1: [], 10: [1], 11: [10], 12: [1], 13: [11]}, parents={10: 1, 11: 10, 12: 1, 13: 11})
        self.assertEqual(shape(tree.rows(tree.build(t))), [(1, 0), (10, 0), (11, 1), (13, 2), (12, 0)])


class CollapseTest(unittest.TestCase):
    def setUp(self):
        self.t = tree.build(thread({1: [], 2: [1], 3: [2], 4: [3], 5: [], 6: [5]}))

    def test_collapse_hides_branch(self):
        rows = tree.rows(self.t, {(2,)})
        self.assertEqual(shape(rows), [(1, 0), (2, 0), (5, 0), (6, 1)])
        self.assertTrue(rows[1].collapsed)
        self.assertEqual(rows[1].n_descendants, 2)

    def test_collapse_inner(self):
        self.assertEqual(shape(tree.rows(self.t, {(2, 3)})), [(1, 0), (2, 0), (3, 1), (5, 0), (6, 1)])

    def test_expand_one_branch(self):
        self.assertEqual(shape(tree.rows(self.t, set(), start=(2,))), [(3, 1), (4, 2)])

    def test_initially_collapsed(self):
        self.assertEqual(tree.initially_collapsed(self.t), {(2,), (5,)})

    def test_collapsing_a_leaf_does_nothing(self):
        rows = tree.rows(self.t, {(5, 6)})
        self.assertFalse(any(r.collapsed for r in rows))


class NewAtBottomTest(unittest.TestCase):
    def test_new_posts_wait_below(self):
        t = thread({1: [], 2: [1], 3: [], 4: [2], 5: [4], 6: [3]})
        rows = tree.rows(tree.build(t, boundary=3))
        # 4 and 6 reply to old posts: they stay at the bottom, in order; 5 nests under 4
        self.assertEqual(shape(rows), [(1, 0), (2, 0), (3, 0), (4, 0), (5, 1), (6, 0)])
        self.assertEqual([r.new for r in rows], [False, False, False, True, True, True])

    def test_manual_refresh_sorts_in(self):
        t = thread({1: [], 2: [1], 3: [], 4: [2], 5: [4], 6: [3]})
        self.assertEqual(shape(tree.rows(tree.build(t))), [(1, 0), (2, 0), (4, 1), (5, 2), (3, 0), (6, 1)])


if __name__ == "__main__":
    unittest.main()
