import base64
import json
import sys
import tempfile
import unittest
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from wechat_mcp import content
from wechat_mcp.store import Store


class ContentProtocolTests(unittest.IsolatedAsyncioTestCase):
    async def test_installed_server_content_tools_and_binary_resource(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            db = root / "store.db"
            inbox = root / "inbox"
            inbox.mkdir()
            (inbox / "news.html").write_text(
                '<div id="js_content">新闻</div>', encoding="utf-8"
            )
            picture = b"\xff\xd8\xff\xd9"
            video = content.save(
                Store(db),
                {
                    "category": "video",
                    "title": "短片",
                    "frames": [{"second": 0.5, "text": ""}],
                },
                "video_sample",
                [picture],
            )
            params = StdioServerParameters(
                command=sys.executable,
                args=["-m", "wechat_mcp", "--db", str(db), "serve"],
                env={
                    "WECHAT_MCP_INBOX": str(inbox),
                    "WECHAT_MCP_WINDOW_EXE": str(root / "WeChat.exe"),
                },
            )
            async with (
                stdio_client(params) as (read, write),
                ClientSession(read, write) as client,
            ):
                await client.initialize()

                async def call(name, **args):
                    result = await client.call_tool(name, args)
                    self.assertFalse(result.isError)
                    return json.loads(result.content[0].text)

                status = await call("wechat_sync_status")
                self.assertFalse(status["running"])
                self.assertEqual(status["counts"]["video"], 1)
                self.assertNotIn(str(root), json.dumps(status))
                for kind in ("moments", "mini_program", "channels"):
                    await call(
                        "import_wechat_share", category=kind, text="确认 " + kind
                    )
                article = await call("import_wechat_file", filename="news.html")
                self.assertTrue(
                    (
                        await client.call_tool(
                            "import_wechat_file", {"filename": "../store.db"}
                        )
                    ).isError
                )
                self.assertTrue(
                    (
                        await client.call_tool(
                            "capture_visible_wechat",
                            {
                                "category": "moments",
                                "window_title": "test",
                                "delay": 12,
                            },
                        )
                    ).isError
                )
                self.assertEqual(
                    (await call("wechat_content_status"))["counts"],
                    dict.fromkeys(content.LABELS, 1),
                )
                self.assertEqual(
                    len((await call("preview_wechat_digest"))["groups"]), 5
                )
                results = await call("search_wechat_content", query="新闻")
                hit = results["items"][0]
                detail = await call("get_wechat_content", content_id=article["ids"][0])
                self.assertEqual(detail["coverage"], "article_body")
                raw = await client.read_resource(hit["source"])
                self.assertEqual(detail, json.loads(raw.contents[0].text))
                frame = await client.call_tool(
                    "get_wechat_video_frame",
                    {"content_id": video["ids"][0], "position": 0},
                )
                self.assertFalse(frame.isError)
                self.assertEqual(frame.content[0].mimeType, "image/jpeg")
                self.assertEqual(base64.b64decode(frame.content[0].data), picture)
