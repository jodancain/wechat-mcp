import json
import sys
import tempfile
import unittest
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from wechat_mcp import __file__ as package
from wechat_mcp.store import Store


class ProtocolTests(unittest.IsolatedAsyncioTestCase):
    async def test_installed_stdio_client_and_resource(self):
        with tempfile.TemporaryDirectory() as d:
            db = Path(d) / "archive.db"
            Store(db).import_file(Path(package).parent / "assets/demo.json")
            params = StdioServerParameters(
                command=sys.executable,
                args=["-m", "wechat_mcp", "--db", str(db), "serve"],
            )
            async with (
                stdio_client(params) as (reader, writer),
                ClientSession(reader, writer) as client,
            ):
                info = await client.initialize()
                self.assertEqual(info.serverInfo.name, "WeChat MCP")
                names = {tool.name for tool in (await client.list_tools()).tools}
                self.assertIn("get_wechat_records", names)
                self.assertNotIn("send_daily_summary_now", names)
                result = await client.call_tool(
                    "preview_daily_summary", {"talker": "demo-studio"}
                )
                self.assertFalse(result.isError)
                report = json.loads(result.content[0].text)
                citation = report["items"]["action"][0]
                resolved = await client.read_resource(citation["source"])
                self.assertEqual(
                    json.loads(resolved.contents[0].text)["body"], citation["excerpt"]
                )
                draft = await client.call_tool(
                    "draft_wechat_reply",
                    {"recipient": "Synthetic", "text": "Confirmed"},
                )
                self.assertEqual(json.loads(draft.content[0].text)["state"], "draft")
