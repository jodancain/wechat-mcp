"""Typed sources backed by the same message archive and citation IDs."""

import json
import re
import time
from datetime import date
from urllib.parse import urlsplit
from urllib.request import ProxyHandler, Request, build_opener

from bs4 import BeautifulSoup
from defusedxml import ElementTree

from .bridge import StayLocal
from .store import field, ident

LABELS = {
    "moments": "朋友圈",
    "article": "公众号",
    "mini_program": "小程序",
    "channels": "视频号",
    "video": "微信视频",
}
SCHEMA = """
CREATE TABLE IF NOT EXISTS content_items (
 id TEXT PRIMARY KEY REFERENCES messages(id) ON DELETE CASCADE,
 category TEXT NOT NULL, title TEXT NOT NULL, coverage TEXT NOT NULL, details TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS content_category ON content_items(category);
CREATE TABLE IF NOT EXISTS content_frames(
 id TEXT NOT NULL REFERENCES content_items(id) ON DELETE CASCADE,
 position INTEGER NOT NULL, jpeg BLOB NOT NULL, PRIMARY KEY(id,position)
);
"""
MAX_TEXT = 120_000


def category(name):
    if not isinstance(name, str) or name not in LABELS:
        raise ValueError("Choose one of: " + ", ".join(LABELS))
    return name


def string(value, limit=2048):
    if value is None:
        return ""
    if not isinstance(value, str) or len(value) > limit or "\0" in value:
        raise ValueError("Invalid or oversized content field")
    return value.strip()


def parse_card(xml):
    """Decode a shared WeChat appmsg. Never expand entities or load remote resources."""
    if not isinstance(xml, str) or len(xml) > 1_000_000:
        raise ValueError("Expected a single bounded share card")
    try:
        root = ElementTree.fromstring(xml.strip(), forbid_dtd=True)
    except (ElementTree.ParseError, ValueError) as exc:
        raise ValueError("Invalid share card XML") from exc
    card = root if root.tag == "appmsg" else root.find(".//appmsg")
    if card is None:
        raise ValueError("No appmsg found")

    def value(*keys):
        return next(
            (
                card.findtext(k).strip()
                for k in keys
                if card.findtext(k) and card.findtext(k).strip()
            ),
            "",
        )

    data = {
        "title": value("title", "finderFeed/desc"),
        "author": value("sourcedisplayname", "finderFeed/nickname", "appinfo/appname")
        or root.findtext("appinfo/appname", ""),
        "description": value("des", "finderFeed/desc"),
        "url": value("url"),
        "app_id": value("weappinfo/appid"),
        "page": value("weappinfo/pagepath"),
        "feed_id": value("finderFeed/objectId", "finderFeed/feedId"),
    }
    kind = value("type")
    if kind in ("33", "36") or card.find("weappinfo") is not None:
        data["category"] = "mini_program"
    elif kind in ("51", "63") or card.find("finderFeed") is not None:
        data["category"] = "channels"
    elif is_article(data["url"]):
        data["category"] = "article"
    else:
        raise ValueError("Unsupported share card")
    return data


def is_article(url):
    try:
        u = urlsplit(url)
        return (
            u.scheme in ("http", "https")
            and u.netloc.lower() == "mp.weixin.qq.com"
            and (u.path == "/s" or u.path.startswith("/s/"))
            and not re.search(r"[\s\\\x00-\x1f]", url)
        )
    except (TypeError, ValueError, AttributeError):
        return False


def article_html(data, url=""):
    if len(data) > 4_000_000:
        raise ValueError("Article exceeds 4 MB")
    soup = BeautifulSoup(data, "html.parser")

    def text(selector):
        node = soup.select_one(selector)
        return node.get_text(" ", strip=True) if node else ""

    body = soup.select_one("#js_content")
    if body is None:
        raise ValueError("No public article body on this page")
    for node in body.select("script,style,noscript,iframe,form,template,object,svg"):
        node.decompose()
    result = body.get_text("\n", strip=True)
    if not result:
        raise ValueError("Article body is empty")
    return {
        "category": "article",
        "title": text("#activity-name") or text("h1") or text("title"),
        "author": text("#js_name") or text("#js_profile_qrcode .profile_nickname"),
        "text": result,
        "url": url,
        "image_count": len(body.find_all("img")),
    }


