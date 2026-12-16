# SPDX-License-Identifier: GPL-3.0-or-later
"""Local database (Chance keeps this in Hive boxes, lib/services/persistence.dart).

One SQLite file in ~/.local/share/bright/bright.db holds the history,
saved threads/posts, watched threads, hidden threads/posts and open tabs.
All access happens on the GTK main thread; it is fast enough for that.
"""
from __future__ import annotations

import json
import os
import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path

from .models import Post, Thread, post_from_dict, post_to_dict, thread_from_dict, thread_to_dict

SCHEMA = """
CREATE TABLE IF NOT EXISTS thread_state (
    site TEXT NOT NULL, board TEXT NOT NULL, thread_id INTEGER NOT NULL,
    title TEXT, excerpt TEXT, thumb_url TEXT,
    opened_at REAL,                 -- last time the user opened it (history)
    in_history INTEGER DEFAULT 1,
    last_seen_post INTEGER,         -- highest post id the user has seen
    post_count INTEGER DEFAULT 0,   -- posts the last time we loaded it
    unseen INTEGER DEFAULT 0,       -- new posts found by the watcher
    saved_at REAL,                  -- saved thread (snapshot kept in data)
    watched INTEGER DEFAULT 0,
    dead INTEGER DEFAULT 0,         -- 404 / archived
    hidden INTEGER DEFAULT 0,       -- hidden from the catalog
    data TEXT,                      -- JSON snapshot of the thread (saved threads)
    PRIMARY KEY (site, board, thread_id)
);
CREATE TABLE IF NOT EXISTS saved_post (
    site TEXT NOT NULL, board TEXT NOT NULL, thread_id INTEGER NOT NULL, post_id INTEGER NOT NULL,
    saved_at REAL, data TEXT,
    PRIMARY KEY (site, board, post_id)
);
CREATE TABLE IF NOT EXISTS hidden_post (
    site TEXT NOT NULL, board TEXT NOT NULL, thread_id INTEGER NOT NULL, post_id INTEGER NOT NULL,
    PRIMARY KEY (site, board, post_id)
);
CREATE TABLE IF NOT EXISTS kv (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS you_post (
    site TEXT NOT NULL, board TEXT NOT NULL, thread_id INTEGER NOT NULL, post_id INTEGER NOT NULL,
    password TEXT, posted_at REAL,
    PRIMARY KEY (site, board, post_id)
);
CREATE TABLE IF NOT EXISTS draft (
    site TEXT NOT NULL, board TEXT NOT NULL, thread_id INTEGER NOT NULL,  -- 0 = new thread
    data TEXT, updated_at REAL,
    PRIMARY KEY (site, board, thread_id)
);
"""


def data_dir() -> Path:
    base = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    d = Path(base) / "bright"
    d.mkdir(parents=True, exist_ok=True)
    return d


@dataclass
class ThreadState:
    site: str
    board: str
    thread_id: int
    title: str | None = None
    excerpt: str | None = None
    thumb_url: str | None = None
    opened_at: float | None = None
    in_history: int = 1
    last_seen_post: int | None = None
    post_count: int = 0
    unseen: int = 0
    saved_at: float | None = None
    watched: int = 0
    dead: int = 0
    hidden: int = 0
    data: str | None = None

    @property
    def snapshot(self) -> Thread | None:
        return thread_from_dict(json.loads(self.data)) if self.data else None


