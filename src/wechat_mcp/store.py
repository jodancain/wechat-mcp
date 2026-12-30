"""Atomic import and evidence queries for user-selected ChatLab exports."""

import hashlib
import json
import os
import sqlite3
import time
from collections import Counter
from contextlib import contextmanager
from datetime import date, datetime, timezone
from pathlib import Path

MAX_BYTES = 32 * 1024 * 1024
SCHEMA = """
CREATE TABLE IF NOT EXISTS chats(id TEXT PRIMARY KEY, name TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS messages(
 id TEXT PRIMARY KEY, chat TEXT NOT NULL REFERENCES chats(id), ts INTEGER NOT NULL,
 sender TEXT NOT NULL, author TEXT NOT NULL, kind INTEGER NOT NULL, body TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS messages_chat_date ON messages(chat,ts,id);
CREATE INDEX IF NOT EXISTS messages_date ON messages(ts,id);
"""


def home_db():
    override = os.environ.get("WECHAT_MCP_DB")
    return (
        Path(override) if override else Path.home() / ".wechat-mcp" / "records.sqlite3"
    )


def ident(*values):
    packed = json.dumps(values, ensure_ascii=False, separators=(",", ":")).encode()
    return hashlib.sha256(packed).hexdigest()


def field(value, label, limit=512):
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ValueError(f"Invalid {label}")
    return value


def page_size(limit):
    if not 1 <= limit <= 200:
        raise ValueError("limit must be between 1 and 200")
    return limit