def fetch_article(url):
    url = field(url, "article URL", 4096)
    if not is_article(url) or not url.startswith("https://"):
        raise ValueError("Use a public HTTPS mp.weixin.qq.com/s article link")
    req = Request(url, headers={"Accept": "text/html", "User-Agent": "WeChat-MCP/0.2"})
    try:
        with build_opener(ProxyHandler({}), StayLocal()).open(req, timeout=12) as r:
            if r.headers.get_content_type() != "text/html":
                raise ValueError("Unexpected article format")
            html = r.read(4_000_001)
        return article_html(html.decode("utf-8-sig"), url)
    except (OSError, ValueError, RecursionError):
        return {
            "category": "article",
            "url": url,
            "title": "公众号链接",
            "notice": "正文不可用，仅保留链接。可导入已保存的网页或可见页面。",
        }


def normalize(data, coverage=None):
    if not isinstance(data, dict):
        raise ValueError("Expected an object")
    cat = category(data.get("category"))
    item = {"category": cat}
    for k in (
        "title",
        "author",
        "text",
        "description",
        "url",
        "app_id",
        "page",
        "feed_id",
        "notice",
        "origin_id",
    ):
        value = string(data.get(k), MAX_TEXT if k == "text" else 4096)
        if value:
            item[k] = value
    if item.get("url"):
        link = urlsplit(item["url"])
        if (
            link.scheme not in ("https", "http")
            or not link.hostname
            or link.username is not None
            or re.search(r"[\s\\\x00-\x1f]", item["url"])
        ):
            raise ValueError("Only web links are supported")
    for k in ("comments", "likes", "media"):
        values = data.get(k, [])
        if not isinstance(values, list) or len(values) > 200:
            raise ValueError("Expected at most 200 items in " + k)
        if values:
            item[k] = [field(v, k, 2048) for v in values]
    if not any(
        item.get(k)
        for k in ("title", "text", "description", "url", "page", "feed_id", "media")
    ):
        raise ValueError("Empty content")
    ts = data.get("timestamp")
    if ts is not None and (type(ts) is not int or not 0 <= ts <= 253402300799):
        raise ValueError("Use Unix seconds")
    if ts is not None:
        item["timestamp"] = ts
    if coverage in (
        "video_sample",
        "video_pending",
        "visible_page",
        "image_ocr",
        "article_body",
    ):
        if data.get("time_basis") == "file_modified":
            item["time_basis"] = "file_modified"
        for k in (
            "duration",
            "frames",
            "segments",
            "warnings",
            "sha256",
            "image_count",
            "has_audio",
        ):
            if k in data:
                item[k] = data[k]
    item["coverage"] = coverage or ("shared_text" if item.get("text") else "card")
    if len(json.dumps(item, ensure_ascii=False).encode()) > 800000:
        raise ValueError("Content exceeds 800 KB")
    return item


def body(item):
    lines = [
        item.get(k)
        for k in (
            "title",
            "description",
            "text",
            "url",
            "app_id",
            "page",
            "feed_id",
            "notice",
        )
    ]
    for k, label in (("likes", "赞"), ("comments", "评论"), ("media", "媒体")):
        lines.extend(label + " · " + v for v in item.get(k, []))
    return "\n".join(dict.fromkeys(v for v in lines if v))


def insert(db, item, key, from_chat=False):
    # Keep chat evidence verbatim. Index a human-readable view of the card separately.
    if from_chat:
        item = {**item, "_display": body(item)}
    db.execute(
        "INSERT OR IGNORE INTO content_items VALUES (?,?,?,?,?)",
        (
            key,
            item["category"],
            item.get("title", ""),
            item["coverage"],
            json.dumps(item, ensure_ascii=False),
        ),
    )


def save(store, data, coverage=None, images=()):
    rows = data if isinstance(data, list) else [data]
    if not 1 <= len(rows) <= 500:
        raise ValueError("Import 1–500 items at a time")
    ids = []
    added = 0
    with store.connection() as db:
        for row in rows:
            item = normalize(row, coverage)
            cat = item["category"]
            chat = "content:" + cat
            key = ident(
                "content-v1", cat, json.dumps(item, sort_keys=True, ensure_ascii=False)
            )
            stamp = item.get("timestamp", int(time.time()))
            db.execute("INSERT OR IGNORE INTO chats VALUES (?,?)", (chat, LABELS[cat]))
            added += db.execute(
                "INSERT OR IGNORE INTO messages VALUES (?,?,?,?,?,?,?)",
                (
                    key,
                    chat,
                    stamp,
                    cat,
                    item.get("author") or LABELS[cat],
                    100 + list(LABELS).index(cat),
                    body(item),
                ),
            ).rowcount
            insert(db, item, key)
            if images:
                db.executemany(
                    "INSERT OR IGNORE INTO content_frames VALUES (?,?,?)",
                    [(key, n, raw) for n, raw in enumerate(images)],
                )
            ids.append(key)
    return {"added": added, "existing": len(ids) - added, "ids": ids}


