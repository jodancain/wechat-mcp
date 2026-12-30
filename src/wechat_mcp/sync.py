"""Opt-in local synchronization daemon. Only the CLI controls monitored sources."""

import json
import os
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import content, sync_inputs, sync_video

SCHEMA = """
CREATE TABLE IF NOT EXISTS sync_control(
 id INTEGER PRIMARY KEY CHECK(id=1), owner TEXT, beat INTEGER, stop INTEGER,
 interval INTEGER,since INTEGER);
CREATE TABLE IF NOT EXISTS sync_runs(
 lane TEXT PRIMARY KEY, observed INTEGER, state TEXT, summary TEXT, added INTEGER);
"""


def config(path):
    cfg = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    if not isinstance(cfg, dict) or not any(
        cfg.get(k) for k in ("inbox", "archive", "video_dir", "windows")
    ):
        raise ValueError("Choose one or more local sources")
    for name, default, low, high in (
        ("interval", 10, 2, 3600),
        ("since", 0, 0, 253402300799),
        ("samples", 4, 1, 12),
        ("workers", 1, 1, 3),
    ):
        v = cfg.setdefault(name, default)
        if type(v) is not int or not low <= v <= high:
            raise ValueError("Invalid " + name)
    if type(cfg.setdefault("transcribe", True)) is not bool:
        raise ValueError("Invalid transcribe")
    for key in ("inbox", "archive", "video_dir"):
        p = cfg.get(key)
        if p is not None and (
            not isinstance(p, str)
            or not Path(p).is_absolute()
            or p.startswith(("\\\\", "//"))
        ):
            raise ValueError("Supply absolute local paths")
    if cfg.get("windows"):
        if os.name != "nt" or not os.getenv("WECHAT_MCP_WINDOW_EXE"):
            raise ValueError("Configure approved Windows executable paths")
        from .visible import crop_bounds

        seen = set()
        for rule in cfg["windows"]:
            if (
                not isinstance(rule, dict)
                or not isinstance(rule.get("title"), str)
                or not rule["title"].strip()
                or rule["title"] in seen
            ):
                raise ValueError("Use unique exact window titles")
            seen.add(rule["title"])
            if rule.get("kind") == "chat":
                size = rule.get("size")
                if (
                    not isinstance(size, list)
                    or len(size) != 2
                    or any(type(n) is not int or n < 100 for n in size)
                ):
                    raise ValueError("Chat capture requires the calibrated crop size")
            else:
                content.category(rule.get("kind"))
            crop_bounds(rule.get("region", ""), 100, 100)
    return cfg


def status(store):
    with store.connection() as db:
        db.executescript(SCHEMA)
        ctl = db.execute("SELECT beat,stop,interval,since FROM sync_control").fetchone()
        lanes = {
            r["lane"]: {
                "checked": r["observed"],
                "state": r["state"],
                "total_added": r["added"],
                **json.loads(r["summary"]),
            }
            for r in db.execute("SELECT * FROM sync_runs")
        }
        pending = db.execute(
            "SELECT count(*) FROM content_items WHERE coverage='video_pending'"
        ).fetchone()[0]
        chats = db.execute("""SELECT count(*), max(ts) FROM messages
            WHERE chat NOT LIKE 'content:%' AND chat NOT LIKE 'visible:%'""").fetchone()
        excerpts = db.execute(
            "SELECT count(*) FROM messages WHERE chat LIKE 'visible:%'"
        ).fetchone()[0]
    running = bool(ctl and not ctl["stop"] and int(time.time()) - ctl["beat"] < 30)
    return {
        "running": running,
        "heartbeat": ctl["beat"] if ctl else None,
        "since": ctl["since"] if ctl else None,
        "interval": ctl["interval"] if ctl else None,
        "lanes": lanes,
        "pending_videos": pending,
        "chat_records": chats[0],
        "latest_chat_timestamp": chats[1],
        "visible_excerpts": excerpts,
        "counts": content.overview(store),
    }


def stop(store):
    with store.connection() as db:
        db.executescript(SCHEMA)
        db.execute("UPDATE sync_control SET stop=1")
    return {"stop_requested": True}


