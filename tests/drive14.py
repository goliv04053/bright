#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tree mode: a thread shown as a tree, a collapsed branch, the Thread Layout
preferences and collapsing a Reddit comment.

BRIGHT_LANG=pt_BR BRIGHT_FIXTURES=/tmp/fx xvfb-run -s '-screen 0 1400x900x24' python3 tests/drive14.py OUTDIR
Needs tests/make_fixtures.py and tests/make_more_fixtures.py in the same folder.
"""
import os
import sys
import traceback

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import gi  # noqa: E402

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, GLib, Graphene  # noqa: E402

import drive  # noqa: E402
from bright.app import BrightApp  # noqa: E402
from bright.i18n import _  # noqa: E402

errors = []


def main():
    app = BrightApp()
    steps = []
    state = {}

    def step(delay, fn):
        steps.append((delay, fn))

    def run_steps(i=0):
        if i >= len(steps):
            app.quit()
            return False
        delay, fn = steps[i]

        def go():
            try:
                fn()
            except Exception:  # noqa: BLE001
                traceback.print_exc()
                errors.append(i)
            run_steps(i + 1)
            return False
        GLib.timeout_add(delay, go)
        return False

    def expect(cond, msg):
        if not cond:
            print("FAIL", msg, flush=True)
            errors.append(msg)

    def page():
        return app.window.nav.get_visible_page()

    def rows():
        st = page().store
        return [st.get_item(i) for i in range(st.get_n_items())]

    def on_activate(_a):
        w = app.window
        w.set_default_size(1300, 850)
        step(1500, lambda: w.open_board("tech"))

        def open_thread():
            cat = page()
            t = max(cat.threads[1:], key=lambda t: t.reply_count)
            state["tid"] = t.id
            print("thread", t.id, t.reply_count, flush=True)
            w.open_thread(w.site, "tech", t.id, preview=t)
        step(1500, open_thread)

        def linear():
            rs = rows()
            expect(all(b.row is None for b in rs), "linear by default")
            state["n_linear"] = len(rs)
        step(2000, linear)

        def to_tree():
            page().activate_action("thread.tree", None)
        step(100, to_tree)

        def tree_on():
            rs = rows()
            depths = [b.row.depth for b in rs if b.row]
            print("tree rows", len(rs), "max depth", max(depths), flush=True)
            expect(all(b.row is not None for b in rs), "rows carry tree info")
            expect(max(depths) >= 1, "some replies are nested")
            expect(len(rs) >= state["n_linear"], "posts quoting two posts show twice")
        step(600, tree_on)
        step(600, lambda: drive.shot(w, "100-arvore"))

        def collapse():
            rs = rows()
            target = next(b.row for b in rs if b.row and b.row.n_children and b.row.depth == 0
                          and b.row.post.id != page().thread.id)
            state["path"] = target.path
            state["before"] = len(rs)
            state["hidden"] = target.n_descendants
            page().toggle_collapse(target.path)
        step(100, collapse)

        def collapsed():
            rs = rows()
            expect(len(rs) == state["before"] - state["hidden"], "collapsing removes the branch")
            row = next(b.row for b in rs if b.row and b.row.path == state["path"])
            expect(row.collapsed, "row marked collapsed")
        step(500, collapsed)
        step(300, lambda: drive.shot(w, "101-arvore-recolhida"))

        def persisted():
            key = f"tree:examplechan/tech/{state['tid']}"
            saved = w.storage.get_value(key)
            print("saved", saved, flush=True)
            expect(saved and saved["tree"] and list(state["path"]) in saved["collapsed"], "tree state saved")
            page().toggle_collapse(state["path"])
        step(100, persisted)
        step(400, lambda: expect(len(rows()) == state["before"], "expanding brings the branch back"))

        def scroll_hidden():
            # a post inside a collapsed branch is revealed when you go to it
            rs = rows()
            target = next(b.row for b in rs if b.row and b.row.n_children and b.row.depth == 0
                          and b.row.post.id != page().thread.id)
            child = rows()[[b.row.path for b in rs].index(target.path) + 1].value.id
            page().toggle_collapse(target.path)
            page().scroll_to_post(child)
            expect(page()._store_index(child) is not None, "go to a hidden post expands its branch")
        step(300, scroll_hidden)

        def prefs():
            from bright.ui.preferences import PreferencesDialog
            d = PreferencesDialog(w)
            d.present(w)
            state["prefs"] = d
            d.set_visible_page(d.appearance)
        step(600, prefs)

        def scroll_prefs():
            d = state["prefs"]
            pg = d.get_visible_page()
            print("prefs page:", pg.get_title(), flush=True)
            sw = pg.get_first_child()
            while sw is not None and not hasattr(sw, "get_vadjustment"):
                sw = sw.get_first_child()
            group = None
            stack = [pg]
            while stack:
                x = stack.pop()
                if isinstance(x, Adw.PreferencesGroup) and x.get_title() == _("Thread Layout"):
                    group = x
                    break
                c = x.get_first_child()
                while c is not None:
                    stack.append(c)
                    c = c.get_next_sibling()
            expect(group is not None, "Thread Layout group is on the Appearance page")
            if sw is not None and group is not None:
                ok, pt = group.compute_point(sw.get_child(), Graphene.Point())
                adj = sw.get_vadjustment()
                adj.set_value(min(pt.y - 12, adj.get_upper() - adj.get_page_size()))
        step(800, scroll_prefs)
        step(600, lambda: drive.shot(w, "102-preferencias-arvore"))
        step(100, lambda: state["prefs"].close())

        def reddit():
            w.settings.add_site("reddit", {"type": "reddit", "name": "Reddit"})
            w.reload_sites(open_last_board=False)
            w.go_to_board("reddit", "gnome")
        step(500, reddit)
        step(1500, lambda: w.open_thread(w.site, "gnome", int("abc12", 36)))

        def reddit_tree():
            rs = rows()
            expect(all(b.row is not None for b in rs), "Reddit threads are always trees")
            target = next((b.row for b in rs if b.row and b.row.n_children and b.row.depth == 0
                           and b.row.post.id != page().thread.id), None)
            expect(target is not None, "a Reddit comment with replies")
            if target:
                page().toggle_collapse(target.path)
        step(2000, reddit_tree)
        step(500, lambda: drive.shot(w, "103-reddit-recolhido"))
        run_steps()

    app.connect_after("activate", on_activate)
    app.run([sys.argv[0]])
    print("ERRORS", errors)
    return 1 if errors else 0


if __name__ == "__main__":
    drive.OUT = sys.argv[1] if len(sys.argv) > 1 else "/tmp/shots14"
    os.makedirs(drive.OUT, exist_ok=True)
    sys.exit(main())
