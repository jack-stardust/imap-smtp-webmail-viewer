import json
import threading
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Dict, List, Optional
from urllib.parse import parse_qs, urlparse

from .accounts import AccountConfig, parse_account_line
from .imap_client import Attachment, ImapMailClient, ParsedEmail

DEFAULT_STORAGE_PATH = Path("local_data") / "accounts.json"

INDEX_HTML = r"""
<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>IMAP Web Mail Viewer</title>
  <style>
    * { box-sizing: border-box; }
    body { margin: 0; font-family: system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; background: #f4f6fb; color: #111827; }
    header { height: 56px; display: flex; align-items: center; justify-content: space-between; padding: 0 18px; background: #111827; color: #fff; }
    header h1 { margin: 0; font-size: 17px; }
    header .hint { color: #cbd5e1; font-size: 12px; }
    main { display: grid; grid-template-columns: 290px 390px minmax(420px, 1fr); height: calc(100vh - 56px); }
    aside, section { min-height: 0; overflow: hidden; border-right: 1px solid #d8dee9; background: #fff; display: flex; flex-direction: column; }
    .pane-header { padding: 12px; border-bottom: 1px solid #e5e7eb; background: #f8fafc; }
    .pane-header h2 { margin: 0 0 8px; font-size: 14px; }
    .row { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
    button, label.file { border: 1px solid #cbd5e1; background: #fff; border-radius: 8px; padding: 7px 10px; cursor: pointer; font-size: 13px; }
    button.primary { background: #2563eb; color: white; border-color: #2563eb; }
    button.danger { background: #fee2e2; color: #991b1b; border-color: #fecaca; }
    button:disabled { opacity: .55; cursor: not-allowed; }
    input[type="number"] { width: 76px; border: 1px solid #cbd5e1; border-radius: 8px; padding: 7px; }
    input.search { width: 100%; border: 1px solid #cbd5e1; border-radius: 8px; padding: 8px; }
    input[type="file"] { display: none; }
    textarea { width: 100%; min-height: 92px; resize: vertical; border: 1px solid #cbd5e1; border-radius: 8px; padding: 8px; font-family: ui-monospace, Consolas, monospace; font-size: 12px; }
    .list { flex: 1; min-height: 0; overflow: auto; padding-bottom: 16px; }
    .account, .mail { padding: 11px 12px; border-bottom: 1px solid #eef2f7; cursor: pointer; }
    .account:hover, .mail:hover { background: #f8fafc; }
    .active { background: #eff6ff !important; }
    .title { font-weight: 650; font-size: 13px; word-break: break-all; }
    .meta { margin-top: 4px; color: #64748b; font-size: 12px; word-break: break-all; }
    .status { padding: 8px 12px; color: #475569; font-size: 12px; border-bottom: 1px solid #e5e7eb; background: #fbfdff; min-height: 34px; }
    .viewer { display: flex; flex-direction: column; height: 100%; background: #fff; }
    .viewer-meta { padding: 12px 14px; border-bottom: 1px solid #e5e7eb; }
    .viewer-meta h2 { margin: 0 0 6px; font-size: 17px; }
    .viewer-tabs { display: flex; gap: 8px; margin-top: 10px; }
    .viewer-content { flex: 1; min-height: 0; display: grid; grid-template-rows: 1fr auto; }
    iframe { width: 100%; height: 100%; border: 0; background: white; }
    pre { margin: 0; padding: 14px; height: 100%; overflow: auto; white-space: pre-wrap; font-family: ui-monospace, Consolas, monospace; }
    .attachments { padding: 10px 14px; border-top: 1px solid #e5e7eb; max-height: 170px; overflow: auto; background: #f8fafc; }
    .attachment { display: inline-block; margin: 3px 6px 3px 0; padding: 5px 8px; border: 1px solid #cbd5e1; border-radius: 999px; background: #fff; font-size: 12px; }
    .hidden { display: none; }
    .error { color: #b91c1c; }
    .ok { color: #047857; }
  </style>
</head>
<body>
<header>
  <h1>IMAP Web Mail Viewer</h1>
  <div class="hint">本地运行：账号记录自动保存到 local_data/accounts.json；请勿提交该目录</div>
</header>
<main>
  <aside>
    <div class="pane-header">
      <h2>1. 导入邮箱</h2>
      <div class="row">
        <label class="file">批量选择 TXT 文件<input id="fileInput" type="file" accept=".txt,.csv" multiple></label>
        <button id="clearAccounts" class="danger">清空</button>
      </div>
      <p class="meta">每行：邮箱----密码----client_id----令牌 或 邮箱----x----client_id----令牌</p>
      <textarea id="accountText" placeholder="也可以粘贴多行账号后点导入"></textarea>
      <div class="row"><button id="importText" class="primary">导入粘贴内容</button></div>
      <p class="meta">搜索邮箱：</p>
      <input id="accountSearch" class="search" type="search" placeholder="输入邮箱关键词，如 outlook、gmail、用户名">
    </div>
    <div id="accountStatus" class="status">未导入账号</div>
    <div id="accounts" class="list"></div>
  </aside>

  <section>
    <div class="pane-header">
      <h2>2. 邮件列表</h2>
      <div class="row">
        <button id="refresh" class="primary">手动刷新</button>
        <label>最近 <input id="limit" type="number" min="1" max="200" value="20"> 封</label>
        <label><input id="autoRefresh" type="checkbox"> 自动刷新</label>
        <label>间隔 <input id="interval" type="number" min="10" max="3600" value="60"> 秒</label>
      </div>
    </div>
    <div id="mailStatus" class="status">请选择左侧邮箱</div>
    <div id="mails" class="list"></div>
  </section>

  <section class="viewer">
    <div class="viewer-meta">
      <h2 id="subject">未选择邮件</h2>
      <div id="from" class="meta"></div>
      <div id="date" class="meta"></div>
      <div class="viewer-tabs">
        <button id="htmlTab" class="primary">HTML 预览</button>
        <button id="textTab">纯文本</button>
      </div>
    </div>
    <div class="viewer-content">
      <iframe id="htmlView" sandbox="allow-same-origin allow-popups"></iframe>
      <pre id="textView" class="hidden"></pre>
      <div id="attachments" class="attachments hidden"></div>
    </div>
  </section>
</main>
<script>
let selectedAccount = null;
let selectedMail = null;
let timer = null;

const $ = id => document.getElementById(id);
function setStatus(id, text, cls='') { const el = $(id); el.textContent = text; el.className = 'status ' + cls; }
async function api(path, options) {
  const res = await fetch(path, options);
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || res.statusText);
  return data;
}
function escapeHtml(text) {
  return String(text || '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
}

async function loadAccounts() {
  const data = await api('/api/accounts');
  const box = $('accounts');
  box.innerHTML = '';
  const keyword = ($('accountSearch')?.value || '').trim().toLowerCase();
  const filtered = keyword ? data.accounts.filter(acc => acc.email.toLowerCase().includes(keyword)) : data.accounts;
  setStatus('accountStatus', `已导入 ${data.accounts.length} 个邮箱，当前显示 ${filtered.length} 个`, data.accounts.length ? 'ok' : '');
  filtered.forEach(acc => {
    const div = document.createElement('div');
    div.className = 'account' + (acc.id === selectedAccount ? ' active' : '');
    div.innerHTML = `<div class="title">${escapeHtml(acc.email)}</div><div class="meta">${escapeHtml(acc.auth_mode)} · ${escapeHtml(acc.secret)}</div>`;
    div.onclick = () => { selectedAccount = acc.id; selectedMail = null; renderEmptyMail(); loadAccounts(); loadMessages(false); };
    box.appendChild(div);
  });
}

async function importText(text) {
  const data = await api('/api/accounts/import', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({text})});
  selectedAccount = data.accounts[0]?.id ?? selectedAccount;
  await loadAccounts();
  if (selectedAccount) await loadMessages(false);
}

async function loadMessages(force) {
  if (selectedAccount === null) { setStatus('mailStatus', '请选择左侧邮箱'); return; }
  const limit = Number($('limit').value || 20);
  setStatus('mailStatus', force ? '正在连接 IMAP 刷新...' : '读取缓存中...');
  const data = await api(`/api/accounts/${selectedAccount}/messages?limit=${limit}&refresh=${force ? 1 : 0}`);
  const box = $('mails');
  box.innerHTML = '';
  setStatus('mailStatus', `共 ${data.messages.length} 封邮件 · ${data.status || ''}`, 'ok');
  data.messages.forEach(mail => {
    const div = document.createElement('div');
    div.className = 'mail' + (mail.id === selectedMail ? ' active' : '');
    div.innerHTML = `<div class="title">${escapeHtml(mail.subject || '(无主题)')}</div><div class="meta">${escapeHtml(mail.from)}<br>${escapeHtml(mail.date)}<br>附件/图片：${mail.attachments.length}</div>`;
    div.onclick = () => showMail(mail.id);
    box.appendChild(div);
  });
}

async function showMail(id) {
  selectedMail = id;
  const mail = await api(`/api/accounts/${selectedAccount}/messages/${id}`);
  $('subject').textContent = mail.subject || '(无主题)';
  $('from').textContent = mail.from || '';
  $('date').textContent = mail.date || '';
  $('textView').textContent = mail.text_body || '';
  $('htmlView').srcdoc = mail.html_body || `<pre>${escapeHtml(mail.text_body || '')}</pre>`;
  const at = $('attachments');
  if (mail.attachments.length) {
    at.classList.remove('hidden');
    at.innerHTML = '<b>附件 / 内联图片：</b> ' + mail.attachments.map(a => `<a class="attachment" target="_blank" href="/api/accounts/${selectedAccount}/messages/${id}/attachments/${a.index}">${escapeHtml(a.filename)}</a>`).join('');
  } else {
    at.classList.add('hidden'); at.innerHTML = '';
  }
  await loadMessages(false);
}

function renderEmptyMail() {
  $('subject').textContent = '未选择邮件'; $('from').textContent = ''; $('date').textContent = '';
  $('textView').textContent = ''; $('htmlView').srcdoc = ''; $('attachments').classList.add('hidden');
}
function setTab(html) {
  $('htmlView').classList.toggle('hidden', !html); $('textView').classList.toggle('hidden', html);
  $('htmlTab').classList.toggle('primary', html); $('textTab').classList.toggle('primary', !html);
}
function updateTimer() {
  if (timer) clearInterval(timer);
  timer = null;
  if ($('autoRefresh').checked) {
    timer = setInterval(() => loadMessages(true).catch(e => setStatus('mailStatus', e.message, 'error')), Number($('interval').value || 60) * 1000);
  }
}

$('fileInput').onchange = async e => {
  const files = Array.from(e.target.files || []);
  if (!files.length) return;
  try {
    const chunks = [];
    for (const file of files) {
      chunks.push(await file.text());
    }
    await importText(chunks.join('\n'));
    setStatus('accountStatus', `已从 ${files.length} 个文件导入账号`, 'ok');
  } catch (err) {
    setStatus('accountStatus', err.message, 'error');
  } finally {
    e.target.value = '';
  }
};
$('importText').onclick = () => importText($('accountText').value).catch(e => setStatus('accountStatus', e.message, 'error'));
$('accountSearch').oninput = () => loadAccounts().catch(e => setStatus('accountStatus', e.message, 'error'));
$('clearAccounts').onclick = async () => { await api('/api/accounts', {method:'DELETE'}); selectedAccount = null; selectedMail = null; renderEmptyMail(); await loadAccounts(); $('mails').innerHTML=''; setStatus('mailStatus','请选择左侧邮箱'); };
$('refresh').onclick = () => loadMessages(true).catch(e => setStatus('mailStatus', e.message, 'error'));
$('autoRefresh').onchange = updateTimer; $('interval').onchange = updateTimer;
$('htmlTab').onclick = () => setTab(true); $('textTab').onclick = () => setTab(false);
loadAccounts().catch(e => setStatus('accountStatus', e.message, 'error'));
</script>
</body>
</html>
"""


