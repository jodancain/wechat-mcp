# 增量同步与历史补录

同步进程从你选择的本地来源读取变化，写入 MCP 和工作台使用的同一个库。只启动 `serve` 或 `web` 不会启动监控。源应用没有提供的记录会留为空缺。进程在线不代表微信历史已经齐全。

## 先用一个独立目录试运行

在安装过 WeChat MCP 的环境中，用 PowerShell 创建空目录及配置。此示例使用独立的测试数据库。

```powershell
$base = Join-Path $HOME 'wechat-sync-demo'
$inbox = Join-Path $base 'inbox'
foreach ($kind in 'chats','moments','article','mini_program','channels','video') {
    New-Item -ItemType Directory -Force -Path (Join-Path $inbox $kind) | Out-Null
}
@{ inbox = $inbox; interval = 8; since = 0 } | ConvertTo-Json | Set-Content -Encoding utf8 "$base\sync.json"
wechat-mcp --db "$base\test.sqlite3" sync watch --config "$base\sync.json"
```

另开一个终端写入合成事件。JSONL 要使用 UTF-8，逐行追加，每行以换行符结束。记录中的指令只是文本。

```powershell
$base = Join-Path $HOME 'wechat-sync-demo'
'{"chat_id":"demo","chat_name":"Demo","type":0,"platformMessageId":"e1","timestamp":1764925200,"sender":"Example","content":"First flight"}' | Add-Content -Encoding utf8 "$base\inbox\chats\sample.jsonl"
'{"category":"moments","timestamp":1764925210,"text":"First flight"}' | Add-Content -Encoding utf8 "$base\inbox\moments\sample.jsonl"
wechat-mcp --db "$base\test.sqlite3" sync status
wechat-mcp --db "$base\test.sqlite3" web
```

点击工作台右上角「同步状态」。进程默认每 10 秒检查一次，示例中改为 8 秒。解码耗时会影响该任务下次检查时间。工作台约每 6 秒检查计数变化。`wechat_sync_status` 能读到心跳、归档最新时间、各项执行状态、待处理视频数及五类数量。它不返回配置路径或聊天正文。`chat_records` 是当前库普通会话的记录总数，`visible_excerpts` 单列页面摘录。

## 将自己的记录补入正式库

默认配置是 `~/.wechat-mcp/sync.json`。请用 UTF-8 保存，删除没有使用的字段。下列路径均需替换为自己的绝对路径。

```json
{
  "archive": "D:/Archives/WeChatAI/app.db",
  "inbox": "D:/Archives/Inbox",
  "video_dir": "D:/Archives/Media/video",
  "since": 0,
  "interval": 8,
  "samples": 4,
  "workers": 1,
  "transcribe": true
}
```

| 来源 | 可同步范围 |
| --- | --- |
| `archive` | 已可读取且符合旧版 WeChatAI 应用表结构的 SQLite 归档。首次从 `since` 开始，随后按自增 ID 继续，保留相同时间的不同消息。每批最多 2000 条。读取连接为只读 |
| `inbox/chats` | ChatLab 0.0.2 JSON 单会话导出，每份最多 32 MiB。群聊用 `meta.groupId`，私聊用 `meta.contactId` 或顶层 `chat_id`。推荐保留原始 `platformMessageId` |
| `inbox/moments`、`article`、`mini_program`、`channels`、`video` | 文件格式见[内容指南](content.md)。截图和文本按目录类别读取，JSON、分享卡和保存的文章自带类别。只检查各分类下的直接子文件 |
| 各分类的 `.jsonl` | 支持单条聊天记录和五类内容。每行要有 Unix 秒 `timestamp`，聊天还必须有稳定的 `chat_id` 和 `platformMessageId`。只追加，不在文件中间重写。单行最多 1 MB，坏行会暂停该文件，可修正后重试 |
| `video_dir` | 配置指向包含 `YYYY-MM` 子目录的本地视频目录。扫描普通 MP4，按文件修改时间筛选。仅当所有硬链接均在指定月份目录内时才处理，按内容摘要去重。先索引元数据，后台补抽帧及转写，引用 ID 不变 |

`since` 是包含起点的 Unix 秒。它筛选归档、ChatLab、JSONL 及视频目录。普通收件文件由用户主动投入，不受日期筛选。选择补录起点时注意时区。重复导入同一来源按稳定 ID 去重，来自不同导出工具且没有共同标识的记录可能重复。追加式归档若被同路径替换或原地改写，建议先用独立库复查。原工具停止写入后，请提供新导出。不要把原生微信受保护的数据库当成 `app.db`。

视频分析需要 FFmpeg。OCR、转写和前台页面使用 [media 依赖](content.md)，转写需要已缓存的本地模型。单个视频最多抽 12 帧，转写开头最多 600 秒。`workers` 可用 1 至 3，默认 1。文件时间不是微信发送时间，`file_modified` 标识可用于区分。删除或改写还在等待分析的文件可能使原索引缺少转写。

## 可选的 Windows 前台页面

只有用户在配置中给出 `windows` 并设置 `WECHAT_MCP_WINDOW_EXE` 才会启用。只能读取已解锁桌面上符合路径和精确标题的前台微信窗口，不会主动打开聊天、翻页或发送消息。实时 OCR 会将可见文字持续写入本地库，连接该库的客户端可以读取。涉及敏感信息时先停用同步。

```json
{
  "interval": 8,
  "windows": [
    {"title":"朋友圈","kind":"moments","region":"8,12,96,90"},
    {"title":"微信","kind":"chat","region":"0,0,100,100","size":[1342,971],"discover":true,"embedded_size":[864,906]}
  ]
}
```

`region` 用左、上、右、下百分数裁剪。`size` 是校准后区域的实际像素尺寸。示例对应特定 Windows 微信中文三栏布局和显示缩放。聊天区域需要识别会话标题、发送按钮和输入框上缘。前台文字只能代表采集时可见的一部分，不能确定逐条发言人和原始发送时间。同名会话的摘录可能合并。窗口尺寸改变或识别不确定时会跳过，请重新核对布局。

`discover` 对这套布局启用「发现」导航及选中标签识别，支持朋友圈、视频号和小程序列表。公众号读取前台订阅页。`embedded_size` 让同标题的视频号子窗口额外核对顶部导航。独立小程序页面需将已核验的宿主路径加入可执行文件列表，并为对应窗口单独设置标题和裁剪区域。无法覆盖后台未打开的页面。页面全文、原视频或聊天历史可另行导入。

## 运行和停止

```powershell
wechat-mcp sync once
wechat-mcp sync watch
wechat-mcp sync status
wechat-mcp sync stop
```

`once` 各执行一轮，适合核对来源。`watch` 持续运行，直到收到停止请求或进程退出。`stop` 在另一个终端执行，已开始的媒体任务可能需要时间收尾。一个目标库只接受一个活动同步进程。重启可恢复已提交的进度。程序不会自动设置开机启动。

可选参数 `--config` 放在 `watch` 或 `once` 后。`--db` 放在 `sync`、`serve` 或 `web` 前，并为三个命令选择相同路径。不要提交配置、视频、日志或归档。
