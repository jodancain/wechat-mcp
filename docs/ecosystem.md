# 相关项目与集成范围

以下是影响本项目设计、可以公开核对的项目。表中的“参考”指设计或格式参考；只有标明运行时依赖的库会随安装流程引入。

| 项目或规范 | 与 WeChat MCP 的关系 |
| --- | --- |
| [Windows-MCP 发布记录](https://github.com/CursorTouch/Windows-MCP/releases/tag/v0.9.1) | 桌面操作可能遇到焦点切换、控件树读取失败和超时。本项目单独实现前台窗口、进程和会话 ID 核验。可用微信版本与本机验证方法见 [Windows 指南](windows.md)。 |
| [ChatLab 0.0.2](https://github.com/ChatLab/ChatLab/blob/main/docs/en/standard/chatlab-format.md) | 本版实现其中的微信 JSON 导入，单文件上限 32 MiB。JSONL、其他平台、附件二进制和完整成员名册均不在本版导入范围。 |
| [官方 Python MCP SDK](https://github.com/modelcontextprotocol/python-sdk) | 运行时依赖。服务通过 stdio 提供查询工具，通过资源 URI 返回引用的原消息；协议测试启动已安装的服务并实际读取一条引用。 |
| [Ollama Chat API](https://docs.ollama.com/api/chat) | 可选的本机问答接口，需要操作者安装模型。未配置时，会话搜索、引用和按日摘要仍可使用。 |
| [WeChat Radar](https://github.com/jodancain/wechat-radar) | 账号下相关的群聊话题与日报看板。这里侧重单条消息的可追溯引用；两者没有运行时依赖，Radar 的平台测试结果也不代表本项目通过了同样的测试。 |
| 账号下原有 WeChatAI 项目 | 已有本机归档可以迁移，既有服务也可以按需接入。逐项能力映射、配置条件和数据范围见[迁移表](migration.md)。 |
| FFmpeg、RapidOCR、faster-whisper | 可选的本机视频解码、画面文字识别和语音转写。媒体文件由用户单独提供。见[内容库](content.md)。 |

比较范围是与当前代码直接有关的公开来源，不代表已覆盖 GitHub 上所有同名仓库，也不是跨项目兼容认证。
