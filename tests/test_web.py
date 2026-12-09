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
    def test_workbench_routes_and_origin(self):
        with tempfile.TemporaryDirectory() as d:
            store = Store(Path(d) / "example.db")
            store.import_file(Path(package).parent / "assets/demo.json")
            server, url = start(store)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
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
