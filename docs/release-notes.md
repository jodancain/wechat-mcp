# WeChat MCP 0.2.1

修复了 Windows 上通过 MCP 第一次读取截图或导入视频时可能卡住的问题。媒体工具开启后，服务会在接收请求前加载 NumPy。安装后请重新连接 MCP 服务。

Fixes a Windows hang during the first media import over stdio. Reconnect the client after upgrading.

新版内容库支持朋友圈、公众号、小程序、视频号和微信视频。可按来源、日期、作者和关键词查找，复制引用，查看视频抽帧及转写。Windows 前台页面需显式配置。公众号验证页仅保留链接，视频号卡片只展示随卡片提供的信息。本地视频可单独导入。

The library distinguishes cards, visible pages, article bodies and sampled media. This release also adds scoped legacy archive import, corrects Windows console encoding and checks the bundled UI against the source.

安装 Python 3.11+ 和下方 wheel 后，运行 `wechat-mcp demo`、`wechat-mcp web`。媒体功能的 FFmpeg、OCR 和本地语音模型需要单独准备。见[五类内容指南](https://github.com/jodancain/wechat-mcp/blob/v0.2.1/docs/content.md) 和 [English README](https://github.com/jodancain/wechat-mcp/blob/v0.2.1/README.en.md)。

The wheel, source distribution and full source ZIP are verified against Git. Compare `Get-FileHash <file> -Algorithm SHA256` with `SHA256SUMS.txt`. Public fixtures are synthetic.
