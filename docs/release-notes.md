# WeChat MCP 0.1.0

Download the wheel, install it in a Python 3.11+ environment and run `wechat-mcp demo` followed by `wechat-mcp web`. You can search three synthetic messages, extract decisions and navigate to their original text. The same records are available over MCP stdio. The archive supports atomic, repeatable ChatLab JSON imports.

The Windows adapter previews drafts and checks the foreground conversation before a local operator submits text. Live compatibility depends on a locally tested WeChat profile. The optional legacy bridge connects to an existing loopback WeChatAI instance. SHA256SUMS.txt lists the wheel and source distribution digests.

The release candidate was installed into a fresh Python 3.11 environment on Windows build 28000. All 18 automated tests passed. A headless Chromium session verified search, opening original messages, and the mobile layout. A disposable native WPF window received the exact synthetic message and rejected a second destination with the same display name. WeChat 4.2.0.13 was installed on this machine; a live WeChat delivery receipt still requires an account-level test.
