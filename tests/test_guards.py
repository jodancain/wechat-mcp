import unittest
from types import SimpleNamespace

from wechat_mcp.windows_worker import GuardError, checked_action


class MockUI:
    def __init__(self):
        self.focus = 1
        self.locked = False
        self.submits = 0
        self.after_input = None
        self.CurrentValue = ""
        self.CurrentIsReadOnly = False

    def foreground(self):
        return self.focus

    def unlocked(self):
        return not self.locked

    def root(self, hwnd):
        return hwnd

    def same_process(self, root, expected):
        return True

    def one(self, root, key):
        return SimpleNamespace(
            CurrentName={"r": "Fixture", "id": "stable"}.get(key, key)
        )

    def editor(self, element):
        return self

    def button(self, element):
        return self

    def SetValue(self, text):
        self.CurrentValue = text
        if self.after_input:
            self.after_input()

    def Invoke(self):
        self.submits += 1


class GuardTests(unittest.TestCase):
    def setUp(self):
        self.ui = MockUI()
        self.profile = {
            "processPath": "fixture",
            "editorId": "e",
            "sendId": "s",
            "identityId": "id",
            "recipientId": "r",
        }
        self.draft = {"recipient": "Fixture", "chat_id": "stable", "text": "Example"}

    def send(self):
        return checked_action(self.ui, self.profile, self.draft, "send")

    def test_focus_switch_after_edit(self):
        self.ui.after_input = lambda: setattr(self.ui, "focus", 2)
        with self.assertRaisesRegex(GuardError, "focus_changed"):
            self.send()
        self.assertEqual(self.ui.submits, 0)

    def test_locked_session(self):
        self.ui.locked = True
        with self.assertRaisesRegex(GuardError, "locked_desktop"):
            self.send()
        self.assertEqual(self.ui.submits, 0)

    def test_same_name_other_identity(self):
        self.draft["chat_id"] = "other"
        with self.assertRaisesRegex(GuardError, "identity_mismatch"):
            self.send()
        self.assertEqual(self.ui.submits, 0)

    def test_preserve_existing_draft(self):
        self.ui.CurrentValue = "user input"
        with self.assertRaisesRegex(GuardError, "occupied_or_readonly"):
            self.send()
        self.assertEqual(self.ui.CurrentValue, "user input")

    def test_single_submit(self):
        self.assertEqual(self.send()["status"], "submitted")
        self.assertEqual(self.ui.submits, 1)
