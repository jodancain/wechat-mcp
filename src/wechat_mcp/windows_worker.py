"""A short-lived UI Automation client; the parent bounds a stalled provider."""

import ctypes
import json
import sys
from ctypes import wintypes


class GuardError(ValueError):
    """A required observation changed or was unavailable."""


def require(ok, reason):
    if not ok:
        raise GuardError(reason)


def checked_action(ui, profile, draft, operation):
    hwnd = ui.foreground()

    def target():
        require(ui.unlocked(), "locked_desktop")
        require(hwnd and hwnd == ui.foreground(), "focus_changed")
        root = ui.root(hwnd)
        require(ui.same_process(root, profile["processPath"]), "process_mismatch")
        require(
            ui.one(root, profile["recipientId"]).CurrentName == draft["recipient"],
            "recipient_mismatch",
        )
        require(
            ui.one(root, profile["identityId"]).CurrentName == draft["chat_id"],
            "identity_mismatch",
        )
        return root

    root = target()
    editor = ui.editor(ui.one(root, profile["editorId"]))
    ui.button(ui.one(root, profile["sendId"]))
    if operation == "probe":
        return {"status": "target_verified"}
    require(operation == "send", "invalid_operation")
    require(
        not editor.CurrentValue and not editor.CurrentIsReadOnly, "occupied_or_readonly"
    )
    target()
    editor.SetValue(draft["text"])
    root = target()
    require(
        ui.editor(ui.one(root, profile["editorId"])).CurrentValue == draft["text"],
        "text_mismatch",
    )
    button = ui.button(ui.one(root, profile["sendId"]))
    target()
    button.Invoke()
    return {"status": "submitted", "delivery": "unverified"}


class WindowsUI:
    def __init__(self):
        from comtypes.client import CreateObject, GetModule

        self.uia = GetModule("UIAutomationCore.dll")
        self.client = CreateObject(
            self.uia.CUIAutomation, interface=self.uia.IUIAutomation
        )
        self.user = ctypes.WinDLL("user32", use_last_error=True)
        self.kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        self.user.GetForegroundWindow.restype = wintypes.HWND
        self.user.OpenInputDesktop.argtypes = [
            wintypes.DWORD,
            wintypes.BOOL,
            wintypes.DWORD,
        ]
        self.user.OpenInputDesktop.restype = wintypes.HANDLE
        self.user.GetUserObjectInformationW.argtypes = [
            wintypes.HANDLE,
            ctypes.c_int,
            ctypes.c_void_p,
            wintypes.DWORD,
            ctypes.POINTER(wintypes.DWORD),
        ]
        self.user.CloseDesktop.argtypes = [wintypes.HANDLE]
        self.kernel.OpenProcess.argtypes = [
            wintypes.DWORD,
            wintypes.BOOL,
            wintypes.DWORD,
        ]
        self.kernel.OpenProcess.restype = wintypes.HANDLE
        self.kernel.QueryFullProcessImageNameW.argtypes = [
            wintypes.HANDLE,
            wintypes.DWORD,
            wintypes.LPWSTR,
            ctypes.POINTER(wintypes.DWORD),
        ]
        self.kernel.CloseHandle.argtypes = [wintypes.HANDLE]

    def foreground(self):
        return self.user.GetForegroundWindow()

    def unlocked(self):
        desktop = self.user.OpenInputDesktop(0, False, 1)
        if not desktop:
            return False
        try:
            name = ctypes.create_unicode_buffer(256)
            used = wintypes.DWORD()
            return (
                bool(
                    self.user.GetUserObjectInformationW(
                        desktop, 2, name, ctypes.sizeof(name), ctypes.byref(used)
                    )
                )
                and name.value == "Default"
            )
        finally:
            self.user.CloseDesktop(desktop)

    def root(self, hwnd):
        return self.client.ElementFromHandle(hwnd)

    def same_process(self, root, expected):
        handle = self.kernel.OpenProcess(0x1000, False, root.CurrentProcessId)
        if not handle:
            return False
        try:
            buf = ctypes.create_unicode_buffer(32768)
            size = wintypes.DWORD(len(buf))
            return (
                bool(
                    self.kernel.QueryFullProcessImageNameW(
                        handle, 0, buf, ctypes.byref(size)
                    )
                )
                and buf.value.casefold() == expected.casefold()
            )
        finally:
            self.kernel.CloseHandle(handle)

    def one(self, root, auto_id):
        cond = self.client.CreatePropertyCondition(
            self.uia.UIA_AutomationIdPropertyId, auto_id
        )
        matches = root.FindAll(self.uia.TreeScope_Descendants, cond)
        require(matches.Length == 1, "missing_or_ambiguous_control")
        elem = matches.GetElement(0)
        require(
            elem.CurrentIsEnabled and not elem.CurrentIsOffscreen,
            "hidden_or_disabled_control",
        )
        return elem

    def editor(self, element):
        return element.GetCurrentPattern(self.uia.UIA_ValuePatternId).QueryInterface(
            self.uia.IUIAutomationValuePattern
        )

    def button(self, element):
        return element.GetCurrentPattern(self.uia.UIA_InvokePatternId).QueryInterface(
            self.uia.IUIAutomationInvokePattern
        )


def main():
    try:
        data = json.load(sys.stdin)
        result = checked_action(
            WindowsUI(), data["profile"], data["draft"], data["action"]
        )
    except GuardError as error:
        result = {"error": str(error)}
    except Exception:
        result = {"error": "provider_unavailable"}
    print(json.dumps(result))


if __name__ == "__main__":
    main()
