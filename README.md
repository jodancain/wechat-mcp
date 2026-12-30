# WeChat MCP

用 MCP 搜索自己导入的微信记录。问一句「项目群决定了什么？」，可以看到原话、发言人、时间和可回查的消息引用。附带一个本地 Vue 工作台，可以从摘要直接打开对应消息。

[English](README.en.md) · [迁移与兼容性](docs/migration.md) · [Windows 桌面适配](docs/windows.md) · [下载 v0.3.0](https://github.com/jodancain/wechat-mcp/releases/tag/v0.3.0)

[相关项目与集成范围](docs/ecosystem.md)列出了 Windows-MCP、ChatLab、WeChat Radar 和旧版 WeChatAI 分别与本项目的关系。

![合成项目群的消息、决定及原文入口](docs/workbench.png)

## 在 Windows 上试用

安装 Python 3.11 或更高版本。从 Release 下载 wheel，在下载目录运行：

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python -m pip install .\jodancain_wechat_mcp-0.3.0-py3-none-any.whl
.\.venv\Scripts\wechat-mcp demo
.\.venv\Scripts\wechat-mcp web
```

浏览器会打开「纸飞机工作室」的三条合成消息。左栏可按会话名或 ID 查找，也可以逐页浏览全部会话。点击右栏「查看原文」，即可核对发言人和完整文本。命令行也可以直接查询：

```powershell
.\.venv\Scripts\wechat-mcp search 封面 --chat demo-studio
.\.venv\Scripts\wechat-mcp report --chat demo-studio --day 2025-12-05
```

## 读取朋友圈、公众号、小程序、视频号和微信视频

在工作台「内容库」筛选五类来源。每条记录标明读取到了分享卡片、可见文字、网页正文还是视频抽样。点击时间点可以核对本地视频画面。助手可通过 `search_wechat_content` 查找文字，通过 `get_wechat_content` 和 `get_wechat_video_frame` 核对原文及抽帧。

![合成材料的内容库](docs/library.png)

```powershell
.\.venv\Scripts\wechat-mcp ingest .\saved-article.html
.\.venv\Scripts\wechat-mcp ingest .\card.xml
.\.venv\Scripts\wechat-mcp content --kind article
```

[五类内容操作指南](docs/content.md)包含可直接保存的 JSON 样例、Windows 前台读取、视频转写与模型准备步骤。视频解码需 FFmpeg，OCR 和语音转写使用可选的 `media` 依赖。输入由用户选择。文章验证页只保留链接，分享卡片无法提供未附带的音视频。

## 增量同步与补录

按[同步配置指南](docs/sync.md)选择可读的旧版应用归档、ChatLab 导出、JSONL 事件、分类收件目录或按月存放的本地视频。用 `wechat-mcp sync watch` 启动，工作台右上角和 `wechat_sync_status` 显示进程状态、最新归档日期及待分析视频。`wechat-mcp sync stop` 可以停止监控。

Windows 前台摘录只覆盖已打开并通过校验的区域，单独计数。历史消息依赖可读归档或导出。视频文件修改时间与聊天发送时间分开标记。

## 接入助手

将下面的 `command` 换成刚安装的可执行文件的绝对路径。将这项配置加入支持 stdio 的 MCP 客户端并重启连接。Hermes 可在其 `mcp_servers` 配置中使用相同的命令和参数。

```json
{"mcpServers":{"wechat":{"command":"C:\\Tools\\wechat-mcp\\.venv\\Scripts\\wechat-mcp.exe","args":["serve"]}}}
```

试着问「列出纸飞机工作室确认的事项，并给出每条原话的引用」。先调用 `list_wechat_conversations`，再调用 `preview_daily_summary`。客户端可用 `get_message_evidence` 或资源 `wechat-mcp://messages/{message_id}` 回查。服务内的默认摘要按关键词提取原句，模型可以在客户端进一步整理。

## 导入自己的记录

从旧 WeChatAI 迁移时，可使用 `wechat-mcp import-legacy existing-archive.sqlite --talker project-id --name "项目群"`。传入旧应用已经生成的 SQLite 归档和一个会话 ID。迁移程序会核对表结构，只读打开来源库，并在一笔事务中写入所选会话。

```powershell
.\.venv\Scripts\wechat-mcp import .\my-export.json --chat-id project-team
.\.venv\Scripts\wechat-mcp chats
```

支持 ChatLab 0.0.2 单个微信会话的 UTF-8 JSON，每个文件上限 32 MiB。群聊可使用文件的 `meta.groupId`，私聊请指定稳定的 `--chat-id`。图片、文件等保留导出文本及类型。支持重复导入，格式错误会回滚整个批次。可直接查看[合成数据格式](src/wechat_mcp/assets/demo.json)。

默认数据库位于当前用户主目录的 `.wechat-mcp/records.sqlite3`。通过 `--db`（子命令之前）或 `WECHAT_MCP_DB` 选择其他存储。工作台的访问链接仅在本机当前进程有效。MCP 客户端可以读取所选库，请按会话选择合适的模型和服务。关闭工作台可在终端按 Ctrl+C。

## 桌面与旧版集成

可选的本机模型问答使用 Ollama。将 `WECHAT_MCP_OLLAMA_MODEL` 设置为本机已安装的模型名，重启 MCP 即可使用 `ask_conversation`。它向本机回环地址发送所选会话最近 24 条消息的摘录，返回能解析到本次消息的引用。引用关系仍需对照原文判断。

Windows 桌面支持生成草稿和核对前台会话。实际提交由操作者在本机终端复核收件人和正文。已有 WeChatAI 服务的用户可以选择连接回环地址的知识检索、索引维护和日报投递。配置和验证范围见[迁移说明](docs/migration.md)及[Windows 指南](docs/windows.md)。

## 从源码构建

```powershell
git clone https://github.com/jodancain/wechat-mcp.git
cd wechat-mcp
npm --prefix workbench ci
npm --prefix workbench run build
py -3.11 -m pip install build
py -3.11 -m build
py -3.11 -m pip install .\dist\jodancain_wechat_mcp-0.3.0-py3-none-any.whl
py -3.11 -m unittest discover -s tests -v
```

前端构建需要 Node.js 22.12 或更新版本。发布包附带编译好的工作台。卸载应用可运行安装环境的 `python -m pip uninstall jodancain-wechat-mcp`；数据库由用户单独管理。来源及第三方声明见 [NOTICE](NOTICE.md)。
