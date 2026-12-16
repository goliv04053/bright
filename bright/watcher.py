# SPDX-License-Identifier: GPL-3.0-or-later
"""Thread watcher (lib/services/thread_watcher.dart): periodically reloads
watched threads, counts new posts and sends a GNOME notification."""
from __future__ import annotations

import gi

gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib  # noqa: E402

from . import net  # noqa: E402
from .i18n import _, ngettext  # noqa: E402
from .sites import UnsupportedSite, make_site  # noqa: E402


class ThreadWatcher:
    def __init__(self, app, settings, storage):
        self.app = app
        self.settings = settings
        self.storage = storage
        self._timer = None
        self._busy = False
        self.on_update = None        # callback() after each round

    @property
    def interval_minutes(self) -> int:
        return int(self.settings.data.get("watch_interval_minutes", 5))

    def start(self):
        self.stop()
        self._timer = GLib.timeout_add_seconds(max(60, self.interval_minutes * 60), self._tick)
        GLib.timeout_add_seconds(15, lambda: (self.check_now(), False)[1])

    def stop(self):
        if self._timer:
            GLib.source_remove(self._timer)
            self._timer = None

    def _tick(self):
        self.check_now()
        return True

    def check_now(self):
        if self._busy:
            return
        items = [w for w in self.storage.watched() if not w.dead]
        if not items:
            return
        self._busy = True
        jobs = []
        for w in items:
            data = self.settings["sites"].get(w.site)
            if data is None:
                continue
            try:
                site = make_site(w.site, data)
            except UnsupportedSite:
                continue
            jobs.append((w, site))

        def work():
            out = []
            for w, site in jobs:
                try:
                    out.append((w, site, site.get_thread(w.board, w.thread_id), None))
                except Exception as e:  # noqa: BLE001
                    out.append((w, site, None, e))
            return out

        net.submit(work, callback=self._done, error=lambda e: setattr(self, "_busy", False))

    def _done(self, results):
        self._busy = False
        news = []
        for w, site, thread, err in results:
            if err is not None:
                if isinstance(err, net.HTTPError) and err.status == 404:
                    self.storage.mark_dead(w.site, w.board, w.thread_id)
                continue
            last = w.last_seen_post or 0
            unseen = sum(1 for p in thread.posts if p.id > last)
            if thread.is_archived:
                self.storage.mark_dead(w.site, w.board, w.thread_id)
            if unseen > w.unseen:
                you = self.storage.you_ids(w.site, w.board, w.thread_id)
                seen_before = sorted(p.id for p in thread.posts if p.id > last)[:w.unseen]
                fresh = [p for p in thread.posts if p.id > last and p.id not in seen_before]
                to_you = sum(1 for p in fresh if you & set(p.quotes))
                news.append((site, thread, unseen - w.unseen, to_you))
            if unseen != w.unseen or len(thread.posts) != w.post_count:
                self.storage.set_unseen(w.site, w.board, w.thread_id, unseen, len(thread.posts))
        if news and self.settings.data.get("watch_notifications", True):
            self._notify(news)
        if self.on_update:
            self.on_update()

    def _notify(self, news):
        total = sum(n for _, _, n, _ in news)
        you = sum(y for *_, y in news)
        if len(news) == 1:
            site, thread, n, y = news[0]
            board = site.format_board(thread.board)
            title = ngettext("{n} new post in {board}", "{n} new posts in {board}", n).format(n=n, board=board)
            if y:
                title = ngettext("{n} reply to you in {board}", "{n} replies to you in {board}", y).format(n=y, board=board)
            body = thread.title or _("Thread {id}").format(id=thread.id)
            target = GLib.Variant("(ssx)", (site.key, thread.board, thread.id))
        else:
            title = ngettext("{n} new posts in {count} watched thread", "{n} new posts in {count} watched threads",
                             len(news)).format(n=total, count=len(news))
            if you:
                title += " " + _("({n} for you)").format(n=you)
            body = ", ".join((t.title or str(t.id)) for _, t, _, _ in news[:3])
            target = GLib.Variant("(ssx)", ("", "", 0))
        n = Gio.Notification.new(title)
        n.set_body(body)
        n.set_default_action_and_target("app.open-thread", target)
        self.app.send_notification("bright-watcher", n)
