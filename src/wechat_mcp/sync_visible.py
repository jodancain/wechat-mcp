"""Opt-in foreground excerpts. Never click, switch conversations or retain screen pixels."""

import io
import re
import time

from . import content, media, visible
from .store import ident

BLOCK = re.compile(
    r"支付密码|登录确认|验证码|收付款|扫码登录|安全验证|银行卡号|输入密码|动态口令|转账确认|付款码|one.time.password|login.code",
    re.I,
)


def record(store, kind, text, header=""):
    text = text.strip()
    if not text or BLOCK.search(re.sub(r"\s+", "", header + text)):
        return {"added": 0, "state": "filtered"}
    if kind == "chat":
        if not header or len(header) > 160:
            return {"added": 0, "state": "unverified"}
        chat = "visible:" + ident(header)
        event = {
            "sender": "visible-ocr",
            "accountName": "可见聊天摘录 · 识别时间",
            "timestamp": int(time.time()),
            "type": -1,
            "content": "【屏幕文字，非独立消息】\n" + text,
            "platformMessageId": ident("visible-v1", header, text),
        }
        saved = store.import_rows(chat, header + " · 页面摘录", [event])
    else:
        saved = content.save(
            store,
            {
                "category": kind,
                "text": text,
                "title": text.splitlines()[0][:160],
                "notice": "仅前台可见文字，时间为采集时间。OCR 可能有误。",
            },
            "visible_page",
        )
    return {"added": saved["added"], "state": "observed", "kind": kind}


def desktop_parts(image):
    """Distinguish Discover tabs from chat by selected row and navigation heading."""
    width, height = image.size

    def crop(box):
        return image.crop(visible.crop_bounds(box, width, height))

    def text(box):
        out = io.BytesIO()
        crop(box).save(out, format="PNG")
        return media.ocr(out.getvalue())

    def selected(y):
        r, g, b = image.getpixel((width * 27 // 100, height * y // 100))
        return g > 110 and g > r + 70 and g > b + 24

    tabs = [("moments", 16), ("channels", 23), ("mini_program", 46)]
    matches = [name for name, y in tabs if selected(y)]
    if len(matches) == 1 and text("7,5,21,12").strip() == "发现":
        kind = matches[0]
        region = {
            "moments": "35,10,98,96",
            "channels": "35,9,98,94",
            "mini_program": "35,13,98,92",
        }[kind]
        return kind, text(region), ""
    return chat_parts(crop("34,4,99,99"))


def embedded_parts(image):
    """The Channels host can take focus with the same title as the parent."""
    out = io.BytesIO()
    image.crop(visible.crop_bounds("0,0,100,12", *image.size)).save(out, format="PNG")
    top = media.ocr(out.getvalue())
    if sum(label in top for label in ("直播", "关注", "朋友", "推荐")) >= 3:
        out = io.BytesIO()
        image.crop(visible.crop_bounds("0,12,99,98", *image.size)).save(
            out, format="PNG"
        )
        return "channels", media.ocr(out.getvalue()), ""
    return None


def chat_parts(image):
    """Only support a calibrated layout. Exclude the list and composer from the excerpt."""
    import numpy as np

    width, height = image.size

    def crop(x, y, r, b):
        return image.crop(visible.crop_bounds(f"{x},{y},{r},{b}", width, height))

    def recognize(im):
        rows = media.recognize(np.asarray(im.convert("RGB"))[:, :, ::-1].copy())
        return "\n".join(
            t.strip() for _, t, c in (rows or []) if c >= 0.65 and t.strip()
        )

    header = recognize(crop(0, 0, 67, 8)).splitlines()
    if not header:
        return None
    label = header[0]
    if label in ("公众号", "订阅号消息", "公众号消息"):
        return ("article", recognize(crop(1, 10, 99, 96)), label)
    send = recognize(crop(81, 87, 100, 100))
    if "发送" not in send and "send" not in send.lower():
        return None
    # A lifted composer can intrude into the message pane. Stop at the
    # first long horizontal divider, and never retain any footer text.
    strip = np.asarray(crop(4, 12, 96, 88).convert("L"), dtype=np.int16)
    edges = np.flatnonzero((np.abs(np.diff(strip, axis=0)) >= 5).mean(axis=1) > 0.78)
    if not len(edges):
        return None
    end = min(69, 12 + int(edges[0] * 76 / len(strip)) - 1)
    if end < 16:
        return None
    return ("chat", recognize(crop(1, 9, 99, end)), label)


def poll(store, rules, cache):
    import win32gui

    title = win32gui.GetWindowText(win32gui.GetForegroundWindow())
    rule = next((row for row in rules if title == row["title"]), None)
    if not rule:
        return {"added": 0, "state": "idle"}
    kind = rule["kind"]
    try:
        raw = visible.window_image(title, rule["region"])
    except ValueError:
        return {"added": 0, "state": "unverified"}
    import hashlib

    signature = hashlib.sha256(raw).digest()
    if signature == cache.get(title, (None, None))[0]:
        return {"added": 0, "state": "unchanged", "kind": cache[title][1]}
    if kind == "chat":
        from PIL import Image

        with Image.open(io.BytesIO(raw)) as im:
            if list(im.size) == rule.get("embedded_size"):
                parts = embedded_parts(im)
            elif list(im.size) != rule["size"]:
                return {"added": 0, "state": "layout_changed"}
            else:
                parts = desktop_parts(im) if rule.get("discover") else chat_parts(im)
        if not parts:
            return {"added": 0, "state": "unverified"}
        result = record(store, *parts)
    else:
        result = record(store, kind, media.ocr(raw), title)
    if result["state"] == "observed":
        cache[title] = (signature, result["kind"])
    return result
