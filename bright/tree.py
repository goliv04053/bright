# SPDX-License-Identifier: GPL-3.0-or-later
"""Thread tree layout (Chance: lib/widgets/refreshable_list.dart, _reassembleAsTree).

Every post goes under each post it quotes, so a reply that quotes two posts shows
up under both. When a post quotes a post and also one of that post's replies, it
only goes under the reply (the deeper one), so the same branch doesn't repeat.
Replies to the OP are either top-level posts after the OP (Chance's default) or
children of the OP. Posts that only quote posts from other threads, or nothing,
are top-level.

Reddit and Hacker News posts carry their parent (parent_id), which link_replies
puts first in post.quotes, so the same code makes their comment trees.

"New replies at the bottom": when the thread refreshes on its own, posts newer
than ``boundary`` stay below the main tree, in arrival order (nested only under
other new posts), so the reader doesn't have to look for them. A manual refresh
moves the boundary and sorts them into the tree.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .models import Post, Thread


@dataclass
class Row:
    post: Post
    depth: int
    path: tuple[int, ...]          # post ids from the top-level post down to this one
    n_children: int = 0
    n_descendants: int = 0
    collapsed: bool = False
    new: bool = False              # below the main tree, waiting for a manual refresh


@dataclass
class Tree:
    roots: list[int]
    children: dict[int, list[int]]
    by_id: dict[int, Post]
    new_ids: set[int] = field(default_factory=set)

    def descendants(self, pid: int) -> int:
        seen = 0
        stack = list(self.children.get(pid, ()))
        while stack:
            c = stack.pop()
            seen += 1
            stack.extend(self.children.get(c, ()))
        return seen


def build(thread: Thread, *, replies_to_op_top_level: bool = True, boundary: int | None = None) -> Tree:
    posts = [p for p in thread.posts if p.id > 0]
    by_id = {p.id: p for p in posts}
    order = {p.id: i for i, p in enumerate(posts)}
    op_id = posts[0].id if posts else thread.id
    new_ids = {p.id for p in posts if boundary is not None and p.id > boundary and p.id != op_id}
    children: dict[int, list[int]] = {}
    ancestors: dict[int, set[int]] = {}
    roots: list[int] = []
    new_roots: list[int] = []
    for p in posts:
        pid = p.id
        if pid == op_id:
            roots.append(pid)
            ancestors[pid] = set()
            continue
        is_new = pid in new_ids
        parents = [q for q in p.quotes if q in by_id and q != pid and order[q] < order[pid]
                   and (not is_new or q in new_ids or q == op_id)]
        parents = list(dict.fromkeys(parents))
        if is_new:
            parents = [q for q in parents if q in new_ids]
        if len(parents) > 1 and op_id in parents:
            parents.remove(op_id)
        if parents == [op_id] and replies_to_op_top_level:
            parents = []
        # A parent that is already an ancestor of another parent is dropped
        parents = [q for q in parents if not any(q in ancestors[o] for o in parents if o != q)]
        anc: set[int] = set()
        for q in parents:
            children.setdefault(q, []).append(pid)
            anc |= ancestors[q] | {q}
        ancestors[pid] = anc
        if not parents:
            (new_roots if is_new else roots).append(pid)
    return Tree(roots=roots + new_roots, children=children, by_id=by_id, new_ids=new_ids)


def rows(tree: Tree, collapsed: set[tuple[int, ...]] = frozenset(), *, start: tuple[int, ...] | None = None) -> list[Row]:
    """The visible rows, top to bottom. With ``start``, only the descendants of that
    path (used when a branch is expanded)."""
    out: list[Row] = []

    def walk(pid, path, depth):
        kids = tree.children.get(pid, [])
        is_collapsed = path in collapsed and bool(kids)
        out.append(Row(post=tree.by_id[pid], depth=depth, path=path, n_children=len(kids),
                       n_descendants=tree.descendants(pid) if kids else 0, collapsed=is_collapsed,
                       new=pid in tree.new_ids))
        if is_collapsed:
            return
        for c in kids:
            walk(c, path + (c,), depth + 1)

    if start is not None:
        depth = len(start) - 1
        for c in tree.children.get(start[-1], []):
            walk(c, start + (c,), depth + 1)
        return out
    for r in tree.roots:
        walk(r, (r,), 0)
    return out


def initially_collapsed(tree: Tree) -> set[tuple[int, ...]]:
    """Chance's "Initially hide nested replies": top-level posts (but not the OP)
    start collapsed, so their replies are hidden until opened."""
    op = tree.roots[0] if tree.roots else None
    return {(r,) for r in tree.roots if r != op and tree.children.get(r)}
