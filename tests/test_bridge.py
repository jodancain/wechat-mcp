import asyncio
import json
import os
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from wechat_mcp.server import build_server
from wechat_mcp.store import Store


class BridgeTests(unittest.TestCase):
    def test_explicit_capabilities_and_search_contract(self):
        seen = []

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                seen.append(
                    (
                        self.path,
                        json.loads(
                            self.rfile.read(int(self.headers.get("Content-Length", 0)))
                            or b"{}"
                        ),
                        self.headers.get("Authorization"),
                    )
                )
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b'{"items":[]}')

        backend = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=backend.serve_forever, daemon=True)
        thread.start()
        try:
            with tempfile.TemporaryDirectory() as d:
                store = Store(Path(d) / "x.db")
                with patch.dict(
                    os.environ,
                    {
                        "WECHAT_MCP_LEGACY_URL": f"http://127.0.0.1:{backend.server_port}",
                        "WECHAT_MCP_LEGACY_KEY": "fixture-only",
                        "WECHAT_MCP_ENABLE_MAINTENANCE": "0",
                        "WECHAT_MCP_ENABLE_REPORT_DELIVERY": "0",
                    },
                ):
                    app = build_server(store)
                    names = {t.name for t in asyncio.run(app.list_tools())}
                    self.assertNotIn("embed_wechat_knowledge", names)
                    self.assertNotIn("send_daily_summary_now", names)
                    asyncio.run(
                        app.call_tool(
                            "legacy_knowledge_search",
                            {"query": "cover", "talker": "demo"},
                        )
                    )
                    self.assertEqual(
                        seen[0],
                        (
                            "/open/v1/knowledge/search",
                            {
                                "query": "cover",
                                "talker": "demo",
                                "limit": 12,
                                "use_embedding": True,
                            },
                            "Bearer fixture-only",
                        ),
                    )
                with patch.dict(
                    os.environ, {"WECHAT_MCP_LEGACY_URL": "https://example.org"}
                ):
                    with self.assertRaises(ValueError):
                        build_server(store)
        finally:
            backend.shutdown()
            backend.server_close()
            thread.join()