class WebMailState:
    def __init__(self, storage_path: Path = DEFAULT_STORAGE_PATH):
        self.lock = threading.RLock()
        self.storage_path = storage_path
        self.accounts: List[AccountConfig] = []
        self.messages: Dict[int, List[ParsedEmail]] = {}
        self.status: Dict[int, str] = {}
        self.load_saved_accounts()

    def load_saved_accounts(self) -> None:
        if not self.storage_path.exists():
            return
        payload = json.loads(self.storage_path.read_text(encoding="utf-8"))
        accounts = []
        for item in payload.get("accounts", []):
            accounts.append(
                AccountConfig(
                    email_address=item["email_address"],
                    auth_mode=item["auth_mode"],
                    password=item.get("password"),
                    client_id=item.get("client_id"),
                    refresh_token=item.get("refresh_token"),
                    imap_host=item.get("imap_host", "outlook.office365.com"),
                    imap_port=int(item.get("imap_port", 993)),
                    smtp_host=item.get("smtp_host", "smtp.office365.com"),
                    smtp_port=int(item.get("smtp_port", 587)),
                )
            )
        self.accounts = accounts

    def save_accounts(self) -> None:
        self.storage_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "accounts": [
                {
                    "email_address": account.email_address,
                    "auth_mode": account.auth_mode,
                    "password": account.password,
                    "client_id": account.client_id,
                    "refresh_token": account.refresh_token,
                    "imap_host": account.imap_host,
                    "imap_port": account.imap_port,
                    "smtp_host": account.smtp_host,
                    "smtp_port": account.smtp_port,
                }
                for account in self.accounts
            ]
        }
        self.storage_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    def import_accounts(self, text: str) -> List[dict]:
        imported = []
        errors = []
        with self.lock:
            for line_number, line in enumerate(text.splitlines(), start=1):
                if not line.strip():
                    continue
                try:
                    account = parse_account_line(line)
                except ValueError as exc:
                    errors.append(f"line {line_number}: {exc}")
                    continue
                self.accounts.append(account)
                imported.append(self._account_payload(len(self.accounts) - 1, account))
            if imported:
                self.save_accounts()
        if errors and not imported:
            raise ValueError("; ".join(errors))
        return imported

    def clear_accounts(self) -> None:
        with self.lock:
            self.accounts.clear()
            self.messages.clear()
            self.status.clear()
            self.save_accounts()

    def list_accounts(self) -> List[dict]:
        with self.lock:
            return [self._account_payload(index, account) for index, account in enumerate(self.accounts)]

    def refresh_messages(self, account_id: int, limit: int) -> List[ParsedEmail]:
        account = self.get_account(account_id)
        messages = ImapMailClient(account).fetch_latest(limit=limit)
        with self.lock:
            self.messages[account_id] = messages
            self.status[account_id] = "last refresh ok"
        return messages

    def get_messages(self, account_id: int) -> List[ParsedEmail]:
        with self.lock:
            return list(self.messages.get(account_id, []))

    def get_message(self, account_id: int, message_id: int) -> ParsedEmail:
        messages = self.get_messages(account_id)
        if message_id < 0 or message_id >= len(messages):
            raise IndexError("message not found")
        return messages[message_id]

    def get_attachment(self, account_id: int, message_id: int, attachment_id: int) -> Attachment:
        message = self.get_message(account_id, message_id)
        if attachment_id < 0 or attachment_id >= len(message.attachments):
            raise IndexError("attachment not found")
        return message.attachments[attachment_id]

    def get_account(self, account_id: int) -> AccountConfig:
        with self.lock:
            if account_id < 0 or account_id >= len(self.accounts):
                raise IndexError("account not found")
            return self.accounts[account_id]

    def account_status(self, account_id: int) -> str:
        with self.lock:
            return self.status.get(account_id, "not refreshed")

    @staticmethod
    def _account_payload(index: int, account: AccountConfig) -> dict:
        return {
            "id": index,
            "email": account.email_address,
            "auth_mode": account.auth_mode,
            "secret": account.secret_preview(),
        }


