import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from wechat_mcp import __file__ as package
from wechat_mcp.model import ask
from wechat_mcp.store import Store


class ModelTests(unittest.TestCase):
    def test_resolves_only_real_citations(self):
        with tempfile.TemporaryDirectory() as d:
            store = Store(Path(d) / "x.db")
            store.import_file(Path(package).parent / "assets/demo.json")
            original = store.records()[0]
            answer = {
                "claims": [
                    {"text": "Supported", "ids": [original["id"]]},
                    {"text": "Invented", "ids": ["missing"]},
                ]
            }
            response = {"message": {"content": json.dumps(answer)}}
            with (
                patch.dict(os.environ, {"WECHAT_MCP_OLLAMA_MODEL": "fixture"}),
                patch("wechat_mcp.model.build_opener") as opener,
            ):
                opener.return_value.open.return_value = io.BytesIO(
                    json.dumps(response).encode()
                )
                result = ask(store, "demo-studio", "What was agreed?")
                self.assertEqual(
                    result["claims"],
                    [{"text": "Supported", "sources": [original["source"]]}],
                )
                self.assertEqual(
                    opener.return_value.open.call_args.args[0].full_url,
                    "http://127.0.0.1:11434/api/chat",
                )
