# Local IMAP/SMTP Web Mail Viewer

[中文](#中文说明) | [English](#english)

---

## English

A local-first Python mail viewer for IMAP/SMTP accounts. It provides a browser-based WebUI for importing multiple mail accounts, refreshing inboxes manually or automatically, reading HTML emails, and viewing attachments or inline images without opening generated folders manually.

### Features

- Local WebUI at `http://127.0.0.1:8765/`
- Batch account import from one or more TXT/CSV files
- Local account backup under `local_data/accounts.json`
- Email keyword search for large account lists
- Controlled full-account refresh with risk assessment, pause, resume, and stop controls
- OpenAI/ChatGPT keyword scanning for account classification
- Checkbox selection, select-visible, and bulk account marking
- Persistent local scan index under `local_data/mail_index.json`
- Multi-account mailbox switching
- Manual refresh and configurable auto refresh
- HTML email preview in the browser
- Plain text email view
- Attachment and inline image access
- IMAP receive and SMTP send utilities
- Microsoft Outlook/Office 365 OAuth2 XOAUTH2 support
- Python 3.x compatibility helper for environments without `asyncio.to_thread`
- Standard-library-first implementation; no required third-party runtime dependencies

### Screenshot

No screenshot is included by default. You can add one later under `docs/screenshots/`.

### Requirements

- Python 3.x
- Network access to your IMAP/SMTP provider
- Valid mailbox credentials or OAuth2 refresh token

### Account formats

Copy [accounts.example.txt](accounts.example.txt) to `accounts.txt` and fill in your own account lines.

Password authentication:

```text
user@example.com----password
user@example.com----x----password
```

OAuth2 refresh-token authentication:

```text
user@example.com----x----client_id----refresh_token
```

Compatibility format:

```text
user@example.com----password----client_id----refresh_token
```

Microsoft sub-mailbox format (token before client_id; both orders are auto-detected by UUID):

```text
user@example.com----x----refresh_token----client_id
user@example.com----password----refresh_token----client_id
```

### IMAP and Microsoft Graph

When exchanging the refresh token for an access token, the requested scope selects the mail access path:

- `https://outlook.office.com/.default` - IMAP/POP3 via `outlook.office365.com:993` (XOAUTH2)
- `https://graph.microsoft.com/.default` - Microsoft Graph REST API (`/me/messages`)

The fetcher auto-detects the working path: it tries IMAP first, then falls back to Graph for accounts that are Graph-only (for example Microsoft shared/sub-mailboxes). The resolved access mode is persisted per account.

### Shared mailbox recipient filtering

For Microsoft sub-mailboxes that share one receiving system, the raw inbox contains mail for many sub-addresses. By default each account only fetches messages addressed to its own email (IMAP `SEARCH TO` / Graph `to:` search). Use `fetch-test --all` to inspect the unfiltered shared inbox.

> Do not commit real account files. `accounts.txt`, `test.txt`, mailbox caches, and generated mail output are ignored by `.gitignore`.

### Start the WebUI on Windows

Double-click:

```text
start_webui.bat
```

Or run manually:

```powershell
$env:PYTHONPATH='src'
python -m mailtool.webui
```

Then open:

```text
http://127.0.0.1:8765/
```

Keep the terminal/BAT window open while using the WebUI. Press `Ctrl+C` to stop the local server.

### CLI usage

Parse an account file without network access:

```powershell
$env:PYTHONPATH='src'
python -m mailtool.cli --accounts accounts.txt parse-test
```

Fetch latest emails:

```powershell
$env:PYTHONPATH='src'
python -m mailtool.cli --accounts accounts.txt receive --limit 5 --output-dir mail_output
```

Send an email:

```powershell
$env:PYTHONPATH='src'
python -m mailtool.cli --accounts accounts.txt send --to someone@example.com --subject "Hello" --body "Test body"
```

### Tests

```powershell
$env:PYTHONPATH='src'
python -m unittest discover -s tests -v
```

### Security notes

- This application runs locally and binds to `127.0.0.1` by default.
- Do not expose it directly to the public Internet.
- Do not commit real account files, refresh tokens, downloaded emails, or attachments.
- `local_data/accounts.json` stores imported account credentials locally and is ignored by `.gitignore`.
- `local_data/mail_index.json`, `local_data/account_marks.json`, and `local_data/settings.json` store scan results, manual marks, and keyword settings locally.
- HTML emails may load remote images from the original sender when viewed in the browser.

### License

MIT License. See [LICENSE](LICENSE).

---

## 中文说明

一个本地优先的 Python IMAP/SMTP 邮件查看工具。它提供浏览器 WebUI，可以批量导入多个邮箱账号、手动或自动刷新收件箱、直接查看 HTML 邮件、附件和内联图片，不需要手动打开生成目录跳转查看。

### 功能特性

- 本地 WebUI：`http://127.0.0.1:8765/`
- 批量导入一个或多个 TXT/CSV 账号文件
- 账号自动备份到 `local_data/accounts.json`
- 大量账号时支持邮箱关键词搜索
- 受控全量刷新，支持风险评估、暂停、继续和停止
- OpenAI/ChatGPT 关键词扫描，用于账号分类
- 勾选、全选当前筛选结果和批量标注账号
- 扫描索引持久化到 `local_data/mail_index.json`
- 多邮箱切换查看
- 手动刷新和可配置自动刷新
- 浏览器内直接预览 HTML 邮件
- 纯文本邮件查看
- 附件和内联图片查看
- IMAP 收件和 SMTP 发信工具
- 支持 Microsoft Outlook/Office 365 OAuth2 XOAUTH2
- 兼容没有 `asyncio.to_thread` 的 Python 3.x 环境
- 优先使用 Python 标准库；运行时不强制依赖第三方包

### 环境要求

- Python 3.x
- 可以访问邮箱服务商 IMAP/SMTP 的网络环境
- 有效邮箱密码或 OAuth2 refresh token

### 账号格式

复制 [accounts.example.txt](accounts.example.txt) 为 `accounts.txt`，然后填入自己的账号。

密码登录：

```text
user@example.com----password
user@example.com----x----password
```

OAuth2 refresh token 登录：

```text
user@example.com----x----client_id----refresh_token
```

兼容格式：

```text
user@example.com----password----client_id----refresh_token
```

微软子邮箱格式（令牌在前、client_id 在后；两种顺序均通过 UUID 自动识别）：

```text
user@example.com----x----refresh_token----client_id
user@example.com----password----refresh_token----client_id
```

### IMAP 与 Microsoft Graph

换取访问令牌时，请求的 scope 决定取件方式：

- `https://outlook.office.com/.default` - 通过 `outlook.office365.com:993` 的 IMAP/POP3（XOAUTH2）
- `https://graph.microsoft.com/.default` - Microsoft Graph REST API（`/me/messages`）

取件器会自动探测可用方式：先试 IMAP，失败则回退 Graph（适用于只能用 Graph 的微软共享/子邮箱）。探测到的取件方式会按账号持久化。

### 共享收件箱按收件人过滤

对于共用同一收件系统的微软子邮箱，原始收件箱里混有多个子地址的邮件。默认每个账号只取发给自己的邮件（IMAP `SEARCH TO` / Graph `to:` 搜索）。可用 `fetch-test --all` 查看未过滤的共享收件箱。

> 不要提交真实账号文件。`.gitignore` 已忽略 `accounts.txt`、`test.txt`、邮件缓存和导出的邮件内容。

### Windows 启动 WebUI

双击：

```text
start_webui.bat
```

或手动运行：

```powershell
$env:PYTHONPATH='src'
python -m mailtool.webui
```

然后打开：

```text
http://127.0.0.1:8765/
```

使用期间保持 BAT/终端窗口打开。需要关闭服务时，在窗口里按 `Ctrl+C`。

### 命令行用法

离线检查账号格式：

```powershell
$env:PYTHONPATH='src'
python -m mailtool.cli --accounts accounts.txt parse-test
```

拉取最近邮件：

```powershell
$env:PYTHONPATH='src'
python -m mailtool.cli --accounts accounts.txt receive --limit 5 --output-dir mail_output
```

发送邮件：

```powershell
$env:PYTHONPATH='src'
python -m mailtool.cli --accounts accounts.txt send --to someone@example.com --subject "Hello" --body "Test body"
```

### 测试

```powershell
$env:PYTHONPATH='src'
python -m unittest discover -s tests -v
```

### 安全说明

- 本工具默认只监听本机 `127.0.0.1`。
- 不要直接暴露到公网。
- 不要提交真实账号、refresh token、下载的邮件或附件。
- `local_data/accounts.json` 会保存导入的账号凭据，已被 `.gitignore` 忽略。
- `local_data/mail_index.json`、`local_data/account_marks.json` 和 `local_data/settings.json` 会保存扫描结果、人工标注和关键词设置。
- 浏览器查看 HTML 邮件时，邮件中的远程图片可能会向原始发件方加载。

### 许可证

MIT License，见 [LICENSE](LICENSE)。