def frame(store, key, position):
    if not 0 <= position < 12:
        raise ValueError("Unknown sample frame")
    with store.connection() as db:
        row = db.execute(
            "SELECT jpeg FROM content_frames WHERE id=? AND position=?", (key, position)
        ).fetchone()
    if not row:
        raise ValueError("Unknown sample frame")
    return row[0]


def from_message(row):
    """Recognize exported share cards without fetching any URL during import."""
    raw = row.get("content") or ""
    try:
        if "wechat_content" in row:
            return normalize(row["wechat_content"])
        if not isinstance(raw, str):
            return None
        if "<appmsg" in raw and raw.lstrip().startswith("<"):
            return normalize(parse_card(raw))
        if raw.lstrip().startswith("{"):
            obj = json.loads(raw)
            if isinstance(obj, dict):
                url = obj.get("url", "")
                if obj.get("appid") and obj.get("pagepath"):
                    return normalize(
                        {
                            "category": "mini_program",
                            "title": obj.get("title"),
                            "app_id": obj["appid"],
                            "page": obj["pagepath"],
                            "author": obj.get("source"),
                        }
                    )
                if isinstance(url, str) and is_article(url):
                    return normalize(
                        {
                            "category": "article",
                            "url": url,
                            "title": obj.get("title"),
                            "description": obj.get("des"),
                            "author": obj.get("source"),
                        }
                    )
        match = re.search(r"https?://mp\.weixin\.qq\.com/s(?:/|\?)[^\s<>，。]+", raw)
        if match:
            return normalize({"category": "article", "url": match.group()})
        if row.get("type") == 3:
            return normalize({"category": "video", "title": raw[:1000] or "视频消息"})
    except (ValueError, TypeError, RecursionError):
        if "wechat_content" in row:
            raise ValueError("Invalid wechat_content extension")
    return None


def lookup(store, key):
    with store.connection() as db:
        r = db.execute(
            "SELECT c.details,m.author,m.ts,m.chat FROM content_items c JOIN messages m USING(id) WHERE c.id=?",
            (key,),
        ).fetchone()
    if r is None:
        raise ValueError("Unknown content ID")
    item = json.loads(r["details"])
    item.pop("_display", None)
    return {
        **item,
        "author": item.get("author", r["author"]),
        "id": key,
        "ts": r["ts"],
        "chat": r["chat"],
        "time_basis": item.get("time_basis", "provided")
        if "timestamp" in item or not r["chat"].startswith("content:")
        else "imported",
        "source": "wechat-mcp://content/" + key,
        "message": "wechat-mcp://messages/" + key,
    }


def search(store, kind="", query="", author="", day="", limit=20, page=1):
    if kind:
        category(kind)
    if not 1 <= limit <= 100 or not 1 <= page <= 100000:
        raise ValueError("Invalid page or limit")
    low, high = 0, 253402300800
    if day:
        low = (date.fromisoformat(day) - date(1970, 1, 1)).days * 86400
        high = low + 86400
    q = string(query, 1024)
    a = string(author, 512)
    with store.connection() as db:
        rows = db.execute(
            """WITH typed AS (
                SELECT m.id,c.category,c.title,c.coverage,m.ts,
                    coalesce(json_extract(c.details, '$.author'),m.author) AS author,
                    coalesce(json_extract(c.details, '$._display'),m.body) AS display
                FROM content_items c JOIN messages m USING(id)
                WHERE (c.category=? OR ?='') AND m.ts>=? AND m.ts<?
            )
            SELECT id,category,title,coverage,author,ts,substr(display,1,350) AS excerpt FROM typed
            WHERE instr(lower(author),lower(?)) AND instr(lower(display),lower(?))
            ORDER BY ts DESC,id DESC LIMIT ? OFFSET ?""",
            (kind, kind, low, high, a, q, limit + 1, (page - 1) * limit),
        ).fetchall()
    return {
        "items": [
            {**dict(r), "source": "wechat-mcp://content/" + r["id"]}
            for r in rows[:limit]
        ],
        "has_more": len(rows) > limit,
        "page": page,
    }


def overview(store):
    with store.connection() as db:
        counts = dict(
            db.execute("SELECT category,count(*) FROM content_items GROUP BY category")
        )
    return {cat: counts.get(cat, 0) for cat in LABELS}
