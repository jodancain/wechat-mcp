import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from wechat_mcp import content as c
from wechat_mcp import media, visible
from wechat_mcp.content_tools import inbox_path
from wechat_mcp.store import Store

LINK = "https://mp.weixin.qq.com/s/example"
MINI = """<msg><appmsg><type>33</type><title>车站</title>
<sourcedisplayname>测试站</sourcedisplayname>
<weappinfo><appid>app-example</appid><pagepath>index?p=1&amp;q=2</pagepath></weappinfo>
</appmsg></msg>"""
FEED = """<appmsg><type>51</type><finderFeed><desc>散步</desc><nickname>示例</nickname>
<objectId>123</objectId></finderFeed></appmsg>"""
PAGE = """<h1 id="activity-name">归档实验</h1><i id="js_name">纸飞机</i>
<div id="js_content"><p>第一行</p><script>alert(1)</script><img src="/ignore">
<form>hidden</form><p>第二行</p></div>"""


class ContentTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.store = Store(self.root / "archive.db")

    def test_windows_media_initializes_before_stdio_listens(self):
        import sys
        from types import SimpleNamespace

        from wechat_mcp.cli import main

        for enabled in ("WECHAT_MCP_WINDOW_EXE", "WECHAT_MCP_INBOX", None):
            env = {"WECHAT_MCP_WINDOW_EXE": "", "WECHAT_MCP_INBOX": ""}
            if enabled:
                env[enabled] = "test"
            calls = []

            def load(name):
                calls.append(name)
                raise ImportError()

            system = SimpleNamespace(name="nt", getenv=os.getenv)
            with (
                patch.dict(os.environ, env),
                patch.object(media, "os", system),
                patch.object(media, "import_module", side_effect=load),
                patch("wechat_mcp.server.build_server") as server,
                patch.object(
                    sys, "argv", ["wechat-mcp", "--db", str(self.store.path), "serve"]
                ),
            ):
                server.return_value.run.side_effect = lambda transport: calls.append(
                    transport
                )
                main()
            self.assertEqual(calls, ["numpy", "stdio"] if enabled else ["stdio"])

    def test_five_sources_paging_and_evidence(self):
        data = [
            {
                "category": "moments",
                "author": "A",
                "text": "周末",
                "comments": ["下午见"],
                "likes": ["B"],
                "timestamp": 3600,
            },
            c.parse_card(MINI),
            c.parse_card(FEED),
            c.parse_card(f"<appmsg><url>{LINK}</url></appmsg>"),
            {"category": "video", "title": "旅行"},
        ]
        result = c.save(self.store, data)
        self.assertEqual(result["added"], 5)
        self.assertEqual(c.save(self.store, data)["existing"], 5)
        self.assertEqual(c.overview(self.store), dict.fromkeys(c.LABELS, 1))
        first = c.search(self.store, "moments", "下午", "a", "1970-01-01")["items"][0]
        self.assertEqual(first["id"], result["ids"][0])
        self.assertIn("赞 · B", self.store.get(first["id"])["body"])
        self.assertEqual(
            c.lookup(self.store, result["ids"][1])["page"], "index?p=1&q=2"
        )
        self.assertEqual(c.lookup(self.store, result["ids"][2])["feed_id"], "123")
        self.assertEqual(c.lookup(self.store, result["ids"][3])["coverage"], "card")
        self.assertTrue(c.search(self.store, limit=4)["has_more"])
        self.assertEqual(len(c.search(self.store, limit=4, page=2)["items"]), 1)

    def test_batch_rolls_back_and_cannot_forge_coverage(self):
        good = {
            "category": "moments",
            "text": "example",
            "coverage": "article_body",
            "frames": [{}],
        }
        for invalid in (
            {"category": "bogus"},
            dict(good, comments="bad"),
            dict(good, timestamp=True),
            dict(good, url="javascript:alert(1)"),
        ):
            with self.assertRaises(ValueError):
                c.save(self.store, [good, invalid])
        self.assertEqual(self.store.stats()["messages"], 0)
        item = c.normalize(good)
        self.assertNotIn("frames", item)
        self.assertEqual(item["coverage"], "shared_text")

    def test_chatlab_keeps_verbatim_messages_and_card_authors(self):
        base = {"timestamp": 1024, "type": 99, "sender": "Forwarder"}
        rows = [
            dict(base, content=MINI),
            dict(base, content=FEED),
            dict(base, content=LINK),
            dict(base, content=None, type=3),
            dict(
                base,
                content="posted",
                wechat_content={"category": "moments", "text": "附加文字"},
            ),
        ]
        with patch.object(c, "build_opener", side_effect=AssertionError):
            self.store.import_rows("demo", "Demo", rows)
            with self.store.connection() as db:
                db.execute("DELETE FROM content_items")
            self.assertEqual(self.store.import_rows("demo", "Demo", rows)["added"], 0)
        self.assertEqual(c.overview(self.store), dict.fromkeys(c.LABELS, 1))
        hit = c.search(self.store, author="测试站")["items"][0]
        self.assertEqual(self.store.get(hit["id"])["body"], MINI)
        self.assertEqual(len(c.search(self.store, query="附加文字")["items"]), 1)
        self.assertNotIn("_display", c.lookup(self.store, hit["id"]))
        self.assertEqual(c.lookup(self.store, hit["id"])["chat"], "demo")

    def test_card_parser_rejects_xml_entity_and_unrelated_cards(self):
        for xml in (
            '<!DOCTYPE a [<!ENTITY x "data">]><appmsg><title>&x;</title></appmsg>',
            "<appmsg>",
            "<appmsg><url>https://example.org</url></appmsg>",
        ):
            with self.assertRaises(ValueError):
                c.parse_card(xml)

    def test_article_allowlist_and_body(self):
        with patch.object(c, "build_opener") as opener:
            for url in (
                "http://mp.weixin.qq.com/s/test",
                LINK.replace(".com", ".com.example.org"),
                LINK.replace(".com", ".com@localhost"),
                "https://127.0.0.1/s/a",
                LINK + "\nBad",
                "file:///test",
            ):
                with self.assertRaises(ValueError):
                    c.fetch_article(url)
            opener.assert_not_called()
            response = opener.return_value.open.return_value.__enter__.return_value
            response.headers.get_content_type.return_value = "text/html"
            response.read.return_value = PAGE.encode()
            article = c.fetch_article(LINK)
            self.assertEqual(article["text"], "第一行\n第二行")
            self.assertEqual(article["image_count"], 1)
            self.assertEqual(article["author"], "纸飞机")
            for page in (b"verification", b"x" * 4000001):
                response.read.return_value = page
                self.assertNotIn("text", c.fetch_article(LINK))
            opener.return_value.open.side_effect = OSError
            self.assertIn("notice", c.fetch_article(LINK))
            with self.assertRaises(ValueError):
                c.StayLocal().redirect_request()
        saved = self.root / "saved.html"
        saved.write_text(PAGE, encoding="utf-8")
        key = media.ingest_file(self.store, saved)["ids"][0]
        self.assertEqual(c.lookup(self.store, key)["coverage"], "article_body")

    def test_inbox_rejects_outside_paths_and_links(self):
        with patch.dict(os.environ, WECHAT_MCP_INBOX=str(self.root)):
            file = self.root / "sample.txt"
            file.write_text("公开页面", encoding="utf-8")
            self.assertEqual(inbox_path(file.name), file.resolve())
            self.assertEqual(
                media.ingest_file(self.store, file, "mini_program")["added"], 1
            )
            for invalid in (
                "..",
                "../outside",
                "sub\\file",
                "C:sample",
                "sample.txt:stream",
                ".env",
                "sample.txt.",
            ):
                with self.assertRaises(ValueError):
                    inbox_path(invalid)
            (self.root / "linked").hardlink_to(file)
            with self.assertRaises(ValueError):
                inbox_path(file.name)

    def test_only_explicit_image_crops(self):
        self.assertEqual(
            visible.crop_bounds("20,0,60,100", 640, 480), (128, 0, 384, 480)
        )
        for region in ("", "0,0,101,100", "12,0,11,92", "0,0,1,1"):
            with self.assertRaises(ValueError):
                visible.crop_bounds(region, 48, 48)
        import asyncio

        from wechat_mcp.server import build_server

        with patch.dict(os.environ, WECHAT_MCP_WINDOW_EXE=""):
            self.assertNotIn(
                "get_visible_wechat_image",
                {t.name for t in asyncio.run(build_server(self.store).list_tools())},
            )
        with (
            patch.dict(os.environ, WECHAT_MCP_WINDOW_EXE="test"),
            patch.object(visible, "window_image", return_value=b"image") as grab,
        ):
            app = build_server(self.store)
            asyncio.run(
                app.call_tool(
                    "get_visible_wechat_image",
                    {"window_title": "WeChat", "region": "10,0,90,100"},
                )
            )
            grab.assert_called_once_with("WeChat", "10,0,90,100", preview=True)
            self.assertEqual(self.store.stats()["messages"], 0)

    def test_verified_foreground_and_ocr(self):
        exe = self.root / "WeChatAppEx.exe"
        visible.check_window(exe, exe, "Mini", "Mini")
        for args in (
            (exe, exe, "WeChat", "Mini"),
            (exe, self.root / "other" / exe.name, "Mini", "Mini"),
            (exe, "", "Mini", "Mini"),
            (exe, exe, "", ""),
        ):
            with self.assertRaises(ValueError):
                visible.check_window(*args)
        with (
            patch.object(visible, "window_image", return_value=b"test") as capture,
            patch.object(media, "ocr", return_value="欢迎"),
        ):
            key = visible.capture(
                self.store, "mini_program", "Mini", region="0,10,99,90"
            )["ids"][0]
            capture.assert_called_once_with("Mini", "0,10,99,90")
            item = c.lookup(self.store, key)
            self.assertEqual((item["coverage"], item["text"]), ("visible_page", "欢迎"))
        with patch.object(media, "ocr", return_value=""):
            with self.assertRaises(ValueError):
                media.screenshot(b"x", "moments")

    def test_sampled_video_with_transcript_and_frames(self):
        path = self.root / "local.mp4"
        path.write_bytes(b"fixture")
        probe = json.dumps(
            {
                "format": {"duration": "620"},
                "streams": [
                    {"codec_type": "video", "width": 640, "height": 480},
                    {"codec_type": "audio"},
                ],
            }
        ).encode()
        segments = [{"start": 0.2, "end": 1.0, "text": "声音"}]
        with (
            patch.object(media.shutil, "which", side_effect=lambda x: x),
            patch.object(
                media, "decode", side_effect=[probe, b"jpeg1", b"jpeg2", b""]
            ) as decode,
            patch.object(media, "transcribe", return_value=segments),
            patch.object(media, "ocr", return_value="字幕"),
        ):
            result = media.ingest_file(self.store, path, "channels", samples=2)
            self.assertIn("transcript_limited_to_first_600s", result["warnings"])
            self.assertTrue(
                all("file,pipe" in call.args[0] for call in decode.call_args_list)
            )
            self.assertIn("600", decode.call_args.args[0])
        key = result["ids"][0]
        self.assertEqual(c.frame(self.store, key, 1), b"jpeg2")
        self.assertEqual(c.lookup(self.store, key)["frames"][0]["second"], 155)
        self.assertEqual(c.search(self.store, query="声音")["items"][0]["id"], key)
        self.assertEqual(c.search(self.store, query="字幕")["items"][0]["id"], key)
        with self.assertRaises(ValueError):
            c.frame(self.store, key, 2)
        with self.assertRaises(ValueError):
            media.inspect_video(path, samples=0)
        with patch.object(media.shutil, "which", return_value=None):
            with self.assertRaisesRegex(ValueError, "ffmpeg"):
                media.inspect_video(path)

    def test_no_audio_and_missing_ocr_are_explicit(self):
        path = self.root / "silent.mp4"
        path.write_bytes(b"x")
        probe = b'{"format":{"duration":1},"streams":[{"codec_type":"video"}]}'
        with (
            patch.object(media.shutil, "which", return_value="decode"),
            patch.object(media, "decode", side_effect=[probe, b"frame"]),
            patch.object(media, "ocr", side_effect=ImportError),
        ):
            result = media.ingest_file(self.store, path, samples=1)
        self.assertEqual(
            set(result["warnings"]),
            {"frame_ocr_unavailable", "silent_video", "metadata_only"},
        )
