"""User-reviewed drafts and an optional Windows UI Automation adapter."""

import json
import os
import subprocess
import sys
from pathlib import Path

from .store import field


def prepare_draft(recipient, text):
    return {
        "recipient": field(recipient, "recipient", 256),
        "text": field(text, "draft", 8000),
        "state": "draft",
    }


def invoke(profile, draft, action):
    if os.name != "nt":
        raise ValueError("Windows desktop required")
    if action not in ("probe", "send"):
        raise ValueError("Unknown desktop action")
    profile_data = json.loads(Path(profile).read_text(encoding="utf-8-sig"))
    for key in ("processPath", "recipientId", "identityId", "editorId", "sendId"):
        field(profile_data.get(key), key, 1024)
    field(draft.get("chat_id"), "verified conversation ID")
    selectors = [
        profile_data[k] for k in ("recipientId", "identityId", "editorId", "sendId")
    ]
    if len(set(selectors)) != len(selectors):
        raise ValueError("Each desktop control needs a distinct AutomationId")
    payload = {"profile": profile_data, "draft": draft, "action": action}
    try:
        proc = subprocess.run(
            [sys.executable, "-m", "wechat_mcp.windows_worker"],
            input=json.dumps(payload),
            capture_output=True,
            # A new console can take focus from the window being verified.
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            text=True,
            timeout=12,
        )
    except subprocess.TimeoutExpired as error:
        raise ValueError(
            "Desktop timed out. Check the window before any further action."
        ) from error
    if proc.returncode:
        raise ValueError(
            "Desktop verification failed. Inspect the active window and draft before trying again."
        )
    result = json.loads(proc.stdout)
    if result.get("error"):
        raise ValueError("Desktop verification failed: " + result["error"])
    return result
