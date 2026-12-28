"""Exercise Win32/UIA on a disposable WPF window. Requires an unlocked interactive session."""

import json
import os
import subprocess
import tempfile
import time
from pathlib import Path

from wechat_mcp.windows import invoke


def run():
    fx = Path(os.environ["SystemRoot"]) / "Microsoft.NET/Framework64/v4.0.30319"
    wpf = fx / "WPF"
    with tempfile.TemporaryDirectory() as temp:
        temp = Path(temp).resolve()
        exe = temp / "FixtureWindow.exe"
        ready, receipt = temp / "ready", temp / "receipt"
        src = Path(__file__).resolve().parents[1] / "tests/fixtures/FixtureWindow.cs"
        subprocess.run(
            [
                str(fx / "csc.exe"),
                "/nologo",
                "/target:winexe",
                "/out:" + str(exe),
                *[
                    "/r:" + str(wpf / name)
                    for name in (
                        "WindowsBase.dll",
                        "PresentationFramework.dll",
                        "PresentationCore.dll",
                    )
                ],
                "/r:" + str(fx / "System.Xaml.dll"),
                str(src),
            ],
            check=True,
        )
        profile = temp / "profile.json"
        config = {
            "processPath": str(exe),
            "recipientId": "FixtureRecipient",
            "identityId": "FixtureIdentity",
            "editorId": "FixtureEditor",
            "sendId": "FixtureSend",
        }
        profile.write_text(json.dumps(config), encoding="utf-8")
        draft = {
            "recipient": "Synthetic Test Room",
            "chat_id": "fixture-room-01",
            "text": "Synthetic receipt 01",
        }
        proc = subprocess.Popen([str(exe), str(ready), str(receipt)])
        try:
            print("Waiting for the synthetic WPF test window to take focus", flush=True)
            for _ in range(100):
                if ready.exists():
                    break
                time.sleep(0.05)
            if not ready.exists():
                raise RuntimeError("Synthetic test window did not render")
            import win32gui
            import win32process

            for _ in range(300):
                hwnd = win32gui.GetForegroundWindow()
                if hwnd and win32process.GetWindowThreadProcessId(hwnd)[1] == proc.pid:
                    break
                time.sleep(0.05)
            else:
                raise RuntimeError("Focus the synthetic test window to continue")
            probe = invoke(profile, draft, "probe")
            if probe.get("status") != "target_verified":
                raise RuntimeError("Unable to verify synthetic window")
            try:
                invoke(profile, {**draft, "chat_id": "other-room"}, "send")
            except ValueError as err:
                if "identity_mismatch" not in str(err):
                    raise
            else:
                raise RuntimeError("Duplicate display name was accepted")
            assert not receipt.exists()
            assert invoke(profile, draft, "send")["status"] == "submitted"
            proc.wait(timeout=5)
            assert receipt.read_text(encoding="utf-8-sig") == draft["text"]
            print(
                "Verified native WPF probe, same-name / wrong-ID refusal and synthetic receipt"
            )
        finally:
            if proc.poll() is None:
                proc.terminate()
            proc.wait(timeout=5)


if __name__ == "__main__":
    run()