class Storage:
    def __init__(self, path: Path | None = None):
        self.path = path or data_dir() / "bright.db"
        self.db = sqlite3.connect(self.path)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)
        self.listeners = []

    # --- change notification -------------------------------------------
    def connect(self, cb):
        self.listeners.append(cb)

    def _changed(self, what: str):
        self.db.commit()
        for cb in list(self.listeners):
            cb(what)

    # --- thread state ---------------------------------------------------
    def get(self, site, board, thread_id) -> ThreadState | None:
        row = self.db.execute("SELECT * FROM thread_state WHERE site=? AND board=? AND thread_id=?",
                              (site, board, thread_id)).fetchone()
        return ThreadState(**dict(row)) if row else None

    def _upsert(self, site, board, thread_id, **fields):
        cols = ", ".join(fields)
        marks = ", ".join("?" for _ in fields)
        updates = ", ".join(f"{k}=excluded.{k}" for k in fields)
        self.db.execute(
            f"INSERT INTO thread_state (site, board, thread_id{', ' if fields else ''}{cols}) "
            f"VALUES (?, ?, ?{', ' if fields else ''}{marks}) "
            f"ON CONFLICT(site, board, thread_id) DO UPDATE SET {updates}" if fields else
            "INSERT OR IGNORE INTO thread_state (site, board, thread_id) VALUES (?, ?, ?)",
            (site, board, thread_id, *fields.values()))

    @staticmethod
    def _summary(site_obj, thread: Thread) -> dict:
        from .spans import plain_text
        op = thread.op
        excerpt = plain_text(site_obj.spans(op)).strip().replace("\n", " ")[:200] if site_obj else ""
        thumb = thread.attachments[0].thumbnail_url if thread.attachments else None
        return {"title": thread.title, "excerpt": excerpt, "thumb_url": thumb}

    def thread_opened(self, site_obj, thread: Thread, *, mark_seen: bool = True) -> ThreadState:
        """Called whenever the user loads a thread page."""
        st = self.get(site_obj.key, thread.board, thread.id)
        fields = self._summary(site_obj, thread)
        fields.update(opened_at=time.time(), in_history=1, post_count=len(thread.posts),
                      dead=1 if thread.is_archived else 0)
        if mark_seen:
            fields.update(last_seen_post=thread.posts[-1].id, unseen=0)
        if st is not None and st.saved_at:
            fields["data"] = json.dumps(thread_to_dict(thread))
        self._upsert(site_obj.key, thread.board, thread.id, **fields)
        self._changed("history")
        return self.get(site_obj.key, thread.board, thread.id)

    def mark_seen(self, site, board, thread_id, post_id):
        st = self.get(site, board, thread_id)
        if st and (st.last_seen_post or 0) < post_id:
            self._upsert(site, board, thread_id, last_seen_post=post_id, unseen=0)
            self._changed("watch")

    def mark_dead(self, site, board, thread_id):
        self._upsert(site, board, thread_id, dead=1)
        self._changed("watch")

    def history(self, limit=500) -> list[ThreadState]:
        rows = self.db.execute("SELECT * FROM thread_state WHERE in_history=1 AND opened_at IS NOT NULL "
                               "ORDER BY opened_at DESC LIMIT ?", (limit,))
        return [ThreadState(**dict(r)) for r in rows]

    def remove_from_history(self, site, board, thread_id):
        self._upsert(site, board, thread_id, in_history=0)
        self._changed("history")

    def clear_history(self) -> list[tuple]:
        """Empty the history; returns the keys so the change can be undone."""
        keys = [tuple(r) for r in self.db.execute(
            "SELECT site, board, thread_id FROM thread_state WHERE in_history=1")]
        self.db.execute("UPDATE thread_state SET in_history=0")
        self._changed("history")
        return keys

    def restore_history(self, keys):
        self.db.executemany("UPDATE thread_state SET in_history=1 WHERE site=? AND board=? AND thread_id=?", keys)
        self._changed("history")

    def restore_state(self, st: "ThreadState", what: str = "all"):
        """Put a thread's row back exactly as it was (undo)."""
        fields = {k: v for k, v in st.__dict__.items() if k not in ("site", "board", "thread_id")}
        self._upsert(st.site, st.board, st.thread_id, **fields)
        self._changed(what)

    def prune_history(self, days: int) -> int:
        """Drop history entries older than `days` (saved/watched threads stay)."""
        if not days or days <= 0:
            return 0
        import time
        cut = time.time() - days * 86400
        cur = self.db.execute("UPDATE thread_state SET in_history=0 WHERE in_history=1 AND opened_at < ?", (cut,))
        if cur.rowcount:
            self._changed("history")
        return cur.rowcount

    def history_count(self) -> int:
        return self.db.execute("SELECT COUNT(*) FROM thread_state WHERE in_history=1").fetchone()[0]

    # saved threads
    def set_saved(self, site_obj, thread: Thread, saved: bool):
        if saved:
            fields = self._summary(site_obj, thread)
            fields.update(saved_at=time.time(), data=json.dumps(thread_to_dict(thread)))
        else:
            fields = {"saved_at": None, "data": None}
        self._upsert(site_obj.key, thread.board, thread.id, **fields)
        self._changed("saved")

    def saved_threads(self) -> list[ThreadState]:
        rows = self.db.execute("SELECT * FROM thread_state WHERE saved_at IS NOT NULL ORDER BY saved_at DESC")
        return [ThreadState(**dict(r)) for r in rows]

    # watched threads
    def set_watched(self, site_obj, thread: Thread, watched: bool):
        fields = self._summary(site_obj, thread)
        fields["watched"] = 1 if watched else 0
        if watched:
            fields.update(last_seen_post=thread.posts[-1].id, post_count=len(thread.posts), unseen=0)
        self._upsert(site_obj.key, thread.board, thread.id, **fields)
        self._changed("watch")

    def watched(self) -> list[ThreadState]:
        rows = self.db.execute("SELECT * FROM thread_state WHERE watched=1 ORDER BY dead, unseen DESC, "
                               "opened_at DESC")
        return [ThreadState(**dict(r)) for r in rows]

    def set_unseen(self, site, board, thread_id, unseen: int, post_count: int):
        self._upsert(site, board, thread_id, unseen=unseen, post_count=post_count)
        self._changed("watch")

    def total_unseen(self) -> int:
        r = self.db.execute("SELECT COALESCE(SUM(unseen), 0) FROM thread_state WHERE watched=1").fetchone()
        return int(r[0])

    # hidden threads
    def set_thread_hidden(self, site, board, thread_id, hidden: bool):
        self._upsert(site, board, thread_id, hidden=1 if hidden else 0)
        self._changed("hidden")

    def hidden_threads(self, site, board) -> set[int]:
        rows = self.db.execute("SELECT thread_id FROM thread_state WHERE site=? AND board=? AND hidden=1",
                               (site, board))
        return {r[0] for r in rows}

    # --- posts ----------------------------------------------------------
    def set_post_saved(self, site, post: Post, saved: bool):
        if saved:
            self.db.execute("INSERT OR REPLACE INTO saved_post VALUES (?, ?, ?, ?, ?, ?)",
                            (site, post.board, post.thread_id, post.id, time.time(),
                             json.dumps(post_to_dict(post))))
        else:
            self.db.execute("DELETE FROM saved_post WHERE site=? AND board=? AND post_id=?",
                            (site, post.board, post.id))
        self._changed("saved")

    def is_post_saved(self, site, board, post_id) -> bool:
        return self.db.execute("SELECT 1 FROM saved_post WHERE site=? AND board=? AND post_id=?",
                               (site, board, post_id)).fetchone() is not None

    def saved_posts(self) -> list[tuple[str, Post, float]]:
        rows = self.db.execute("SELECT site, data, saved_at FROM saved_post ORDER BY saved_at DESC")
        return [(r["site"], post_from_dict(json.loads(r["data"])), r["saved_at"]) for r in rows]

    def set_post_hidden(self, site, board, thread_id, post_id, hidden: bool):
        if hidden:
            self.db.execute("INSERT OR IGNORE INTO hidden_post VALUES (?, ?, ?, ?)",
                            (site, board, thread_id, post_id))
        else:
            self.db.execute("DELETE FROM hidden_post WHERE site=? AND board=? AND post_id=?",
                            (site, board, post_id))
        self._changed("hidden")

    def hidden_posts(self, site, board, thread_id) -> set[int]:
        rows = self.db.execute("SELECT post_id FROM hidden_post WHERE site=? AND board=? AND thread_id=?",
                               (site, board, thread_id))
        return {r[0] for r in rows}

    # --- key/value (tabs etc.) -----------------------------------------
    def get_value(self, key, default=None):
        r = self.db.execute("SELECT value FROM kv WHERE key=?", (key,)).fetchone()
        return json.loads(r[0]) if r else default

    def set_value(self, key, value):
        self.db.execute("INSERT OR REPLACE INTO kv VALUES (?, ?)", (key, json.dumps(value)))
        self.db.commit()

    # --- board switcher -------------------------------------------------
    def cache_boards(self, site, boards):
        """Remember a site's board list so the switcher can search it offline."""
        self.set_value(f"boards:{site}", [dict(name=b.name, title=b.title, is_worksafe=b.is_worksafe)
                                          for b in boards])

    def cached_boards(self, site):
        from .models import Board
        return [Board(**d) for d in self.get_value(f"boards:{site}") or []]

    def board_opened(self, site, board):
        uses = self.get_value("board_uses") or {}
        key = f"{site}/{board}"
        uses[key] = uses.get(key, 0) + 1
        self.set_value("board_uses", uses)

    def board_uses(self) -> dict[tuple[str, str], int]:
        """How often each (site, board) was used: catalogs opened plus threads in the history."""
        out: dict[tuple[str, str], int] = {}
        for key, n in (self.get_value("board_uses") or {}).items():
            site, _, board = key.partition("/")
            out[(site, board)] = out.get((site, board), 0) + n
        for r in self.db.execute("SELECT site, board, COUNT(*) FROM thread_state WHERE in_history=1 "
                                 "AND opened_at IS NOT NULL GROUP BY site, board"):
            out[(r[0], r[1])] = out.get((r[0], r[1]), 0) + r[2]
        return out

    # --- your own posts ("(You)") ---------------------------------------
    def add_you(self, site, receipt):
        self.db.execute("INSERT OR REPLACE INTO you_post VALUES (?, ?, ?, ?, ?, ?)",
                        (site, receipt.board, receipt.thread_id, receipt.post_id, receipt.password, time.time()))
        self._changed("you")

    def you_ids(self, site, board, thread_id) -> set[int]:
        rows = self.db.execute("SELECT post_id FROM you_post WHERE site=? AND board=? AND thread_id=?",
                               (site, board, thread_id))
        return {r[0] for r in rows}

    def you_password(self, site, board, post_id) -> str:
        row = self.db.execute("SELECT password FROM you_post WHERE site=? AND board=? AND post_id=?",
                              (site, board, post_id)).fetchone()
        return row[0] if row and row[0] else ""

    def you_threads(self) -> list[tuple[str, str, int]]:
        return [tuple(r) for r in self.db.execute("SELECT DISTINCT site, board, thread_id FROM you_post")]

    # --- drafts ------------------------------------------------------------
    def save_draft(self, site, draft):
        key = (site, draft.board, draft.thread_id or 0)
        if not (draft.text.strip() or draft.subject.strip() or draft.files):
            self.db.execute("DELETE FROM draft WHERE site=? AND board=? AND thread_id=?", key)
        else:
            self.db.execute("INSERT OR REPLACE INTO draft VALUES (?, ?, ?, ?, ?)",
                            (*key, json.dumps(draft.to_dict()), time.time()))
        self.db.commit()

    def load_draft(self, site, board, thread_id):
        from .posting import DraftPost
        row = self.db.execute("SELECT data FROM draft WHERE site=? AND board=? AND thread_id=?",
                              (site, board, thread_id or 0)).fetchone()
        return DraftPost.from_dict(json.loads(row[0])) if row else None

    def clear_draft(self, site, board, thread_id):
        self.db.execute("DELETE FROM draft WHERE site=? AND board=? AND thread_id=?", (site, board, thread_id or 0))
        self.db.commit()
