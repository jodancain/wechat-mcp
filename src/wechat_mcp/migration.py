"""Import a user-selected conversation from the old application's SQLite archive."""

import sqlite3
from contextlib import closing
from pathlib import Path

from .store import field


def import_archive(store, file, talker, name=None):
    source = Path(file).resolve(strict=True)
    if source == store.path.resolve():
        raise ValueError("Choose a different source and destination")
    field(talker, "talker")
    try:
        with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as db:
            db.execute("PRAGMA query_only=ON")
            db.execute("PRAGMA trusted_schema=OFF")
            db.row_factory = sqlite3.Row
            obj = db.execute(
                "SELECT type FROM sqlite_master WHERE name='messages'"
            ).fetchone()
            columns = {r["name"] for r in db.execute("PRAGMA table_info(messages)")}
            required = {
                "id",
                "talker",
                "sender",
                "is_sender",
                "content",
                "display_content",
                "type",
                "create_time",
                "wechat_local_id",
            }
            if not obj or obj["type"] != "table" or not required.issubset(columns):
                raise ValueError("Expected the WeChatAI application archive schema")
            db.execute("BEGIN")
            if (
                db.execute(
                    "SELECT 1 FROM messages WHERE talker=? LIMIT 1", (talker,)
                ).fetchone()
                is None
            ):
                raise ValueError("Conversation not found")

            def rows():
                for row in db.execute(
                    """SELECT id,sender,is_sender,content,display_content,type,create_time
                                          FROM messages WHERE talker=? ORDER BY id""",
                    (talker,),
                ):
                    sender = row["sender"] or ("self" if row["is_sender"] else talker)
                    from .content import from_message

                    card = from_message({"content": row["content"]})
                    yield {
                        **({"wechat_content": card} if card else {}),
                        "sender": sender,
                        "accountName": sender,
                        "timestamp": row["create_time"],
                        "type": {1: 0, 3: 1, 34: 2, 43: 3, 62: 3, 47: 5}.get(
                            row["type"], 99
                        ),
                        "content": row["display_content"] or row["content"] or "",
                        "platformMessageId": f"wechatai:{row['id']}",
                    }

            return store.import_rows(talker, name or talker, rows())
    except sqlite3.DatabaseError as error:
        raise ValueError(
            "Unable to read the selected WeChatAI application archive"
        ) from error
