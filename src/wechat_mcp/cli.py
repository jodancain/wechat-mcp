import argparse
import json
import sys
import time
import webbrowser
from pathlib import Path

from . import __version__
from .store import Store


def main():
    from . import content

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(prog="wechat-mcp")
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("--db", help="Local archive path (also WECHAT_MCP_DB)")
    commands = parser.add_subparsers(dest="action")
    commands.add_parser("serve", help="Start an MCP server on stdio (default)")
    commands.add_parser("demo", help="Import the bundled synthetic conversation")
    importer = commands.add_parser(
        "import", help="Import a user-selected ChatLab JSON file"
    )
    importer.add_argument("file", type=Path)
    importer.add_argument(
        "--chat-id", help="Stable conversation key, required when groupId is absent"
    )
    commands.add_parser("status")
    watcher = commands.add_parser(
        "sync", help="Run or inspect an opt-in local sync worker"
    )
    watcher.add_argument("mode", choices=["watch", "once", "status", "stop"])
    watcher.add_argument(
        "--config", type=Path, default=Path.home() / ".wechat-mcp" / "sync.json"
    )
    files = commands.add_parser(
        "ingest", help="Index a shared card, exported page, screenshot or video"
    )
    files.add_argument("file", type=Path)
    files.add_argument("--kind", choices=content.LABELS, default="")
    files.add_argument("--author", default="")
    files.add_argument("--title", default="")
    files.add_argument("--samples", type=int, default=8)
    files.add_argument("--no-asr", action="store_true")
    article = commands.add_parser(
        "article", help="Save a public WeChat article or a link-only fallback"
    )
    article.add_argument("url")
    visible = commands.add_parser(
        "capture", help="Read the selected foreground WeChat page using local OCR"
    )
    visible.add_argument("kind", choices=content.LABELS)
    visible.add_argument("--window-title", required=True)
    visible.add_argument("--author", default="")
    visible.add_argument(
        "--region", default="", help="left,top,right,bottom percentages"
    )
    visible.add_argument("--delay", type=int, default=5, choices=range(31))
    topics = commands.add_parser("content", help="Browse the content archive")
    topics.add_argument("--kind", choices=content.LABELS, default="")
    topics.add_argument("--author", default="")
    topics.add_argument("--day", default="")
    topics.add_argument("--search", default="")
    topics.add_argument("--page", type=int, default=1)
    topics.add_argument("--id", default="")
    legacy = commands.add_parser(
        "import-legacy",
        help="Import a selected conversation from an existing WeChatAI application archive",
    )
    legacy.add_argument("file", type=Path)
    legacy.add_argument("--talker", required=True)
    legacy.add_argument("--name", help="Display name in the new archive")
    commands.add_parser("chats")
    search = commands.add_parser("search")
    search.add_argument("text")
    search.add_argument("--chat", default="")
    report = commands.add_parser("report")
    report.add_argument("--chat", default="")
    report.add_argument("--day", default="", help="UTC date YYYY-MM-DD")
    evidence = commands.add_parser("evidence")
    evidence.add_argument("id")
    web = commands.add_parser("web")
    web.add_argument("--port", type=int, default=0)
    web.add_argument("--no-browser", action="store_true")
    desk = commands.add_parser(
        "desktop", help="Check a foreground conversation or submit a reviewed reply"
    )
    desk.add_argument("operation", choices=["probe", "send"])
    desk.add_argument("--profile", type=Path, required=True)
    desk.add_argument("--recipient", required=True)
    desk.add_argument(
        "--chat-id",
        required=True,
        help="Independent ID visibly exposed by the target conversation",
    )
    desk.add_argument("--text", default="")
    desk.add_argument(
        "--delay", type=int, choices=range(0, 31), default=5, metavar="0..30"
    )
    args = parser.parse_args()
    try:
        if args.action == "desktop":
            from .windows import invoke, prepare_draft

            draft = prepare_draft(
                args.recipient, args.text if args.operation == "send" else "(probe)"
            )
            draft["chat_id"] = args.chat_id
            if args.operation == "send":
                if not sys.stdin.isatty():
                    raise ValueError(
                        "An interactive terminal is required for confirmation"
                    )
                print(json.dumps(draft, ensure_ascii=False, indent=2))
                if (
                    input("Type the exact recipient to submit this draft: ")
                    != args.recipient
                ):
                    raise ValueError("Recipient confirmation did not match")
            print(
                f"Activate the target conversation within {args.delay} seconds.",
                file=sys.stderr,
                flush=True,
            )
            time.sleep(args.delay)
            result = invoke(args.profile, draft, args.operation)
        else:
            store = Store(args.db)
            if args.action in ("serve", None):
                from .media import prepare_stdio_media
                from .server import build_server

                prepare_stdio_media()
                build_server(store).run(transport="stdio")
                return
            if args.action == "web":
                from .web import start

                server, url = start(store, args.port)
                with server:
                    print(url, flush=True)
                    if not args.no_browser:
                        webbrowser.open(url)
                    server.serve_forever()
                return
            if args.action == "sync":
                from . import sync

                if args.mode == "status":
                    result = sync.status(store)
                elif args.mode == "stop":
                    result = sync.stop(store)
                else:
                    result = sync.run(
                        store, sync.config(args.config), args.mode == "once"
                    )
            elif args.action == "ingest":
                from .media import ingest_file

                result = ingest_file(
                    store,
                    args.file,
                    args.kind,
                    args.title,
                    args.author,
                    args.samples,
                    not args.no_asr,
                )
            elif args.action == "article":
                row = content.fetch_article(args.url)
                result = content.save(
                    store, row, "article_body" if row.get("text") else "card"
                )
                result["coverage"] = "article_body" if row.get("text") else "card"
            elif args.action == "content":
                result = (
                    content.lookup(store, args.id)
                    if args.id
                    else content.search(
                        store,
                        args.kind,
                        args.search,
                        args.author,
                        args.day,
                        page=args.page,
                    )
                )
            elif args.action == "capture":
                from .visible import capture

                time.sleep(args.delay)
                result = capture(
                    store, args.kind, args.window_title, args.author, args.region
                )
            elif args.action == "demo":
                result = store.import_file(
                    Path(__file__).with_name("assets") / "demo.json"
                )
            elif args.action == "import":
                result = store.import_file(args.file, args.chat_id)
            elif args.action == "import-legacy":
                from .migration import import_archive

                result = import_archive(store, args.file, args.talker, args.name)
            elif args.action == "status":
                result = store.stats()
            elif args.action == "chats":
                result = store.chats()
            elif args.action == "search":
                result = store.records(args.chat, args.text)
            elif args.action == "report":
                result = store.report(args.chat, args.day)
            else:
                result = store.get(args.id)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except (ValueError, OSError) as error:
        parser.exit(2, f"wechat-mcp: {error}\n")
    except KeyboardInterrupt:
        return
