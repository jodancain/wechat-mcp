"""Test the wheel's workbench in an isolated browser profile with synthetic data."""

import argparse
import os
import subprocess
import tempfile
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


def run(cli, screenshot):
    with tempfile.TemporaryDirectory() as d:
        argv = [str(cli), "--db", str(Path(d) / "test.db")]
        subprocess.run(argv + ["demo"], check=True, capture_output=True)
        server = subprocess.Popen(
            argv + ["web", "--no-browser"], stdout=subprocess.PIPE, text=True
        )
        try:
            url = server.stdout.readline().strip()
            assert url.startswith("http://127.0.0.1:")
            with sync_playwright() as p:
                options = {"headless": True}
                if os.environ.get("WECHAT_TEST_BROWSER"):
                    options["executable_path"] = os.environ["WECHAT_TEST_BROWSER"]
                browser = p.chromium.launch(**options)
                page = browser.new_page(
                    viewport={"width": 1280, "height": 720}, device_scale_factor=1
                )
                errors = []
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.goto(url)
                page.get_by_role("heading", name="纸飞机工作室 · 合成样例").wait_for()
                page.get_by_role(
                    "button", name="决定：周五交付绿色封面，我来定稿。 查看原文 ↗"
                ).wait_for()
                assert page.locator("article").count() == 3
                if screenshot:
                    page.screenshot(path=screenshot)
                page.get_by_role("textbox", name="搜索消息").fill("封面")
                page.get_by_role("button", name="搜索", exact=True).click()
                expect(page.locator("article")).to_have_count(1)
                page.get_by_role(
                    "button", name="决定：周五交付绿色封面，我来定稿。 查看原文 ↗"
                ).click()
                dialog = page.get_by_role("dialog", name="消息原文")
                dialog.wait_for()
                assert "wechat-mcp://messages/" in dialog.inner_text()
                assert "林叶（示例）" in dialog.inner_text()
                page.get_by_role("button", name="关闭").click()
                find = page.get_by_role("textbox", name="查找会话")
                find.fill("nonexistent-room")
                find.press("Enter")
                page.get_by_role("heading", name="未找到会话").wait_for()
                find.fill("demo-studio")
                find.press("Enter")
                page.get_by_role("heading", name="纸飞机工作室 · 合成样例").wait_for()
                expect(page.get_by_role("button", name="下一页", exact=True)).to_be_disabled()
                page.set_viewport_size({"width": 375, "height": 812})
                assert page.evaluate(
                    "document.documentElement.scrollWidth <= innerWidth"
                )
                assert not errors, errors
                browser.close()
        finally:
            server.terminate()
            server.wait(timeout=10)
    print("Verified workbench import, search, citation navigation and mobile width")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--cli", required=True, type=Path)
    parser.add_argument("--screenshot", type=Path)
    args = parser.parse_args()
    run(args.cli, args.screenshot)
