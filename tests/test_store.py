import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from wechat_mcp import __file__ as package
from wechat_mcp.store import Store

DEMO = Path(package).parent / "assets/demo.json"


class ArchiveTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Store(Path(self.tmp.name) / "archive.db")
        self.fixture = json.loads(DEMO.read_text(encoding="utf-8"))

    def load(self, alias=None):
        p = Path(self.tmp.name) / "fixture.json"
        p.write_text(json.dumps(self.fixture), encoding="utf-8")
        return self.db.import_file(p, alias)

    def test_import_and_report_citations(self):
        self.assertEqual(self.load()["added"], 3)
        self.assertEqual(self.load()["existing"], 3)
        self.assertEqual(self.db.chats("纸飞机")[0]["id"], "demo-studio")
        row = self.db.records("demo-studio", "封面")[0]
        self.assertEqual(self.db.get(row["id"]), row)
        items = self.db.report(day="2025-12-05")["items"]
        self.assertEqual([len(items[x]) for x in ("decision", "action")], [2, 1])
        self.assertIn(row["source"], [x["source"] for x in items["decision"]])

    def test_invalid_import_is_atomic(self):
        self.fixture["messages"].append({"sender": "demo", "timestamp": "invalid"})
        with self.assertRaises(ValueError):
            self.load()
        self.assertEqual(self.db.stats(), {"chats": 0, "messages": 0})

    def test_duplicate_text_without_platform_ids(self):
        msg = self.fixture["messages"][0]
        del msg["platformMessageId"]
        self.fixture["messages"] = [msg, msg]
        self.assertEqual(self.load()["added"], 2)
        self.assertEqual(self.load()["added"], 0)

    def test_private_chat_requires_operator_key(self):
        del self.fixture["meta"]["groupId"]
        self.fixture["meta"]["type"] = "private"
        with self.assertRaises(ValueError):
            self.load()
        self.load("example-a")
        self.load("example-b")
        self.assertEqual(self.db.stats()["chats"], 2)
        self.assertEqual(len(self.db.records("example-a")), 3)

    def test_concurrent_and_bounded_reads(self):
        with ThreadPoolExecutor(2) as pool:
            counts = list(
                pool.map(lambda _: self.db.import_file(DEMO)["added"], range(2))
            )
        self.assertEqual(sum(counts), 3)
        self.assertNotEqual(
            self.db.records(limit=1)[0]["id"], self.db.records(limit=1, page=2)[0]["id"]
        )
        self.assertEqual(self.db.records(search="%"), [])
        with self.assertRaises(ValueError):
            self.db.records(limit=201)
        with self.assertRaises(ValueError):
            self.db.get("missing")