def claim(store, cfg):
    key = uuid.uuid4().hex
    now = int(time.time())
    with store.connection() as db:
        db.executescript(SCHEMA)
        db.execute("BEGIN IMMEDIATE")
        prev = db.execute("SELECT * FROM sync_control WHERE id=1").fetchone()
        if prev and prev["owner"] and now - prev["beat"] < 30:
            raise ValueError("A sync process already owns this database")
        db.execute(
            "INSERT OR REPLACE INTO sync_control VALUES(1,?,?,0,?,?)",
            (key, now, cfg["interval"], cfg["since"]),
        )
        db.execute("DELETE FROM sync_runs")
    return key


def heartbeat(store, key):
    with store.connection() as db:
        return bool(
            db.execute(
                "UPDATE sync_control SET beat=? WHERE owner=? AND stop=0",
                (int(time.time()), key),
            ).rowcount
        )


def jobs(store, cfg):
    options = dict(asr=cfg["transcribe"], samples=cfg["samples"])
    since = cfg["since"]
    tasks = {}
    if cfg.get("archive"):
        tasks["archive"] = lambda: sync_inputs.archive(store, cfg["archive"], since)
    if cfg.get("inbox"):
        tasks["inbox"] = lambda: sync_inputs.inbox(store, cfg["inbox"], since)
        tasks["inbox_media"] = lambda: sync_inputs.inbox(
            store, cfg["inbox"], since, videos=True, **options
        )
    if cfg.get("video_dir"):
        tasks["videos"] = lambda: sync_video.scan(store, cfg["video_dir"], since)
        from functools import partial

        workers = cfg.get("workers", 1)
        for n in range(workers):
            lane = "analysis" if not n else f"analysis_{n + 1}"
            tasks[lane] = partial(
                sync_video.work,
                store,
                cfg["video_dir"],
                since,
                worker=n,
                workers=workers,
                **options,
            )
    if cfg.get("windows"):
        from .sync_visible import poll

        cache = {}
        tasks["foreground"] = lambda: poll(store, cfg["windows"], cache)
    return tasks


def execute(store, key, lane, fn):
    try:
        result = fn()
        state = result.pop(
            "state",
            "partial" if result.get("failed") or result.get("missing") else "ok",
        )
    except Exception as exc:
        # Never emit paths, source content, window titles or raw exception messages.
        state = "error"
        result = {"error": type(exc).__name__}
    with store.connection() as db:
        db.execute(
            """INSERT INTO sync_runs SELECT ?,?,?,?,? WHERE EXISTS(
                SELECT 1 FROM sync_control WHERE owner=?)
            ON CONFLICT(lane) DO UPDATE SET observed=excluded.observed,state=excluded.state,
            summary=excluded.summary,added=sync_runs.added+excluded.added""",
            (
                lane,
                int(time.time()),
                state,
                json.dumps(result),
                result.get("added", result.get("processed", 0)),
                key,
            ),
        )
    return result


def run(store, cfg, once=False):
    tasks = jobs(store, cfg)
    key = claim(store, cfg)
    event = threading.Event()
    finished = threading.Event()

    def keep_alive():
        try:
            while not finished.wait(1):
                if not heartbeat(store, key):
                    event.set()
                    # A decoder may still be draining. Retain the lease until all jobs exit.
                    with store.connection() as db:
                        db.execute(
                            "UPDATE sync_control SET beat=? WHERE owner=?",
                            (int(time.time()), key),
                        )
        finally:
            event.set()

    monitor = threading.Thread(target=keep_alive, daemon=True)
    monitor.start()

    def loop(lane, fn):
        while not event.is_set():
            result = execute(store, key, lane, fn)
            if once:
                break
            busy = result.get("processed") or (lane == "archive" and result.get("more"))
            event.wait(0.25 if busy else cfg["interval"])

    try:
        if once:
            for name, fn in tasks.items():
                loop(name, fn)
        else:
            pool = ThreadPoolExecutor(max_workers=len(tasks))
            try:
                futures = [pool.submit(loop, name, fn) for name, fn in tasks.items()]
                while not event.wait(1):
                    for f in futures:
                        if f.done():
                            f.result()
            finally:
                event.set()
                pool.shutdown(wait=True)
    finally:
        event.set()
        finished.set()
        monitor.join()
        with store.connection() as db:
            db.execute("UPDATE sync_control SET owner='',stop=1 WHERE owner=?", (key,))
    return status(store)
