"""Fixed loopback routes for operators with an existing WeChatAI backend."""

import ipaddress
import json
import os
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener


class StayLocal(HTTPRedirectHandler):
    def redirect_request(self, *args):
        raise ValueError("Legacy backend redirects are disabled")


def register_legacy(app, store=None):
    base = os.environ.get("WECHAT_MCP_LEGACY_URL", "").rstrip("/")
    if not base:
        return
    url = urlsplit(base)
    if (
        url.scheme not in ("http", "https")
        or not url.hostname
        or not ipaddress.ip_address(url.hostname).is_loopback
        or url.username
        or url.password
        or url.query
        or url.fragment
        or url.path
    ):
        raise ValueError("Use a loopback IP origin for WECHAT_MCP_LEGACY_URL")
    opener = build_opener(ProxyHandler({}), StayLocal())

    def call(path, method="GET", query=None, payload=None):
        headers = {"Accept": "application/json"}
        key = os.environ.get("WECHAT_MCP_LEGACY_KEY")
        if key:
            headers["Authorization"] = "Bearer " + key
        data = json.dumps(payload).encode() if payload is not None else None
        if data is not None:
            headers["Content-Type"] = "application/json"
        target = base + path + ("?" + urlencode(query) if query else "")
        request = Request(target, method=method, headers=headers, data=data)
        with opener.open(request, timeout=20) as response:
            raw = response.read(2_000_001)
        if len(raw) > 2_000_000:
            raise ValueError("Response too large")
        return json.loads(raw)

    @app.tool()
    def legacy_project_status() -> dict:
        """Check the configured service and its enabled components."""
        return call("/open/v1/project/status")

    @app.tool()
    def legacy_conversations(search: str = "", limit: int = 100) -> dict:
        """Resolve a conversation in the operator's existing synchronized archive."""
        rows = call("/open/v1/records/conversations")
        if not isinstance(rows, list):
            raise ValueError("Unexpected conversation response")
        matches = [
            r
            for r in rows
            if any(
                search.casefold() in str(r.get(k, "")).casefold()
                for k in ("talker", "nickname", "remark", "display_name")
            )
        ]
        return {
            "total_matches": len(matches),
            "items": matches[: max(1, min(limit, 200))],
        }

    @app.tool()
    def legacy_conversation_history(
        talker: str, search: str = "", limit: int = 50, page: int = 1
    ) -> dict:
        """Read one page of already synchronized records from the chosen conversation."""
        if not talker.strip():
            raise ValueError("A conversation ID is required")
        return call(
            "/open/v1/records/by-talker",
            query={
                "talker": talker,
                "search": search,
                "page": max(1, page),
                "page_size": max(1, min(limit, 200)),
            },
        )

    @app.tool()
    def legacy_knowledge_status() -> dict:
        """Return coverage of the authenticated local archive."""
        return call("/open/v1/knowledge/status")

    @app.tool()
    def import_legacy_shares(talker: str, page: int = 1, limit: int = 50) -> dict:
        """Index recognized cards and video descriptions from one selected legacy conversation page."""
        from .content import from_message, save

        records = legacy_conversation_history(talker, limit=limit, page=page)
        rows = (
            records.get("messages", records.get("items"))
            if isinstance(records, dict)
            else records
        )
        if not isinstance(rows, list):
            raise ValueError("Invalid message page")
        found = []
        for row in rows:
            if not isinstance(row, dict):
                continue
            for field in ("content", "display_content"):
                raw = row.get(field)
                if isinstance(raw, dict):
                    raw = json.dumps(raw, ensure_ascii=False)
                if not isinstance(raw, str) or not raw:
                    continue
                item = from_message(
                    {"content": raw, "type": 3 if row.get("type") in (43, 62) else 99}
                )
                if item:
                    if type(row.get("create_time")) is int:
                        item["timestamp"] = row["create_time"]
                    if row.get("id") is not None:
                        item["origin_id"] = str(row["id"])
                    found.append(item)
                    break
        return {
            "scanned": len(rows),
            **(save(store, found) if found else {"added": 0, "existing": 0, "ids": []}),
        }

    @app.tool()
    def legacy_knowledge_search(query: str, talker: str = "", limit: int = 12) -> dict:
        """Query the operator-configured local WeChatAI knowledge index."""
        return call(
            "/open/v1/knowledge/search",
            "POST",
            payload={
                "query": query,
                "talker": talker,
                "limit": max(1, min(limit, 30)),
                "use_embedding": True,
            },
        )

    if os.environ.get("WECHAT_MCP_ENABLE_MAINTENANCE") == "1":

        @app.tool()
        def embed_wechat_knowledge(limit: int = 64) -> dict:
            """Request indexing in the configured legacy service and its configured model."""
            return call(
                "/open/v1/knowledge/embed-now",
                "POST",
                {"limit": max(1, min(limit, 256))},
            )

        @app.tool()
        def enrich_wechat_knowledge(
            hours: int = 24, limit: int = 200, max_links: int = 0, max_images: int = 0
        ) -> dict:
            """Run the opted-in legacy enrichment job on a bounded batch."""
            return call(
                "/open/v1/knowledge/enrich-now",
                "POST",
                {
                    "hours": max(0, hours),
                    "limit": max(1, min(limit, 2000)),
                    "max_links": max(0, min(max_links, 80)),
                    "max_images": max(0, min(max_images, 20)),
                },
            )

    if os.environ.get("WECHAT_MCP_ENABLE_REPORT_DELIVERY") == "1":

        @app.tool()
        def send_daily_summary_now() -> dict:
            """Request immediate delivery to the destination configured in the legacy service."""
            return call("/api/agent/daily-summary/run", "POST")

        @app.tool()
        def configure_daily_summary(
            enabled: bool | None = None,
            time: str | None = None,
            hours: int | None = None,
        ) -> dict:
            """Change the explicitly enabled legacy report schedule."""
            from datetime import time as clock_time

            payload = {}
            if time is not None:
                clock_time.fromisoformat(time)
                payload["time"] = time
            if hours is not None:
                payload["hours"] = max(0, hours)
            if enabled is not None:
                payload["enabled"] = enabled
            if not payload:
                raise ValueError("Choose a report setting to update")
            return call(
                "/api/agent/daily-summary/config",
                "POST",
                payload=payload,
            )
