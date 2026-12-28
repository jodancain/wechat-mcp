import json
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from wechat_mcp import __file__ as package
from wechat_mcp.store import Store
from wechat_mcp.web import start


class WorkbenchTests(unittest.TestCase):
    def test_browse_past_200_chats_and_stop_on_exactly_50_messages(self):
        with tempfile.TemporaryDirectory() as d:
            store = Store(Path(d) / "example.db")
            with store.connection() as db:
                db.executemany(
                    "INSERT INTO chats VALUES (?,?)",
                    [(f"room-{i:03}", f"Room {i:03}") for i in range(201)],
                )
            store.import_rows(
                "room-200",
                "Room 200",
                [
                    {"sender": "example", "timestamp": i, "content": "test", "type": 0}
                    for i in range(50)
                ],
            )
            server, url = start(store)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()

            def read(query):
                with urlopen(url + query) as response:
                    return json.load(response)

            try:
                pages = [read(f"api/chats?paged=1&page={n}") for n in range(1, 6)]
                self.assertEqual([p["has_more"] for p in pages], [True] * 4 + [False])
                self.assertEqual(len({c["id"] for p in pages for c in p["items"]}), 201)
                self.assertEqual(
                    read("api/chats?paged=1&q=Room%20199")["items"][0]["id"], "room-199"
                )
                batch = read("api/messages?chat=room-200&paged=1")
                self.assertEqual(len(batch["items"]), 50)
                self.assertFalse(batch["has_more"])
                self.assertIsInstance(read("api/messages?chat=room-200"), list)
                with self.assertRaises(HTTPError):
                    read("api/chats?paged=1&page=0")
            finally:
                server.shutdown()
                server.server_close()
                thread.join()

    def test_workbench_routes_and_origin(self):
        with tempfile.TemporaryDirectory() as d:
            store = Store(Path(d) / "example.db")
            store.import_file(Path(package).parent / "assets/demo.json")
            server, url = start(store)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                from wechat_mcp import content

                saved = content.save(
                    store,
                    {"category": "video", "title": "Synthetic clip"},
                    "video_sample",
                    [b"test-frame"],
                )
                key = saved["ids"][0]
                with urlopen(url + "api/content?kind=video") as res:
                    self.assertEqual(json.load(res)["items"][0]["id"], key)
                with urlopen(url + "api/item?id=" + key) as res:
                    self.assertEqual(json.load(res)["coverage"], "video_sample")
                with urlopen(url + "api/frame?position=0&id=" + key) as res:
                    self.assertEqual(res.getheader("Content-Type"), "image/jpeg")
                    self.assertEqual(res.read(), b"test-frame")
                with self.assertRaises(HTTPError):
                    urlopen(url + "api/frame?position=999999999999999999999&id=" + key)
                with urlopen(url) as page:
                    self.assertIn(b'<div id="app">', page.read())
                with urlopen(url + "api/report?chat=demo-studio") as response:
                    item = json.load(response)["items"]["decision"][0]
                with urlopen(url + "api/evidence?id=" + item["id"]) as response:
                    self.assertEqual(json.load(response)["body"], item["excerpt"])
                with self.assertRaises(HTTPError):
                    urlopen(
                        Request(url + "api/chats", headers={"Host": "other.invalid"})
                    )
                with self.assertRaises(HTTPError):
                    urlopen(url.rsplit("/", 2)[0] + "/api/chats")
            finally:
                server.shutdown()
                server.server_close()
                thread.join()
