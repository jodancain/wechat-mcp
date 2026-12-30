"""Read application archives and explicit export folders without modifying the sources."""

import json
import sqlite3
import time
from collections import defaultdict
from contextlib import closing
from pathlib import Path

from . import content, media
from .migration import legacy_row
from .store import MAX_BYTES, field, ident
from .sync_video import fingerprint, safe_entry


def checkpoint(store, source, value=None):
    with store.connection() as db:
        db.execute(
            "CREATE TABLE IF NOT EXISTS sync_cursors(source TEXT PRIMARY KEY,state TEXT NOT NULL)"
        )
        if value is not None:
            db.execute(
                "INSERT OR REPLACE INTO sync_cursors VALUES(?,?)",
                (source, json.dumps(value)),
            )
            return
        row = db.execute(
            "SELECT state FROM sync_cursors WHERE source=?", (source,)
        ).fetchone()
        return json.loads(row[0]) if row else {}


def archive(store, path, since, limit=2000):
    """Use the app's integer sequence so delayed rows with the same timestamp survive."""
    source = Path(path).resolve(strict=True)
    if source == store.path.resolve() or not source.is_file():
        raise ValueError("Invalid archive source")
    scope = ident("archive", str(source), source.stat().st_ino, since)
    prev = checkpoint(store, scope)
    with closing(
        sqlite3.connect(source.as_uri() + "?mode=ro", uri=True, timeout=5)
    ) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA query_only=ON")
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("BEGIN")
        if not db.execute(
            "SELECT 1 FROM sqlite_master WHERE name='messages' AND type='table'"
        ).fetchone():
            raise ValueError("Expected a WeChatAI application archive")
        columns = {c[1] for c in db.execute("PRAGMA table_info(messages)")}
        if (
            not {
                "id",
                "sender",
                "is_sender",
                "talker",
                "create_time",
                "wechat_local_id",
                "type",
                "display_content",
                "content",
            }
            <= columns
        ):
            raise ValueError("Missing WeChatAI columns")
        maximum = db.execute("SELECT max(id) FROM messages").fetchone()[0] or 0
        last = prev.get("last", 0)
        if maximum < last:
            last = 0
        if last == maximum and prev.get("latest") is not None:
            return {"added": 0, "latest": prev["latest"], "more": False, "since": since}
        latest = db.execute("SELECT max(create_time) FROM messages").fetchone()[0] or 0
        records = db.execute(
            """SELECT id,sender,talker,is_sender,content,display_content,type,create_time
                       FROM messages WHERE id>? AND create_time>=? ORDER BY id LIMIT ?""",
            (last, since, limit + 1),
        ).fetchall()
    groups = defaultdict(list)
    for row in records[:limit]:
        groups[row["talker"]].append(legacy_row(row, row["talker"]))
    added = 0
    for talker, rows in groups.items():
        # Commit the cursor only after all imports. Replaying committed rows is idempotent.
        added += store.import_rows(talker, talker, rows)["added"]
    more = len(records) > limit
    checkpoint(
        store,
        scope,
        {"last": records[limit - 1]["id"] if more else maximum, "latest": latest},
    )
    return {"added": added, "latest": latest, "more": more, "since": since}


def stream(store, path, since):
    """Consume complete newline-terminated UTF-8 records. Never skip a broken row."""
    s = path.stat()
    scope = ident("stream", str(path), s.st_dev, s.st_ino, since)
    previous = checkpoint(store, scope)
    offset = previous.get("offset", 0)
    if offset > s.st_size:
        offset = 0
    added = 0
    with path.open("rb") as f:
        f.seek(offset)
        for _ in range(200):
            raw = f.readline(1_000_001)
            if len(raw) > 1_000_000:
                raise ValueError("Oversized event")
            if not raw.endswith(b"\n"):
                break
            event = json.loads(raw.decode("utf-8-sig"))
            if not isinstance(event, dict):
                raise ValueError("Expected a JSON object")
            ts = event.get("timestamp")
            if type(ts) is not int or not 0 <= ts <= 253402300799:
                raise ValueError("Invalid event time")
            if ts >= since:
                if "category" in event:
                    added += content.save(store, event)["added"]
                else:
                    chat = field(event.get("chat_id"), "chat ID")
                    field(event.get("platformMessageId"), "platformMessageId")
                    added += store.import_rows(
                        chat, event.get("chat_name") or chat, [event]
                    )["added"]
            offset = f.tell()
            checkpoint(store, scope, {"offset": offset})
        return {"added": added, "more": offset < s.st_size}


def import_export(store, path, since):
    if path.stat().st_size > MAX_BYTES:
        raise ValueError("Split exports larger than 32 MiB")
    raw = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(raw, dict) or not isinstance(raw.get("meta"), dict):
        raise ValueError("Expected ChatLab export")
    meta = raw["meta"]
    chat = meta.get("groupId") or meta.get("contactId") or raw.get("chat_id")
    if not chat:
        raise ValueError("Provide a stable chat_id for private messages")
    return store.import_file(path, chat, since=since)


def inbox(store, folder, since, *, settle=3, videos=False, samples=4, asr=True):
    """Read only files in the explicitly named category subdirectories."""
    root = Path(folder).resolve(strict=True)
    if not root.is_dir():
        raise ValueError("Missing inbox")
    added = failed = waiting = 0
    for kind in ["chats", *content.LABELS]:
        directory = root / kind
        if not directory.exists() or not safe_entry(directory, True):
            continue
        for path in sorted(directory.iterdir()):
            ext = path.suffix.lower()
            if path.name.startswith(".") or (ext in media.VIDEO) != videos:
                continue
            if ext not in media.VIDEO | media.IMAGE | {
                ".json",
                ".xml",
                ".htm",
                ".html",
                ".txt",
                ".jsonl",
            }:
                continue
            try:
                if not safe_entry(path):
                    raise ValueError("Unsafe input")
                if ext == ".jsonl":
                    result = stream(store, path, since)
                    added += result["added"]
                    waiting += int(result["more"])
                    continue
                if path.stat().st_mtime + settle > time.time():
                    waiting += 1
                    continue
                token = ident("file", str(path), since)
                before = fingerprint(path)
                if checkpoint(store, token).get("fingerprint") == before:
                    continue
                if kind == "chats":
                    if ext != ".json":
                        raise ValueError("Expected a chat export")
                    result = import_export(store, path, since)
                else:
                    result = media.ingest_file(
                        store, path, kind, samples=samples, asr=asr
                    )
                added += result["added"]
                if fingerprint(path) == before:
                    checkpoint(store, token, {"fingerprint": before})
                else:
                    waiting += 1
            except (
                OSError,
                ValueError,
                TypeError,
                AttributeError,
                KeyError,
                RecursionError,
                sqlite3.Error,
            ):
                failed += 1
    return {"added": added, "failed": failed, "waiting": waiting}
