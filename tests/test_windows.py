import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from wechat_mcp.windows import invoke, prepare_draft


class DesktopTests(unittest.TestCase):
    def test_empty_recipient(self):
        with self.assertRaises(ValueError):
            prepare_draft(" ", "hello")

    @unittest.skipUnless(os.name == "nt", "Windows desktop adapter")
    def test_native_worker_refuses_mismatched_process(self):
        with tempfile.TemporaryDirectory() as d:
            profile = Path(d) / "profile.json"
            profile.write_text(
                json.dumps(
                    {
                        "processPath": str(Path(d) / "absent.exe"),
                        "recipientId": "Recipient",
                        "identityId": "ChatKey",
                        "editorId": "Editor",
                        "sendId": "Submit",
                    }
                )
            )
            with self.assertRaisesRegex(ValueError, "Desktop verification failed"):
                invoke(
                    profile,
                    {**prepare_draft("Synthetic", "Hello"), "chat_id": "fixture-1"},
                    "probe",
                )

    @unittest.skipUnless(os.name == "nt", "Windows desktop adapter")
    def test_uncertain_submit_is_never_retried(self):
        with tempfile.TemporaryDirectory() as d:
            profile = Path(d) / "profile.json"
            profile.write_text(
                json.dumps(
                    {
                        "processPath": "fixture.exe",
                        "recipientId": "R",
                        "identityId": "K",
                        "editorId": "E",
                        "sendId": "S",
                    }
                )
            )
            with patch(
                "wechat_mcp.windows.subprocess.run",
                side_effect=subprocess.TimeoutExpired("windows_worker", 12),
            ) as run:
                with self.assertRaisesRegex(ValueError, "timed out"):
                    invoke(
                        profile,
                        {**prepare_draft("Synthetic", "Hi"), "chat_id": "fixture-1"},
                        "send",
                    )
                self.assertEqual(run.call_count, 1)
