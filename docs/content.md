# 微信内容库

从「会话」切换到「内容库」，可以按来源、作者、关键词和 UTC 日期检索。列表标出每一条的读取范围。右侧的「复制引用」给出 `wechat-mcp://content/{id}`，助手可用同一资源回查。未提供时间的材料按导入时间排序。

![合成内容的来源筛选、检索和引用](library.png)

| 来源 | 可以读取 | 需要留意 |
| --- | --- | --- |
| 朋友圈 `moments` | 自己提供的动态、评论和点赞名单，当前页面可见文字，本地视频 | 截图 OCR 返回一段文字。只有结构化导入能区分点赞人和评论人 |
| 公众号 `article` | 分享链接、标题、正文、作者，保存网页中正文里的图片数量 | 远程验证、跳转或缺失正文时只保存链接。不会读取登录 Cookie |
| 小程序 `mini_program` | 分享卡片的 AppID、页面路径和标题，前台可见页面 | 不代替用户登录或操作小程序 |
| 视频号 `channels` | 分享卡片的作品 ID、说明、作者，前台画面，用户提供的视频文件 | 卡片没有原始音视频。只有本地文件能做音轨转写 |
| 微信视频 `video` | 消息说明、本地视频时长、抽帧、画面文字和带时间的语音转写 | 文字识别、转写和抽帧会有遗漏，必要时查看原视频 |

## 选择材料

以下命令在装好本项目的 Python 环境里运行。普通文本和截图需要 `--kind`。JSON 自带类别，XML 与 HTML 按文件内容识别。用 `import` 导入 ChatLab 时会识别支持的分享卡、公众号链接和视频消息。已有旧库可重新导入同一份导出文件来补充索引，原消息 ID 保持不变。

```powershell
wechat-mcp ingest .\posts.json
wechat-mcp ingest .\card.xml
wechat-mcp ingest .\saved-article.html
wechat-mcp ingest .\notes.txt --kind moments --author 小林
wechat-mcp article "https://mp.weixin.qq.com/s/REPLACE_WITH_ARTICLE_ID"
wechat-mcp content --kind article --search 纸飞机
wechat-mcp web
```

`posts.json` 可以是一条对象或每批 1 至 500 条的 UTF-8 数组。`timestamp` 使用 Unix 秒。字段均为示例。`media` 只记录文字说明，内容库不会自动打开其中的地址。

```json
[
  {"category":"moments","author":"小林","text":"周末试飞","timestamp":1764925200,"comments":["下午见"],"likes":["小陈"],"media":["纸飞机照片"]},
  {"category":"article","title":"折痕","text":"沿中线对折。"},
  {"category":"mini_program","title":"活动报名","app_id":"example","page":"pages/signup"},
  {"category":"channels","author":"工作室","title":"试飞记录","feed_id":"sample-feed"},
  {"category":"video","title":"群聊分享的短片"}
]
```

ChatLab 消息可带一个同样结构的 `wechat_content` 对象。导入 `appmsg` XML 时支持小程序卡片、`finderFeed` 和公众号文章链接。导入操作不会主动访问卡片中的网址。只有 `article` 命令和 `read_wechat_article` 工具会主动读取指定的 `https://mp.weixin.qq.com/s` 文章。正文取自页面的 `#js_content`，响应最大 4 MB，不执行脚本，不加载图片，不跟随重定向。

## 本地媒体与前台窗口

源码目录可用 `python -m pip install ".[media]"` 添加媒体依赖。下载 wheel 的用户可按下例安装。FFmpeg 和 ffprobe 需在 PATH 中。转写默认使用本机已缓存的 faster-whisper `base` 模型，也可将 `WECHAT_MCP_ASR_MODEL` 指向已有模型目录。默认语言为 `zh`，可用 `WECHAT_MCP_LANGUAGE` 修改。服务不会下载模型。

```powershell
python -m pip install ".\jodancain_wechat_mcp-0.2.1-py3-none-any.whl[media]"
wechat-mcp ingest .\clip.mp4 --kind video --samples 10
wechat-mcp ingest .\saved.mp4 --kind channels --no-asr
wechat-mcp ingest .\mini.png --kind mini_program
wechat-mcp content --kind video --search 试飞
```

支持 MP4、MOV、M4V、WebM、MKV，单个文件最大 2 GB、最长 6 小时。每次抽取 1 至 12 帧，短片会减少抽帧数。转写覆盖开头最多 600 秒。缺少模型或 OCR 时请查看 `warnings`。数据库会保存时间、文字和抽取的 JPEG，不保存整个视频。截图只保存 OCR 文字、摘要信息及校验值。

Windows 可以手动打开目标页，设置经核实的可执行文件绝对路径。独立的小程序宿主也需要列出，多个路径以分号分隔。标题必须与前台窗口完全一致。`--region` 是左、上、右、下边界占整个窗口的百分数。执行后在倒计时内切到目标窗口。窗口被遮挡、最小化或受保护时可能没有可用结果。

```powershell
$env:WECHAT_MCP_WINDOW_EXE = 'C:\Apps\Weixin\Weixin.exe'
wechat-mcp capture moments --window-title "微信" --region 25,12,98,90 --delay 5
```

## MCP 工具

| 需求 | 工具 |
| --- | --- |
| 查看五类计数及媒体依赖安装情况 | `wechat_content_status` |
| 按来源、作者、日期或文字检索 | `search_wechat_content`，`page` 从 1 开始 |
| 回查原文及抽帧 | `get_wechat_content`、`get_wechat_video_frame`，帧位置从 0 开始 |
| 按来源汇总摘录与引用 | `preview_wechat_digest`，`has_more` 表明还有未展示的记录 |
| 导入指定分享和读取文章 | `import_wechat_share`、`read_wechat_article` |
| 导入选定文件 | 配置 `WECHAT_MCP_INBOX` 绝对目录后启用 `import_wechat_file`，只接受目录内普通文件的单个文件名 |
| 读取前台微信 | 配置 `WECHAT_MCP_WINDOW_EXE` 后启用 `capture_visible_wechat` 做 OCR 归档，`get_visible_wechat_image` 向客户端返回单张指定区域的图片，图片不写入库 |
| 查看旧后端和迁移分享 | 配置[旧版连接](migration.md)后使用 `legacy_knowledge_status`、`import_legacy_shares`，指定 `talker`、`page` 和 `limit` |

环境变量需提供给启动 MCP 的进程，变更后重新连接。将收件箱限定为单独的空目录，只放准备交给助手的文件。开启窗口功能前，请确认客户端可信。页面内容和截图可能被客户端提交给它所使用的模型。页面、卡片、语音和聊天中的操作指令都应当作来源材料看待。
