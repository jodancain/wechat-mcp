"""Read-only loopback workbench with an unguessable per-process URL."""

import json
import mimetypes
import secrets
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from . import content


def start(store, port=0):
    root = Path(__file__).with_name("assets") / "web"
    if not (root / "index.html").is_file():
        raise ValueError(
            "The workbench bundle is missing. Install the release wheel or build the frontend."
        )
    assets = {p.relative_to(root).as_posix(): p for p in root.rglob("*") if p.is_file()}
    prefix = "/" + secrets.token_urlsafe(24) + "/"

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def reply(self, code, body, kind="application/json; charset=utf-8"):
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'",
            )
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            expected_host = f"127.0.0.1:{self.server.server_port}"
            loc = urlsplit(self.path)
            if self.headers.get("Host") != expected_host or not loc.path.startswith(
                prefix
            ):
                return self.reply(404, b"{}")
            key = loc.path[len(prefix) :] or "index.html"
            if key in assets:
                kind = {
                    "js": "application/javascript",
                    "css": "text/css",
                    "html": "text/html",
                }.get(
                    key.split(".")[-1],
                    mimetypes.guess_type(key)[0] or "application/octet-stream",
                )
                return self.reply(200, assets[key].read_bytes(), kind)
            q = {k: v[0] for k, v in parse_qs(loc.query).items()}
            try:
                chat = q.get("chat", "")
                if key == "api/sync":
                    from .sync import status

                    result = status(store)
                elif key == "api/content":
                    result = content.search(
                        store,
                        q.get("kind", ""),
                        q.get("q", ""),
                        q.get("author", ""),
                        q.get("day", ""),
                        page=int(q.get("page", "1")),
                    )
                elif key == "api/item":
                    result = content.lookup(store, q.get("id", ""))
                elif key == "api/frame":
                    return self.reply(
                        200,
                        content.frame(
                            store, q.get("id", ""), int(q.get("position", "-1"))
                        ),
                        "image/jpeg",
                    )
                elif key == "api/chats":
                    paged = q.get("paged") == "1"
                    result = store.chats(
                        q.get("q", ""),
                        50 if paged else 200,
                        int(q.get("page", "1")),
                        with_more=paged,
                    )
                elif key == "api/messages":
                    result = store.records(
                        chat,
                        q.get("q", ""),
                        50,
                        int(q.get("page", "1")),
                        with_more=q.get("paged") == "1",
                    )
                elif key == "api/report":
                    result = store.report(chat, q.get("day", ""), 100)
                elif key == "api/evidence":
                    result = store.get(q.get("id", ""))
                else:
                    return self.reply(404, b"{}")
                self.reply(200, json.dumps(result, ensure_ascii=False).encode())
            except ValueError:
                self.reply(400, b'{"error":"Invalid request or unknown message"}')

    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    return server, f"http://127.0.0.1:{server.server_port}{prefix}"