class Store:
    def __init__(self, path=None):
        self.path = Path(path) if path is not None else home_db()
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        from .content import SCHEMA as content_schema

        with self.connection() as db:
            db.executescript(SCHEMA + content_schema)

    @contextmanager
    def connection(self):
        db = sqlite3.connect(self.path, timeout=15)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        try:
            with db:
                yield db
        finally:
            db.close()

    def import_file(self, path, alias=None, *, since=None):
        with Path(path).open("rb") as stream:
            content = stream.read(MAX_BYTES + 1)
        if len(content) > MAX_BYTES:
            raise ValueError("Split exports larger than 32 MiB")
        data = json.loads(content.decode("utf-8-sig"))
        if (
            not isinstance(data, dict)
            or not isinstance(data.get("chatlab"), dict)
            or data["chatlab"].get("version") != "0.0.2"
        ):
            raise ValueError("Expected a ChatLab 0.0.2 JSON export")
        meta = data.get("meta")
        if (
            not isinstance(meta, dict)
            or meta.get("type") not in ("group", "private")
            or meta.get("platform") not in ("wechat", "weixin")
        ):
            raise ValueError("Expected WeChat group or private chat metadata")
        name = field(meta.get("name"), "chat name")
        # Display names can collide. A user-supplied stable key is required without a group ID.
        chat = field(
            alias or meta.get("groupId"), "chat ID (use --chat-id for private chats)"
        )
        rows = data.get("messages")
        if not isinstance(rows, list):
            raise ValueError("messages must be an array")
        if since is not None:
            if any(
                not isinstance(row, dict) or type(row.get("timestamp")) is not int
                for row in rows
            ):
                raise ValueError("Invalid message timestamp")
            rows = [row for row in rows if row["timestamp"] >= since]
            if not rows:
                return {"chat": chat, "name": name, "added": 0, "existing": 0}
        return self.import_rows(chat, name, rows)

    def import_rows(self, chat, name, rows):
        from .content import from_message, insert

        field(chat, "chat ID")
        field(name, "chat name")
        occurrences = Counter()
        added = 0
        total = 0
        with self.connection() as db:
            db.execute(
                "INSERT INTO chats VALUES(?,?) ON CONFLICT(id) DO UPDATE SET name=excluded.name",
                (chat, name),
            )
            for row in rows:
                total += 1
                if not isinstance(row, dict):
                    raise ValueError("Invalid message")
                sender = field(row.get("sender"), "sender")
                author = field(
                    row.get("groupNickname") or row.get("accountName") or sender,
                    "author",
                )
                ts, kind, body = (
                    row.get("timestamp"),
                    row.get("type"),
                    row.get("content"),
                )
                if (
                    type(ts) is not int
                    or not 0 <= ts <= 253402300799
                    or type(kind) is not int
                ):
                    raise ValueError("Invalid timestamp or message type")
                if body is None:
                    body = ""
                if not isinstance(body, str) or len(body) > 100_000:
                    raise ValueError("Invalid message text")
                native = row.get("platformMessageId")
                if native is not None:
                    key = ident(chat, "platform", field(native, "platformMessageId"))
                else:
                    base = ident(chat, sender, ts, kind, body)
                    occurrences[base] += 1
                    key = ident(base, occurrences[base])
                typed = from_message(row)
                count = db.execute(
                    "INSERT INTO messages VALUES(?,?,?,?,?,?,?) ON CONFLICT(id) DO NOTHING",
                    (key, chat, ts, sender, author, kind, body),
                ).rowcount
                added += count
                if typed and (
                    count
                    or db.execute(
                        "SELECT 1 FROM messages WHERE id=? AND body=? AND ts=? AND sender=?",
                        (key, body, ts, sender),
                    ).fetchone()
                ):
                    insert(db, typed, key, from_chat=True)
        return {
            "chat": chat,
            "name": name,
            "added": added,
            "existing": total - added,
        }

    def stats(self):
        with self.connection() as db:
            return dict(
                db.execute(
                    "SELECT (SELECT count(*) FROM chats) AS chats, count(*) AS messages FROM messages"
                ).fetchone()
            )

    def chats(self, search="", limit=100, page=1, *, with_more=False):
        limit = page_size(limit)
        if not 1 <= page <= 100000:
            raise ValueError("Invalid page")
        with self.connection() as db:
            rows = db.execute(
                """SELECT c.id,c.name,count(m.id) AS messages,max(m.ts) AS latest
                FROM chats c LEFT JOIN messages m ON m.chat=c.id
                WHERE instr(lower(c.name),lower(?)) OR instr(lower(c.id),lower(?)) OR ?=''
                GROUP BY c.id ORDER BY latest DESC,c.id LIMIT ? OFFSET ?""",
                (search, search, search, limit + int(with_more), (page - 1) * limit),
            )
            items = [dict(r) for r in rows]
        return (
            {"items": items[:limit], "has_more": len(items) > limit}
            if with_more
            else items
        )

    @staticmethod
    def message(row):
        data = dict(row)
        data["source"] = "wechat-mcp://messages/" + data["id"]
        return data

    def get(self, key):
        with self.connection() as db:
            row = db.execute("SELECT * FROM messages WHERE id=?", (key,)).fetchone()
            if row is None:
                raise ValueError("Unknown message ID")
            return self.message(row)

    def records(
        self, chat="", search="", limit=50, page=1, hours=0, day="", *, with_more=False
    ):
        if not 1 <= page <= 100000 or not 0 <= hours <= 24 * 366 * 100:
            raise ValueError("Invalid page or hours")
        lower, upper = (int(time.time()) - hours * 3600 if hours else 0), 253402300800
        if day:
            start = date.fromisoformat(day)
            lower = max(
                lower,
                int(
                    datetime(
                        start.year, start.month, start.day, tzinfo=timezone.utc
                    ).timestamp()
                ),
            )
            upper = (
                int(
                    datetime(
                        start.year, start.month, start.day, tzinfo=timezone.utc
                    ).timestamp()
                )
                + 86400
            )
        terms, args = ["ts>=?", "ts<?"], [lower, upper]
        if chat:
            terms.append("chat=?")
            args.append(chat)
        if search:
            terms.append("instr(lower(body),lower(?))>0")
            args.append(search)
        limit = page_size(limit)
        sql = (
            "SELECT * FROM messages WHERE "
            + " AND ".join(terms)
            + " ORDER BY ts DESC,id DESC LIMIT ? OFFSET ?"
        )
        with self.connection() as db:
            items = [
                self.message(r)
                for r in db.execute(
                    sql, [*args, limit + int(with_more), (page - 1) * limit]
                )
            ]
        return (
            {"items": items[:limit], "has_more": len(items) > limit}
            if with_more
            else items
        )

    def report(self, chat="", day="", limit=50):
        rows = self.records(chat=chat, day=day, limit=limit)
        groups = {"decision": [], "action": [], "discussion": []}
        for row in reversed(rows):
            text = row["body"].casefold()
            group = (
                "action"
                if any(x in text for x in ("待办", "todo", "action item"))
                else (
                    "decision"
                    if any(x in text for x in ("决定", "确认", "decision", "agreed"))
                    else "discussion"
                )
            )
            groups[group].append(
                {
                    "author": row["author"],
                    "excerpt": row["body"][:500],
                    "timestamp": row["ts"],
                    "id": row["id"],
                    "source": row["source"],
                }
            )
        return {
            "day": day or None,
            "timezone": "UTC",
            "sampled": len(rows),
            "limit": limit,
            "items": groups,
        }
