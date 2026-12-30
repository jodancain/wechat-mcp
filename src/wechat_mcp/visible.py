"""One foreground WeChat window, captured locally without clipboard or input."""

import io
import os
from pathlib import Path

from .content import category, save
from .media import screenshot


def check_window(actual, expected, label, title):
    if (
        not expected
        or not Path(expected).is_absolute()
        or Path(actual).name.casefold()
        not in {"weixin.exe", "wechat.exe", "wechatappex.exe", "weixinappex.exe"}
    ):
        raise ValueError("Configure the verified WeChat executable path")
    if os.path.normcase(os.path.realpath(actual)) != os.path.normcase(
        os.path.realpath(expected)
    ):
        raise ValueError("Foreground executable changed")
    if not title or not title.strip() or label != title:
        raise ValueError("Foreground title does not match")


def crop_bounds(region, width, height):
    x, y, r, b = map(int, region.split(","))
    if not 0 <= x < r <= 100 or not 0 <= y < b <= 100:
        raise ValueError("Use left,top,right,bottom percentages, 0 to 100")
    box = (x * width // 100, y * height // 100, r * width // 100, b * height // 100)
    if box[0] >= box[2] or box[1] >= box[3]:
        raise ValueError("Empty crop")
    return box


def window_image(title, region="", *, preview=False):
    if os.name != "nt":
        raise ValueError("Visible-page capture requires Windows")
    import ctypes

    # PrintWindow writes physical pixels even in a DPI-virtualized host.
    change = getattr(ctypes.WinDLL("user32"), "SetThreadDpiAwarenessContext", None)
    if change is None:
        raise ValueError("Per-monitor DPI support is required")
    change.argtypes = [ctypes.c_void_p]
    change.restype = ctypes.c_void_p
    previous = change(-4)
    if not previous:
        raise ValueError("Cannot verify display scale")
    try:
        return _pixels(title, region, preview=preview)
    finally:
        change(previous)


def _pixels(title, region="", *, preview=False):
    if os.name != "nt":
        raise ValueError("Visible-page capture requires Windows")
    import ctypes
    from ctypes import wintypes

    import win32api
    import win32gui
    import win32process
    import win32ui
    from PIL import Image

    from .windows_worker import WindowsUI

    expected = os.environ.get("WECHAT_MCP_WINDOW_EXE", "")
    allowed = [v.strip() for v in expected.split(";") if v.strip()]
    if not allowed:
        raise ValueError("No approved foreground applications")
    ui = WindowsUI()
    hwnd = ui.foreground()
    if not hwnd:
        raise ValueError("No foreground window")

    def check():
        if (
            hwnd != ui.foreground()
            or not ui.unlocked()
            or win32gui.IsIconic(hwnd)
            or not win32gui.IsWindowVisible(hwnd)
        ):
            raise ValueError(
                "Unlock the desktop and activate the intended WeChat window"
            )
        pid = win32process.GetWindowThreadProcessId(hwnd)[1]
        handle = win32api.OpenProcess(0x1000, False, pid)
        try:
            buf = ctypes.create_unicode_buffer(32768)
            length = wintypes.DWORD(len(buf))
            if not ui.kernel.QueryFullProcessImageNameW(
                int(handle), 0, buf, ctypes.byref(length)
            ):
                raise ValueError("Cannot confirm the foreground application")
            path = buf.value
        finally:
            handle.Close()
        exe = next(
            (
                e
                for e in allowed
                if os.path.normcase(os.path.realpath(e))
                == os.path.normcase(os.path.realpath(path))
            ),
            "",
        )
        check_window(path, exe, win32gui.GetWindowText(hwnd), title)
        return pid, win32gui.GetWindowRect(hwnd)

    before = check()
    left, top, right, bottom = before[1]
    width, height = right - left, bottom - top
    if min(width, height) < 48 or width * height > 20_000_000:
        raise ValueError("Unsupported capture size")
    dc = win32gui.GetWindowDC(hwnd)
    src = win32ui.CreateDCFromHandle(dc)
    dest = src.CreateCompatibleDC()
    bitmap = win32ui.CreateBitmap()
    try:
        bitmap.CreateCompatibleBitmap(src, width, height)
        dest.SelectObject(bitmap)
        print_window = ui.user.PrintWindow
        print_window.argtypes = [wintypes.HWND, wintypes.HDC, wintypes.UINT]
        print_window.restype = wintypes.BOOL
        if not print_window(hwnd, dest.GetSafeHdc(), 2) or check() != before:
            raise ValueError("Capture failed or target changed")
        pixels = bitmap.GetBitmapBits(True)
        picture = Image.frombuffer("RGB", (width, height), pixels, "raw", "BGRX", 0, 1)
        if region:
            picture = picture.crop(crop_bounds(region, width, height))
        result = io.BytesIO()
        if preview:
            picture.thumbnail((1440, 1440))
            picture.save(result, format="JPEG", quality=88)
        else:
            picture.save(result, format="PNG")
        return result.getvalue()
    finally:
        dest.DeleteDC()
        src.DeleteDC()
        win32gui.ReleaseDC(hwnd, dc)
        win32gui.DeleteObject(bitmap.GetHandle())


def capture(store, kind, title, author="", region=""):
    category(kind)
    data, coverage = screenshot(
        window_image(title, region), kind, "", author, visible=True
    )
    return save(store, data, coverage)
