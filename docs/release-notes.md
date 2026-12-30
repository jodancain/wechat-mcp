# WeChat MCP 0.3.0

新增本机增量同步。支持读取 WeChatAI 应用归档、ChatLab 导出、逐行追加的 JSONL、五类内容收件目录和按月保存的视频。工作台可分别查看进程心跳、归档日期、聊天页面摘录与视频待处理量。

[同步指南](https://github.com/jodancain/wechat-mcp/blob/v0.3.0/docs/sync.md)提供可运行的示例。已有用户可以继续使用原来的 `serve` 和 `web` 命令。监控需要另行配置并启动 `sync watch`。Windows 前台识别需校准，未打开的聊天和没有提供的历史消息无法靠 OCR 补齐。

This release adds an opt-in incremental worker, persistent checkpoints, foreground excerpts and a resumable local video queue. Use `wechat_sync_status` for coverage, or `wechat-mcp sync stop` to request shutdown. File dates and OCR observation times are distinct from original message timestamps.

Install the wheel on Python 3.11+. See the [English guide](https://github.com/jodancain/wechat-mcp/blob/v0.3.0/README.en.md) for optional media dependencies. Compare downloads with `SHA256SUMS.txt`.
