# 从 WeChatAI 迁移

WeChat MCP 源自 [WeChatAI](https://github.com/jodancain/wwwwcccccddddd/tree/d7a3da699799ace5b54fbcdf0428ed2061bab928) 的聊天工作台、记录查询、知识检索及日报需求。旧仓继续承载原应用、历史提交和旧版部署说明。此版本的源码与测试可独立安装。

| 旧能力 | v0.3.0 使用方式 |
|---|---|
| 项目状态、会话和历史记录 | `wechat_project_status`、`list_wechat_conversations`、`get_wechat_records` 使用当前导入库 |
| 针对某个联系人的上下文、历史、搜索 | 将会话 ID 传给 `get_conversation_context`、`get_wechat_records` 或 `search_wechat_knowledge` |
| 知识检索与模型辅助 | 默认做本地子串匹配。接旧服务做语义检索时使用 `legacy_knowledge_search`；MCP 宿主可进一步总结 |
| RAG、视觉与文本索引 | 旧服务可选开启 `enrich_wechat_knowledge`、`embed_wechat_knowledge`，具体模型、解析器和费用由旧服务配置决定 |
| 日报状态与预览 | `daily_summary_status`、`preview_daily_summary` 支持本地按需预览，展示带出处的决定、待办及讨论 |
| 投递、定时报告 | 显式开启旧服务集成后，`configure_daily_summary`、`send_daily_summary_now` 使用旧服务已配置的目的地 |
| 三栏聊天界面 | `wechat-mcp web` 打开 Vue 工作台，支持会话、分页、搜索、按日摘要、原文回查 |
| 自动回复、发送 | `draft_wechat_reply` 只产生可核对的草稿；操作者可通过 Windows CLI 提交 |
| Hermes、模型提供商 | Hermes 等宿主启动标准 stdio 服务，使用宿主已选的模型。云端处理范围取决于宿主配置 |
| 朋友圈、公众号、小程序、视频号、微信视频 | [内容库](content.md)支持分享卡、前台页面、保存的文章和本地视频。`import_legacy_shares` 只提取指定会话的一页可识别分享与视频说明 |
| 历史归档服务 | `legacy_project_status` 与 `legacy_knowledge_status` 查看服务和知识库状态。归档内容的更新日期取决于来源 |
| 增量同步和补录 | [本地同步进程](sync.md)支持应用归档、显式导出、前台摘录和视频目录。上游未提供的历史记录无法从空缺时段自动生成 |
| 模型训练和独立 Agent 面板 | 由原项目维护 |

## 配置旧服务

仅连接由操作者维护的现有服务。用环境变量 `WECHAT_MCP_LEGACY_URL` 设置回环 IP 地址及端口，例如 `http://127.0.0.1:8080`。按旧服务要求，通过进程环境提供 `WECHAT_MCP_LEGACY_KEY`。先通过 `legacy_knowledge_search` 做只读查询；它沿用旧版 `/open/v1/knowledge/search` 的 POST 结构。

设置 `WECHAT_MCP_ENABLE_MAINTENANCE=1` 开启索引任务。设置 `WECHAT_MCP_ENABLE_REPORT_DELIVERY=1` 开启后端的报告投递和定时配置。启用投递意味着 MCP 客户端可以触发发往既有接收方的报告，请先在旧服务核对接收方。重新启动 stdio 进程使配置生效。桥接超时后应先在后台核对任务状态。

## 数据和返回值

新工具返回会话 ID、消息 ID、Unix 秒、作者、正文和可回查的资源 URI。对结果页默认最多读取 200 条。与旧 API 交互的调用方应核对字段、默认时间范围和分页。ChatLab 文件没有平台消息 ID 时，采用会话、作者、时间、类型、正文及同内容出现次数生成引用；分批导入具有完全相同属性的重复消息时，提供稳定的 `platformMessageId` 可以消除歧义。日期筛选使用 UTC。

格式参考 [ChatLab JSON](https://github.com/ChatLab/ChatLab/blob/main/docs/en/standard/chatlab-format.md)。桌面适配参考了 [Windows-MCP 的发布记录](https://github.com/CursorTouch/Windows-MCP/releases/tag/v0.9.1) 中的焦点、文本输入及超时问题。项目使用自身的窗口和收件人校验，支持范围以[兼容表](windows.md)为准。
