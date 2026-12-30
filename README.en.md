# WeChat MCP

Search locally imported WeChat conversations from an MCP assistant. Reports quote messages and link back to each original using a stable resource URI. The bundled Vue workbench shows conversations, a message timeline, decisions and action items.

[中文](README.md) · [Release downloads](https://github.com/jodancain/wechat-mcp/releases/tag/v0.3.0)

The [ecosystem notes (Chinese)](docs/ecosystem.md) distinguish runtime dependencies, format support and related projects.

![A synthetic conversation with decisions linked to their original messages](docs/workbench.png)

## Quick start

Download the wheel from the release page. From its directory, run these commands with Python 3.11 or newer in a virtual environment:

```console
python -m pip install ./jodancain_wechat_mcp-0.3.0-py3-none-any.whl
wechat-mcp demo
wechat-mcp web
```

Find a conversation by name or ID in the sidebar, or page through the full list. Select a report item to open its original text. The synthetic studio conversation contains three messages on 5 December 2025 UTC. Run `wechat-mcp report --chat demo-studio --day 2025-12-05` to print the report.

## Import and connect

Run `wechat-mcp import export.json --chat-id my-team` with a ChatLab 0.0.2 WeChat JSON export, up to 32 MiB per file. Use a stable chat ID across imports. Group IDs can come from the export. Text and media descriptions are retained. An import is a single SQLite transaction. Repeating a full import preserves message IDs.

Configure a stdio client with the absolute path to the installed executable and the argument `serve`. Hermes can launch the same executable. `list_wechat_conversations`, `get_wechat_records`, `search_wechat_knowledge` and `preview_daily_summary` accept conversation filters. Use `get_message_evidence` or a `wechat-mcp://messages/{message_id}` resource to verify a quotation. The local report groups quoted text by simple decision and action markers. The MCP host controls any model-assisted analysis.

The archive defaults to `~/.wechat-mcp/records.sqlite3`. Use the global `--db` option before a subcommand or set `WECHAT_MCP_DB` to choose another archive. Each web session uses a random URL on IPv4 loopback. Share imported records only with clients you intend to use.

## Moments, Official Accounts, Mini Programs, Channels and chat videos

The Content Library (内容库) separates shared cards, text, visible OCR, article bodies and sampled video. Use `wechat-mcp ingest posts.json`, `wechat-mcp ingest saved-article.html` or `wechat-mcp ingest card.xml`. Query `search_wechat_content`, `get_wechat_content` and `preview_wechat_digest`. Each result has a `wechat-mcp://content/{id}` reference. A public article blocked by verification remains a link.

Use `python -m pip install ".[media]"` from the source directory for optional local OCR and transcription. Install FFmpeg and ffprobe on PATH and supply a cached faster-whisper model. Then run `wechat-mcp ingest clip.mp4 --kind video --samples 10`. Up to 12 frames and the first 600 seconds of speech can be sampled. Use `get_wechat_video_frame` to inspect a JPEG. A Channels share card alone does not supply a media file.

Set `WECHAT_MCP_INBOX` to a dedicated absolute directory to enable `import_wechat_file`. On Windows, set `WECHAT_MCP_WINDOW_EXE` to verified full paths separated by semicolons to enable foreground OCR and one-off image crops. Only enable these for trusted clients. See the [input examples and tool list](docs/content.md).

## Incremental sync

Configure a [local source](docs/sync.md) and run `wechat-mcp sync watch` alongside the MCP client. The worker polls append-only WeChatAI application archives, ChatLab exports, JSONL events, explicit content folders and month-based MP4 caches. The workbench and `wechat_sync_status` report the archive cutoff, heartbeat and video backlog. Stop the worker with `wechat-mcp sync stop`.

On Windows, calibrated foreground OCR is an optional source of page excerpts. It cannot recover unopened conversations. Keep the original export for independent verification. File modification times are labeled separately from message times.

## Windows and migration

To import one conversation from an existing WeChatAI application archive, run `wechat-mcp import-legacy existing-archive.sqlite --talker project-id --name "Project"`. The source is opened read-only and validated against the old application's schema. For optional local AI answers, set `WECHAT_MCP_OLLAMA_MODEL` to an already-installed Ollama model and restart the MCP server. The `ask_conversation` tool sends excerpts of up to 24 selected records to the loopback model endpoint and resolves returned citation IDs against those records.

The optional desktop adapter checks the foreground application, conversation label, editor and send control. A local operator previews the exact text and confirms the recipient. Real WeChat builds require a locally verified UI Automation profile. The [Windows guide](docs/windows.md) includes the profile format, failure behavior and compatibility scope. Existing WeChatAI operators can enable a loopback bridge for knowledge search, maintenance and report delivery. See the [migration notes](docs/migration.md).

## Development

Use Node.js 22.12+ for the workbench. Run `npm --prefix workbench ci`, `npm --prefix workbench run build`, `python -m pip install build` and `python -m build`. Install the generated wheel and run `python -m unittest discover -s tests -v`. The wheel includes the built UI. To uninstall, run `python -m pip uninstall jodancain-wechat-mcp`. Manage the local archive separately.