def message_summary(message_id: int, message: ParsedEmail) -> dict:
    return {
        "id": message_id,
        "subject": message.subject,
        "from": message.from_address,
        "date": message.date,
        "attachments": [attachment_payload(index, item) for index, item in enumerate(message.attachments)],
    }


def message_payload(message_id: int, message: ParsedEmail) -> dict:
    payload = message_summary(message_id, message)
    payload.update(
        {
            "to": message.to_addresses,
            "message_id": message.message_id,
            "text_body": message.text_body,
            "html_body": message.html_body,
        }
    )
    return payload


def attachment_payload(index: int, attachment: Attachment) -> dict:
    return {
        "index": index,
        "filename": attachment.filename,
        "content_type": attachment.content_type,
        "size": len(attachment.content),
    }


class WebMailHandler(BaseHTTPRequestHandler):
    state = WebMailState()

    def do_GET(self):
        parsed = urlparse(self.path)
        try:
            if parsed.path == "/" or parsed.path == "/index.html":
                self.send_html(INDEX_HTML)
                return
            if parsed.path == "/api/accounts":
                self.send_json({"accounts": self.state.list_accounts()})
                return

            parts = [part for part in parsed.path.split("/") if part]
            if len(parts) == 4 and parts[:2] == ["api", "accounts"] and parts[3] == "messages":
                account_id = int(parts[2])
                query = parse_qs(parsed.query)
                limit = max(1, min(200, int(query.get("limit", ["20"])[0])))
                refresh = query.get("refresh", ["0"])[0] == "1"
                messages = self.state.refresh_messages(account_id, limit) if refresh else self.state.get_messages(account_id)
                self.send_json(
                    {
                        "messages": [message_summary(index, message) for index, message in enumerate(messages)],
                        "status": self.state.account_status(account_id),
                    }
                )
                return

            if len(parts) == 5 and parts[:2] == ["api", "accounts"] and parts[3] == "messages":
                account_id = int(parts[2])
                message_id = int(parts[4])
                self.send_json(message_payload(message_id, self.state.get_message(account_id, message_id)))
                return

            if len(parts) == 7 and parts[:2] == ["api", "accounts"] and parts[3] == "messages" and parts[5] == "attachments":
                account_id = int(parts[2])
                message_id = int(parts[4])
                attachment_id = int(parts[6])
                attachment = self.state.get_attachment(account_id, message_id, attachment_id)
                self.send_bytes(attachment.content, attachment.content_type, attachment.filename)
                return

            self.send_json({"error": "not found"}, HTTPStatus.NOT_FOUND)
        except Exception as exc:
            self.send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)

    def do_POST(self):
        parsed = urlparse(self.path)
        try:
            if parsed.path == "/api/accounts/import":
                payload = self.read_json()
                imported = self.state.import_accounts(str(payload.get("text", "")))
                self.send_json({"accounts": imported})
                return
            self.send_json({"error": "not found"}, HTTPStatus.NOT_FOUND)
        except Exception as exc:
            self.send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)

    def do_DELETE(self):
        if urlparse(self.path).path == "/api/accounts":
            self.state.clear_accounts()
            self.send_json({"ok": True})
            return
        self.send_json({"error": "not found"}, HTTPStatus.NOT_FOUND)

    def read_json(self) -> dict:
        length = int(self.headers.get("Content-Length", "0"))
        if length <= 0:
            return {}
        return json.loads(self.rfile.read(length).decode("utf-8"))

    def send_html(self, html: str) -> None:
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(html.encode("utf-8"))

    def send_json(self, payload: dict, status: HTTPStatus = HTTPStatus.OK) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def send_bytes(self, body: bytes, content_type: str, filename: str) -> None:
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type or "application/octet-stream")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Content-Disposition", f'inline; filename="{filename}"')
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        return


def run_server(host: str = "127.0.0.1", port: int = 8765, open_browser: bool = True) -> ThreadingHTTPServer:
    server = ThreadingHTTPServer((host, port), WebMailHandler)
    url = f"http://{host}:{port}/"
    print(f"WebUI running at {url}")
    if open_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("Stopping WebUI...")
    finally:
        server.server_close()
    return server


if __name__ == "__main__":
    run_server()
