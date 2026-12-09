# Windows desktop adapter

The operator supplies a local JSON profile containing the executable path and four UI Automation IDs verified in their own client. IDs below illustrate the format. Use a disposable conversation to qualify each WeChat build.

```json
{"processPath":"C:\\Program Files\\Example\\Example.exe","recipientId":"ConversationTitle","identityId":"ConversationStableId","editorId":"ReplyEditor","sendId":"SendButton"}
```

1. Identify the recipient title, a separate visible stable conversation ID, editor with ValuePattern and send button with InvokePattern using Windows Accessibility Insights or Inspect. Use a process-specific absolute path.
2. Run `wechat-mcp desktop probe --profile profile.json --recipient "Test Room" --chat-id "test-room-1"`. Activate the target conversation during the five-second countdown.
3. Run `wechat-mcp desktop send --profile profile.json --recipient "Test Room" --chat-id "test-room-1" --text "Synthetic receipt test"`. Review the printed draft and type the exact recipient into the interactive terminal. Return to the target window during the countdown.
4. A successful result reports `submitted`. Confirm delivery in the client. After a timeout or focus change, inspect the editor and conversation before a new attempt.

The adapter checks foreground window identity, executable path, visible controls, recipient text and draft contents before invoking a button. It refuses an occupied editor. If the window changes after text entry, the draft may remain in the editor. A separate visible stable conversation ID is required even when display names match. Prefer a disposable test chat. Clients with unavailable or inconsistent UI Automation IDs cannot be qualified by this adapter.

| Component | Scope |
|---|---|
| Offline import, MCP and workbench | Windows release smoke tests use synthetic ChatLab records |
| Windows desktop guard | Native Win32 and UI Automation via comtypes. A disposable WPF window was probed on Windows build 28000; a same-name, wrong-ID send was rejected and the correct fixture received the exact draft. Focus changes, an occupied editor, locked state and timeouts have automated coverage. |
| Live WeChat receiving or sending | Version 4.2.0.13 was present on the validation machine. An account-level receipt test is pending; UIA support for this WeChat build is unverified |
| CursorTouch/Windows-MCP | An optional companion tool for inspecting the GUI. Local search, workbench and reports run independently |
