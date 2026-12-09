import sqlite3
import tempfile
import unittest
from pathlib import Path

from wechat_mcp.migration import import_archive
from wechat_mcp.store import Store


class MigrationTests(unittest.TestCase):
    def test_selected_conversation_idempotent(self):
        with tempfile.TemporaryDirectory() as d:
            src = Path(d) / "old.sqlite"
            db = sqlite3.connect(src)
            db.executescript("""CREATE TABLE messages(id INTEGER PRIMARY KEY,talker TEXT,sender TEXT,is_sender INTEGER,
                    content TEXT,display_content TEXT,type INTEGER,create_time INTEGER,wechat_local_id INTEGER);
                INSERT INTO messages VALUES(1,'demo-chat','Alex',0,'hello','',1,1764925200,10);
                INSERT INTO messages VALUES(2,'other','Sam',0,'another room','',1,1764925200,11);""")
            db.commit()
            db.close()
            before = src.read_bytes()
            dest = Store(Path(d) / "new.sqlite")
            self.assertEqual(import_archive(dest, src, "demo-chat", "Demo")["added"], 1)
            self.assertEqual(
                import_archive(dest, src, "demo-chat", "Demo")["existing"], 1
            )
            self.assertEqual(dest.stats()["messages"], 1)
            self.assertEqual(dest.records()[0]["kind"], 0)
            self.assertEqual(src.read_bytes(), before)
            with self.assertRaisesRegex(ValueError, "not found"):
                import_archive(dest, src, "missing")
