# WeChat MCP 0.1.1

工作台现在能按会话名或 ID 查找，并逐页浏览完整会话列表。之前排在前 200 名以后的会话无法从侧栏打开。消息恰好填满最后一页时，“下一页”会正确停用。MCP 工具 `list_wechat_conversations` 新增可选的 `page` 参数，原有调用方式仍然有效。

The workbench can now find conversations by name or ID and browse past the first 200 chats. It no longer offers an empty next page when the last message fills the current page. MCP clients can pass an optional one-based `page` to `list_wechat_conversations`.

Install the wheel in a Python 3.11+ environment, run `wechat-mcp demo`, then `wechat-mcp web`. The wheel, Python source distribution and full source ZIP are verified against the tracked source; all three are listed in `SHA256SUMS.txt`. On Windows, run `Get-FileHash <downloaded-file> -Algorithm SHA256` and compare the result with its entry.

Windows desktop submission still requires operator confirmation and a locally verified profile. Tests use synthetic messages and do not establish delivery to a live WeChat account.
