"""Incremental local video inventory with a separate, restartable media queue."""

import json
import re
import stat
import time
from pathlib import Path

from . import content, media
from .store import ident


def safe_entry(p, directory=False):
    """Exclude linked paths and Windows junctions in watched directories."""
    s = p.lstat()
    if getattr(s, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        return False
    return (
        stat.S_ISDIR(s.st_mode)
        if directory
        else stat.S_ISREG(s.st_mode) and s.st_nlink == 1
    )


def fingerprint(path):
    s = path.stat()
    return f"{s.st_size}:{s.st_mtime_ns}:{s.st_ctime_ns}"


def candidates(root, since):
    root = Path(root).resolve(strict=True)
    groups = {}
    for month in sorted(root.iterdir(), reverse=True):
        if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", month.name) or not safe_entry(
            month, True
        ):
            continue
        for p in sorted(month.iterdir(), reverse=True):
            if p.suffix.lower() != ".mp4":
                continue
            s = p.lstat()
            if (
                not stat.S_ISREG(s.st_mode)
                or getattr(s, "st_file_attributes", 0)
                & stat.FILE_ATTRIBUTE_REPARSE_POINT
                or s.st_mtime < since
            ):
                continue
            if s.st_nlink == 1:
                yield p
            else:
                groups.setdefault((s.st_dev, s.st_ino), []).append(p)
    # WeChat sometimes keeps identical linked copies. Only accept complete
    # link groups contained in the configured month folders, once per file.
    for group in groups.values():
        if len(group) == group[0].lstat().st_nlink:
            yield min(group)


def setup(store):
    with store.connection() as db:
        db.execute("""CREATE TABLE IF NOT EXISTS sync_videos(
            token TEXT PRIMARY KEY, fingerprint TEXT NOT NULL, id TEXT REFERENCES content_items(id) ON DELETE CASCADE,
            attempts INTEGER NOT NULL, retry INTEGER NOT NULL)""")


def catalog(store, p, before):
    stamp = int(p.stat().st_mtime)
    data = media.inspect_video(p, metadata_only=True)
    if p.is_symlink() or fingerprint(p) != before:
        raise ValueError("File changed during inventory")
    with store.connection() as db:
        found = db.execute(
            """SELECT id FROM content_items WHERE category='video'
            AND json_extract(details,'$.sha256')=? LIMIT 1""",
            (data["sha256"],),
        ).fetchone()
    if found:
        return found[0], False
    data.update(timestamp=stamp, time_basis="file_modified")
    result = content.save(store, data, "video_pending")
    return result["ids"][0], bool(result["added"])


def scan(store, root, since, *, settle=5):
    setup(store)
    added = existing = failed = waiting = 0
    with store.connection() as db:
        known = {r["token"]: r for r in db.execute("SELECT * FROM sync_videos")}
    now = time.time()
    for p in candidates(root, since):
        token = ident(str(p))
        before = fingerprint(p)
        if p.stat().st_mtime + settle > now:
            waiting += 1
            continue
        prev = known.get(token)
        unchanged = prev and prev["fingerprint"] == before
        if unchanged and prev["id"]:
            existing += 1
            continue
        if unchanged and prev["retry"] > now:
            failed += 1
            continue
        try:
            key, new = catalog(store, p, before)
            if p.is_symlink() or fingerprint(p) != before:
                waiting += 1
                continue
            attempts = retry = 0
            added += int(new)
            existing += int(not new)
        except (ValueError, OSError, KeyError):
            key = None
            attempts = prev["attempts"] + 1 if unchanged else 1
            retry = now + min(3600, 30 * 2 ** min(attempts, 7))
            failed += 1
        with store.connection() as db:
            db.execute(
                "INSERT OR REPLACE INTO sync_videos VALUES(?,?,?,?,?)",
                (token, before, key, attempts, retry),
            )
    return dict(added=added, existing=existing, failed=failed, waiting=waiting)


def enrich(store, path, key, *, samples=4, asr=True):
    old = content.lookup(store, key)
    if old["coverage"] != "video_pending":
        return False
    images = []
    data = media.inspect_video(
        path, title=old["title"], samples=samples, asr=asr, images=images
    )
    if data["sha256"] != old["sha256"]:
        raise ValueError("The indexed media file changed")
    data.update(timestamp=old["timestamp"], time_basis="file_modified")
    item = content.normalize(data, "video_sample")
    with store.connection() as db:
        if not db.execute(
            """UPDATE content_items SET coverage='video_sample',details=?
                WHERE id=? AND coverage='video_pending'""",
            (json.dumps(item, ensure_ascii=False), key),
        ).rowcount:
            return False
        db.execute("UPDATE messages SET body=? WHERE id=?", (content.body(item), key))
        db.executemany(
            "INSERT INTO content_frames VALUES(?,?,?)",
            [(key, n, b) for n, b in enumerate(images)],
        )
        db.execute("UPDATE sync_videos SET attempts=0,retry=0 WHERE id=?", (key,))
    return True


def work(store, root, since, *, samples=4, asr=True, worker=0, workers=1):
    """Process one item so a slow video never blocks the archive or UI poller."""
    setup(store)
    with store.connection() as db:
        queue = db.execute(
            """SELECT v.* FROM sync_videos v JOIN content_items c USING(id)
            JOIN messages m USING(id) WHERE c.coverage='video_pending' AND v.retry<=?
            ORDER BY m.ts DESC""",
            (int(time.time()),),
        ).fetchall()
    queue = [r for r in queue if int(r["id"][:8], 16) % workers == worker]
    if not queue:
        return {"processed": 0}
    paths = {ident(str(p)): p for p in candidates(root, since)}
    for job in queue:
        p = paths.get(job["token"])
        if p is None or fingerprint(p) != job["fingerprint"]:
            continue
        try:
            return {
                "processed": int(enrich(store, p, job["id"], samples=samples, asr=asr))
            }
        except (OSError, ValueError, KeyError):
            with store.connection() as db:
                db.execute(
                    "UPDATE sync_videos SET attempts=attempts+1,retry=? WHERE token=?",
                    (int(time.time()) + 1800, job["token"]),
                )
            return {"processed": 0, "failed": 1}
    return {"processed": 0, "missing": len(queue)}
