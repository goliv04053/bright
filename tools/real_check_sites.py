#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Check against the real sites, without a window (run before tools/real_check_gui.py).

    python3 tools/real_check_sites.py . OUTDIR

1. Compares bright/data/sites.json with Chance's live list (api.chance.surf).
2. For every site Bright can open: its boards and the catalog of one board.
   Says OK, browser check (Cloudflare & co.), blocked, or the error.
3. Asks 4chan for one captcha (/po/) and reads it, without posting anything.
Writes OUTDIR/sites.json (results) and OUTDIR/captcha-* files. Prints text
only: no screenshots of the sites' content.
"""
import json
import os
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutTimeout

ROOT, OUT = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
os.makedirs(OUT, exist_ok=True)
sys.path.insert(0, ROOT)
os.environ.pop("BRIGHT_FIXTURES", None)

from bright import captcha4chan, net  # noqa: E402
from bright.posting import DraftPost  # noqa: E402
from bright.sites import BUILTIN_SITES, is_supported, known_sites, make_site  # noqa: E402

pool = ThreadPoolExecutor(max_workers=6)


def timed(fn, *a, limit=40):
    t = time.time()
    try:
        return pool.submit(fn, *a).result(timeout=limit), None, time.time() - t
    except FutTimeout:
        return None, "timeout", time.time() - t
    except Exception as e:  # noqa: BLE001
        return None, e, time.time() - t


def kind(err):
    if err is None:
        return "ok"
    if err == "timeout":
        return "timeout"
    if isinstance(err, net.Blocked):
        return "blocked"
    if isinstance(err, net.GatewayRequired):
        return "browser-check"
    return "error"


# --- 1. Chance's list ------------------------------------------------------------
print("== 1. Chance's site list", flush=True)
local = known_sites()
try:
    req = urllib.request.Request("https://api.chance.surf/preferences/sites",
                                 headers={"User-Agent": net.USER_AGENT})
    remote = json.loads(urllib.request.urlopen(req, timeout=30).read())
    if isinstance(remote, dict) and isinstance(remote.get("data"), dict):
        remote = remote["data"]          # the API now wraps the list in "data"
    remote = remote.get("sites", remote)
    remote.pop("testchan", None)
    with open(os.path.join(OUT, "chance-sites.json"), "w") as f:
        json.dump(remote, f, indent=1, ensure_ascii=False)
    added = sorted(set(remote) - set(local))
    removed = sorted(set(local) - set(remote))
    changed = sorted(k for k in set(local) & set(remote) if local[k] != remote[k])
    print("new in Chance:", added or "none")
    print("gone from Chance:", removed or "none")
    print("changed:", changed or "none")
    for k in changed:
        keys = sorted(x for x in set(local[k]) | set(remote[k]) if local[k].get(x) != remote[k].get(x))
        print(f"  {k}: {', '.join(keys)}")
except Exception as e:  # noqa: BLE001
    print("could not read Chance's list:", e)

# --- 2. every site -------------------------------------------------------------
print("\n== 2. Sites", flush=True)
results = {}
sites = {**local, **BUILTIN_SITES}
for key, data in sites.items():
    if not is_supported(data):
        print(f"{key:14} skipped (type {data.get('type')} not supported)")
        continue
    site = make_site(key, data)
    boards, err, took = timed(site.get_boards)
    r = {"type": data.get("type"), "boards": kind(err), "boards_s": round(took, 1)}
    if err is not None:
        r["error"] = f"{type(err).__name__}: {err}" if err != "timeout" else "timeout"
    else:
        r["n_boards"] = len(boards)
        pick = next((b for b in boards if getattr(b, "is_worksafe", True)), boards[0] if boards else None)
        if pick is not None:
            r["board"] = pick.name
            threads, err2, took2 = timed(site.get_catalog, pick.name)
            r["catalog"] = kind(err2)
            r["catalog_s"] = round(took2, 1)
            if err2 is not None:
                r["catalog_error"] = f"{type(err2).__name__}: {err2}" if err2 != "timeout" else "timeout"
            else:
                r["n_threads"] = len(threads)
    if "board" not in r and isinstance(err, net.GatewayRequired):
        r["board"] = (data.get("boards") or [{}])[0].get("name") if data.get("boards") else None
    results[key] = r
    line = f"{key:14} boards={r['boards']}"
    if "n_boards" in r:
        line += f" ({r['n_boards']})"
    if "catalog" in r:
        line += f" catalog /{r['board']}/={r['catalog']}"
        if "n_threads" in r:
            line += f" ({r['n_threads']} threads)"
    if r.get("error") or r.get("catalog_error"):
        line += f"  [{r.get('error') or r.get('catalog_error')}]"
    print(line, flush=True)
with open(os.path.join(OUT, "sites.json"), "w") as f:
    json.dump(results, f, indent=1)
counts = {}
for r in results.values():
    worst = r["boards"] if r["boards"] != "ok" else r.get("catalog", "ok")
    counts[worst] = counts.get(worst, 0) + 1
print("summary:", counts)

# --- 3a. 4chan's captcha (reading only) ------------------------------------------
print("\n== 3. 4chan captcha (no post is sent)", flush=True)
site = make_site("4chan", BUILTIN_SITES["4chan"])
req = site.captcha_request(DraftPost("po", None))
try:
    raw, _final = net.fetch(site.captcha_url("po"), headers={"Referer": site.web_url("po"), "Accept": "*/*"})
    open(os.path.join(OUT, "captcha-raw.html"), "wb").write(raw)
    print("raw page:", len(raw), "bytes; has the captcha data:", b"twister" in raw or raw.lstrip()[:1] == b"{")
except Exception as e:  # noqa: BLE001
    print("raw page:", type(e).__name__, e)
for attempt in (1, 2):
    try:
        ch, ticket = req.fetch(None)
        print("kind:", ch.kind, "| ttl:", ch.ttl, "| wait before another:",
              None if ch.try_again is None else round(ch.try_again - time.monotonic()),
              "| ticket:", "new" if ticket else ticket)
        if ch.fg:
            open(os.path.join(OUT, "captcha-fg.png"), "wb").write(ch.fg)
        if ch.bg:
            open(os.path.join(OUT, "captcha-bg.png"), "wb").write(ch.bg)
        for i, t in enumerate(ch.tasks):
            print(f"task {i + 1}: {t.question!r} ({len(t.choices)} choices)")
        break
    except captcha4chan.Cooldown as e:
        print("4chan says wait:", e, f"({e.seconds:.0f} s)")
        break
    except Exception as e:  # noqa: BLE001
        print(f"attempt {attempt}: {type(e).__name__}: {e}")
        body = getattr(e, "body", b"")
        if body:
            open(os.path.join(OUT, "captcha-error.html"), "wb").write(body[:200000])
        time.sleep(3)
print("done", flush=True)
