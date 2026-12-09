import argparse
import json
import sys
import time
import webbrowser
from pathlib import Path

from . import __version__
from .store import Store


def main():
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
                from .server import build_server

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
            if args.action == "demo":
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
