import json
import sqlite3
import tempfile
import threading
import time
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from wechat_mcp import content, sync, sync_inputs, sync_video, sync_visible
from wechat_mcp.store import Store


class SyncTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.store = Store(self.root / "local.db")
        self.inbox = self.root / "queue"
        self.inbox.mkdir()
        for k in ("chats", *content.LABELS):
            (self.inbox / k).mkdir()
        self.file = self.root / "sync.json"
        self.file.write_text(
            json.dumps({"inbox": str(self.inbox), "since": 100, "interval": 2})
        )
        self.cfg = sync.config(self.file)

    def test_archive_cutoff_replay_and_late_rows(self):
        p = self.root / "app.db"
        with closing(sqlite3.connect(p)) as s:
            s.execute("""CREATE TABLE messages(id INTEGER PRIMARY KEY,talker TEXT,sender TEXT,
                is_sender INTEGER,content TEXT,display_content TEXT,type INTEGER,create_time INTEGER,wechat_local_id INTEGER)""")

            def add(n, ts, body="test", kind=1):
                s.execute(
                    "INSERT INTO messages VALUES(?,?,?,?,?,?,?,?,?)",
                    (n, "room", "sender", 0, body, "", kind, ts, n),
                )
                s.commit()

            add(1, 99)
            add(
                2,
                101,
                "<appmsg><title>Trip</title><type>33</type><weappinfo><pagepath>home</pagepath></weappinfo></appmsg>",
                49,
            )
            add(3, 101, "clip", 43)
            original = p.read_bytes()
            self.assertTrue(sync_inputs.archive(self.store, p, 100, 1)["more"])
            self.assertEqual(sync_inputs.archive(self.store, p, 100, 1)["added"], 1)
            self.assertEqual(sync_inputs.archive(self.store, p, 100)["added"], 0)
            self.assertEqual(original, p.read_bytes())
            add(4, 100, "late")
            self.assertEqual(sync_inputs.archive(self.store, p, 100)["added"], 1)
            self.assertEqual(sync.status(self.store)["chat_records"], 3)
            self.assertEqual(content.overview(self.store)["mini_program"], 1)
            self.assertEqual(content.overview(self.store)["video"], 1)
            with self.store.connection() as db:
                db.execute("DELETE FROM sync_cursors")
            self.assertEqual(sync_inputs.archive(self.store, p, 100)["added"], 0)
        with self.assertRaises(ValueError):
            sync_inputs.archive(self.store, self.store.path, 100)

    def test_all_sources_and_fragmented_stream(self):
        p = self.inbox / "chats" / "stream.jsonl"
        events = [
            {"timestamp": 100, "category": k, "text": "Test " + k}
            for k in content.LABELS
        ]
        events.append(
            {
                "timestamp": 101,
                "chat_id": "chat",
                "sender": "author",
                "content": "message",
                "platformMessageId": "1",
                "type": 0,
            }
        )
        raw = "".join(json.dumps(e) + "\n" for e in events).encode()
        p.write_bytes(raw[:-3])
        first = sync_inputs.inbox(self.store, self.inbox, 100)
        self.assertEqual((first["added"], first["waiting"]), (5, 1))
        with p.open("ab") as out:
            out.write(raw[-3:])
        self.assertEqual(sync_inputs.inbox(self.store, self.inbox, 100)["added"], 1)
        self.assertEqual(
            sync_inputs.inbox(Store(self.store.path), self.inbox, 100)["added"], 0
        )
        with p.open("ab") as out:
            out.write(raw)
        self.assertEqual(sync_inputs.inbox(self.store, self.inbox, 100)["added"], 0)
        self.assertEqual(content.overview(self.store), dict.fromkeys(content.LABELS, 1))
        self.assertEqual(sync.status(self.store)["latest_chat_timestamp"], 101)

    def test_chatlab_private_cutoff_changed_files_and_partial_errors(self):
        export = {
            "chatlab": {"version": "0.0.2"},
            "meta": {
                "type": "private",
                "platform": "wechat",
                "name": "Private",
                "contactId": "contact",
            },
            "messages": [
                {"timestamp": t, "sender": "Person", "type": 0, "content": "abc"}
                for t in (99, 100)
            ],
        }
        p = self.inbox / "chats" / "export.json"
        p.write_text(json.dumps(export))
        broken = self.inbox / "moments" / "bad.json"
        broken.write_text("{")
        self.assertEqual(
            sync_inputs.inbox(self.store, self.inbox, 100, settle=120)["waiting"], 2
        )

        def run():
            return sync_inputs.inbox(self.store, self.inbox, 100, settle=0)

        first = run()
        self.assertEqual((first["added"], first["failed"]), (1, 1))
        self.assertEqual(self.store.records()[0]["ts"], 100)
        broken.write_text(json.dumps({"category": "moments", "text": "after retry"}))
        self.assertEqual(run()["added"], 1)
        export["messages"].append(
            {"timestamp": 101, "sender": "Person", "type": 0, "content": "new"}
        )
        p.write_text(json.dumps(export))
        self.assertEqual(run()["added"], 1)
        self.assertEqual(run()["added"], 0)

    def test_foreground_excerpts_are_separate_and_filtered(self):
        for text in ("", "验证码 123", "支付 密码", "登录确认"):
            self.assertEqual(
                sync_visible.record(self.store, "chat", text, "Private")["state"],
                "filtered",
            )
        for kind in content.LABELS:
            self.assertEqual(
                sync_visible.record(self.store, kind, "First\nsecond")["added"], 1
            )
            self.assertEqual(
                sync_visible.record(self.store, kind, "First\nsecond")["added"], 0
            )
        self.assertEqual(
            sync_visible.record(self.store, "chat", "hello", "room")["added"], 1
        )
        self.assertEqual(
            sync_visible.record(self.store, "chat", "hello", "room")["added"], 0
        )
        report = sync.status(self.store)
        self.assertEqual((report["visible_excerpts"], report["chat_records"]), (1, 0))
        self.assertNotIn("hello", json.dumps(report))

    def test_links_outside_inbox_rejected(self):
        private = self.root / "private.txt"
        private.write_text("Do not index this")
        (self.inbox / "article" / "copy.txt").hardlink_to(private)
        self.assertEqual(
            sync_inputs.inbox(self.store, self.inbox, 0, settle=0)["failed"], 1
        )
        self.assertEqual(self.store.stats()["messages"], 0)

    def test_catalog_and_resume_keep_same_id(self):
        root = self.root / "media"
        folder = root / "2026-10"
        folder.mkdir(parents=True)
        file = folder / "video.mp4"
        file.write_bytes(b"media")
        (folder / "copy.mp4").hardlink_to(file)
        other = self.root / "not-video.mp4"
        other.write_bytes(b"bad")
        (folder / "not-video.mp4").hardlink_to(other)
        self.assertEqual(len(list(sync_video.candidates(root, 0))), 1)
        data = {
            "category": "video",
            "title": "Clip",
            "duration": 2.5,
            "sha256": "sample",
        }

        def inspect(path, **opts):
            if opts.get("metadata_only"):
                return data.copy()
            opts["images"].append(b"jpeg")
            return {
                **data,
                "text": "caption",
                "frames": [{"second": 1, "text": "caption"}],
            }

        with patch.object(sync_video.media, "inspect_video", side_effect=inspect):
            self.assertEqual(sync_video.scan(self.store, root, 0, settle=0)["added"], 1)
            key = content.search(self.store)["items"][0]["id"]
            self.assertEqual(
                content.lookup(self.store, key)["time_basis"], "file_modified"
            )
            self.assertEqual(sync.status(self.store)["pending_videos"], 1)
            idle = 1 - int(key[:8], 16) % 2
            self.assertEqual(
                sync_video.work(self.store, root, 0, worker=idle, workers=2)[
                    "processed"
                ],
                0,
            )
            self.assertEqual(
                sync_video.work(Store(self.store.path), root, 0)["processed"], 1
            )
            self.assertEqual(sync.status(self.store)["pending_videos"], 0)
            self.assertEqual(content.frame(self.store, key, 0), b"jpeg")
            self.assertEqual(
                content.lookup(self.store, key)["coverage"], "video_sample"
            )
            self.assertEqual(
                sync_video.scan(self.store, root, 0, settle=0)["existing"], 1
            )
            self.assertEqual(sync_video.work(self.store, root, 0)["processed"], 0)

    def test_worker_lease_expiry_stop_and_no_leaked_paths(self):
        self.assertFalse(sync.status(self.store)["running"])
        key = sync.claim(self.store, self.cfg)
        with self.assertRaises(ValueError):
            sync.claim(self.store, self.cfg)
        sync.stop(self.store)
        self.assertFalse(sync.heartbeat(self.store, key))
        with self.store.connection() as db:
            db.execute("UPDATE sync_control SET beat=0")
        bad = dict(self.cfg, archive=str(self.root / "PRIVATE-MISSING.db"))
        info = sync.run(self.store, bad, True)
        self.assertEqual(info["lanes"]["archive"]["state"], "error")
        self.assertNotIn("PRIVATE-MISSING", json.dumps(info))
        self.assertEqual(info["lanes"]["inbox"]["state"], "ok")
        self.assertFalse(info["running"])

    def test_real_worker_observes_new_event_and_stops(self):
        t = threading.Thread(target=sync.run, args=(self.store, self.cfg), daemon=True)
        t.start()
        try:
            for _ in range(60):
                if sync.status(self.store)["running"]:
                    break
                time.sleep(0.05)
            self.assertTrue(sync.status(self.store)["running"])
            p = self.inbox / "chats" / "new.jsonl"
            p.write_text('{"category":"channels","timestamp":120,"title":"Live"}\n')
            for _ in range(100):
                if content.overview(self.store)["channels"]:
                    break
                time.sleep(0.05)
            self.assertEqual(content.overview(self.store)["channels"], 1)
        finally:
            sync.stop(self.store)
            t.join(5)
        self.assertFalse(t.is_alive())
        self.assertFalse(sync.status(self.store)["running"])

    def test_reject_ambiguous_watch_configuration(self):
        for cfg in (
            {},
            {"archive": "relative"},
            {"inbox": str(self.inbox), "interval": 0},
            {"inbox": str(self.inbox), "since": True},
        ):
            self.file.write_text(json.dumps(cfg))
            with self.assertRaises(ValueError):
                sync.config(self.file)
