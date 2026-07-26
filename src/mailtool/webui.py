import json
import threading
import time
import webbrowser
from datetime import datetime, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import parse_qs, urlparse

from .accounts import AccountConfig, parse_account_line
from .fetcher import apply_resolved_mode, fetch_latest
from .imap_client import Attachment, ImapMailClient, ParsedEmail

DEFAULT_STORAGE_PATH = Path("local_data") / "accounts.json"
DEFAULT_KEYWORDS = [
    "openai",
    "chatgpt",
    "noreply@tm.openai.com",
    "noreply@tm1.openai.com",
    "noreply@email.openai.com",
    "你的临时 ChatGPT 登录代码",
    "OpenAI",
    "ChatGPT",
]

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
    main { display: grid; grid-template-columns: 330px 430px minmax(420px, 1fr); height: calc(100vh - 56px); }
    aside, section { min-height: 0; overflow: hidden; border-right: 1px solid #d8dee9; background: #fff; display: flex; flex-direction: column; }
    .pane-header { padding: 12px; border-bottom: 1px solid #e5e7eb; background: #f8fafc; }
    .pane-header h2 { margin: 0 0 8px; font-size: 14px; }
    .row { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
    button, label.file { border: 1px solid #cbd5e1; background: #fff; border-radius: 8px; padding: 7px 10px; cursor: pointer; font-size: 13px; }
    button.primary { background: #2563eb; color: white; border-color: #2563eb; }
    button.danger { background: #fee2e2; color: #991b1b; border-color: #fecaca; }
    button:disabled { opacity: .55; cursor: not-allowed; }
    input[type="number"] { width: 76px; border: 1px solid #cbd5e1; border-radius: 8px; padding: 7px; }
    input.search, select { width: 100%; border: 1px solid #cbd5e1; border-radius: 8px; padding: 8px; }
    input.keyword { width: 100%; border: 1px solid #cbd5e1; border-radius: 8px; padding: 8px; }
    input[type="file"] { display: none; }
    textarea { width: 100%; min-height: 72px; resize: vertical; border: 1px solid #cbd5e1; border-radius: 8px; padding: 8px; font-family: ui-monospace, Consolas, monospace; font-size: 12px; }
    .list { flex: 1; min-height: 0; overflow: auto; padding-bottom: 16px; }
    .account, .mail { padding: 10px 12px; border-bottom: 1px solid #eef2f7; cursor: pointer; }
    .account:hover, .mail:hover { background: #f8fafc; }
    .active { background: #eff6ff !important; }
    .title { font-weight: 650; font-size: 13px; word-break: break-all; }
    .meta { margin-top: 4px; color: #64748b; font-size: 12px; word-break: break-all; }
    .badge { display: inline-block; margin: 4px 4px 0 0; padding: 2px 6px; border-radius: 999px; background: #e2e8f0; color: #334155; font-size: 11px; }
    .badge.used { background: #fee2e2; color: #991b1b; }
    .badge.unused { background: #dcfce7; color: #166534; }
    .badge.failed { background: #fef3c7; color: #92400e; }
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
  <div class="hint">本地运行：账号、标注、扫描索引保存到 local_data/；请勿提交该目录</div>
</header>
<main>
  <aside>
    <div class="pane-header">
      <h2>1. 导入 / 筛选邮箱</h2>
      <div class="row">
        <label class="file">批量选择 TXT 文件<input id="fileInput" type="file" accept=".txt,.csv" multiple></label>
        <button id="clearAccounts" class="danger">清空</button>
      </div>
      <p class="meta">每行：邮箱----密码----client_id----令牌 或 邮箱----x----client_id----令牌</p>
      <textarea id="accountText" placeholder="也可以粘贴多行账号后点导入"></textarea>
      <div class="row"><button id="importText" class="primary">导入粘贴内容</button></div>
      <p class="meta">搜索邮箱：</p>
      <input id="accountSearch" class="search" type="search" placeholder="输入邮箱关键词，如 outlook、gmail、用户名">
      <p class="meta">状态筛选：</p>
      <select id="markFilter">
        <option value="all">全部</option>
        <option value="used">疑似已用过</option>
        <option value="unused">未发现 OpenAI</option>
        <option value="unknown">未判断</option>
        <option value="failed">刷新失败</option>
        <option value="hit">关键词命中</option>
        <option value="nohit">无关键词命中</option>
      </select>
      <div class="row" style="margin-top:8px">
        <button id="selectVisible">全选当前</button>
        <button id="clearSelected">清除选择</button>
      </div>
      <div class="row" style="margin-top:8px">
        <button id="markUsed">标注已用</button>
        <button id="markUnused">标注未用</button>
        <button id="markUnknown">清除标注</button>
      </div>
    </div>
    <div id="accountStatus" class="status">未导入账号</div>
    <div id="accounts" class="list"></div>
  </aside>

  <section>
    <div class="pane-header">
      <h2>2. 刷新 / 扫描</h2>
      <p class="meta">关键词，逗号分隔：</p>
      <input id="keywordInput" class="keyword" value="openai, chatgpt, noreply@tm.openai.com, noreply@tm1.openai.com, noreply@email.openai.com, 你的临时 ChatGPT 登录代码">
      <div class="row" style="margin-top:8px">
        <label>最近 <input id="limit" type="number" min="1" max="200" value="50"> 封</label>
        <button id="riskCheck">评估风险</button>
        <button id="bulkStart" class="primary">全量刷新并扫描</button>
      </div>
      <div class="row" style="margin-top:8px">
        <button id="bulkPause">暂停</button>
        <button id="bulkResume">继续</button>
        <button id="bulkStop" class="danger">停止</button>
        <button id="refresh" class="primary">刷新当前邮箱</button>
      </div>
      <div class="row" style="margin-top:8px">
        <label><input id="autoRefresh" type="checkbox"> 当前邮箱自动刷新</label>
        <label>间隔 <input id="interval" type="number" min="10" max="3600" value="60"> 秒</label>
      </div>
    </div>
    <div id="bulkStatus" class="status">全量刷新未启动</div>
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
let bulkTimer = null;
let allAccounts = [];
let visibleAccountIds = [];
let selectedAccountIds = new Set();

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
function keywords() {
  return $('keywordInput').value.split(',').map(item => item.trim()).filter(Boolean);
}
function markLabel(acc) {
  const mark = acc.mark || 'unknown';
  if (mark === 'used') return '<span class="badge used">疑似已用过</span>';
  if (mark === 'unused') return '<span class="badge unused">未发现 OpenAI</span>';
  if (mark === 'failed') return '<span class="badge failed">刷新失败</span>';
  return '<span class="badge">未判断</span>';
}
function scanLabel(acc) {
  if (acc.hit_count > 0) return `<span class="badge used">命中 ${acc.hit_count}</span>`;
  if (acc.scan_status === 'ok') return '<span class="badge unused">无命中</span>';
  if (acc.scan_status === 'failed') return '<span class="badge failed">刷新失败</span>';
  return '<span class="badge">未扫描</span>';
}
function accountMatchesFilter(acc, filter) {
  if (filter === 'all') return true;
  if (filter === 'hit') return acc.hit_count > 0;
  if (filter === 'nohit') return acc.scan_status === 'ok' && acc.hit_count === 0;
  return (acc.mark || 'unknown') === filter;
}

async function loadAccounts() {
  const data = await api('/api/accounts');
  allAccounts = data.accounts;
  const box = $('accounts');
  box.innerHTML = '';
  const keyword = ($('accountSearch')?.value || '').trim().toLowerCase();
  const filter = $('markFilter')?.value || 'all';
  const filtered = allAccounts.filter(acc => {
    const matchesKeyword = keyword ? acc.email.toLowerCase().includes(keyword) : true;
    return matchesKeyword && accountMatchesFilter(acc, filter);
  });
  visibleAccountIds = filtered.map(acc => acc.id);
  setStatus('accountStatus', `已导入 ${allAccounts.length} 个邮箱，当前显示 ${filtered.length} 个，已选 ${selectedAccountIds.size} 个`, allAccounts.length ? 'ok' : '');
  filtered.forEach(acc => {
    const div = document.createElement('div');
    div.className = 'account' + (acc.id === selectedAccount ? ' active' : '');
    div.innerHTML = `<div class="row"><input type="checkbox" data-account-id="${acc.id}" ${selectedAccountIds.has(acc.id) ? 'checked' : ''}><div class="title">${escapeHtml(acc.email)}</div></div><div class="meta">${escapeHtml(acc.auth_mode)} · ${escapeHtml(acc.secret)}</div>${markLabel(acc)}${scanLabel(acc)}`;
    div.querySelector('input').onclick = ev => {
      ev.stopPropagation();
      const id = Number(ev.target.dataset.accountId);
      if (ev.target.checked) selectedAccountIds.add(id); else selectedAccountIds.delete(id);
      setStatus('accountStatus', `已导入 ${allAccounts.length} 个邮箱，当前显示 ${filtered.length} 个，已选 ${selectedAccountIds.size} 个`, 'ok');
    };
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
  const limit = Number($('limit').value || 50);
  setStatus('mailStatus', force ? '正在连接 IMAP 刷新...' : '读取缓存中...');
  const data = await api(`/api/accounts/${selectedAccount}/messages?limit=${limit}&refresh=${force ? 1 : 0}&keywords=${encodeURIComponent(keywords().join(','))}`);
  const box = $('mails');
  box.innerHTML = '';
  setStatus('mailStatus', `共 ${data.messages.length} 封邮件 · ${data.status || ''}`, 'ok');
  data.messages.forEach(mail => {
    const div = document.createElement('div');
    div.className = 'mail' + (mail.id === selectedMail ? ' active' : '');
    const hits = mail.hits?.length ? `<br>命中：${mail.hits.map(h => escapeHtml(h.keyword)).join(', ')}` : '';
    div.innerHTML = `<div class="title">${escapeHtml(mail.subject || '(无主题)')}</div><div class="meta">${escapeHtml(mail.from)}<br>${escapeHtml(mail.date)}<br>附件/图片：${mail.attachments.length}${hits}</div>`;
    div.onclick = () => showMail(mail.id);
    box.appendChild(div);
  });
  await loadAccounts();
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

async function applyMark(mark) {
  if (!selectedAccountIds.size) { setStatus('accountStatus', '请先选择邮箱', 'error'); return; }
  await api('/api/accounts/marks', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({account_ids: Array.from(selectedAccountIds), mark, note: 'bulk mark from WebUI'})});
  await loadAccounts();
}
async function riskCheck() {
  const data = await api(`/api/bulk-refresh/risk?limit=${Number($('limit').value || 50)}`);
  setStatus('bulkStatus', `风险：${data.level}；账号 ${data.account_count} 个；预计检查 ${data.estimated_messages} 封；建议：${data.recommendation}`);
  return data;
}
async function bulkStart() {
  const risk = await riskCheck();
  if (!confirm(`即将全量刷新 ${risk.account_count} 个邮箱\n风险等级：${risk.level}\n默认顺序刷新，每个账号之间延迟 2 秒。\n是否继续？`)) return;
  await api('/api/bulk-refresh/start', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({limit: Number($('limit').value || 50), keywords: keywords(), delay_seconds: 2})});
  startBulkPolling();
}
async function bulkAction(action) {
  await api(`/api/bulk-refresh/${action}`, {method:'POST'});
  await loadBulkStatus();
}
async function loadBulkStatus() {
  const data = await api('/api/bulk-refresh/status');
  const current = data.current_email ? `；当前 ${data.current_email}` : '';
  setStatus('bulkStatus', `运行：${data.running ? '是' : '否'}；暂停：${data.paused ? '是' : '否'}；完成 ${data.completed}/${data.total}；失败 ${data.failed}${current}`);
  if (!data.running && bulkTimer) { clearInterval(bulkTimer); bulkTimer = null; await loadAccounts(); }
}
function startBulkPolling() {
  if (bulkTimer) clearInterval(bulkTimer);
  bulkTimer = setInterval(() => loadBulkStatus().catch(e => setStatus('bulkStatus', e.message, 'error')), 1000);
  loadBulkStatus().catch(e => setStatus('bulkStatus', e.message, 'error'));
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
    for (const file of files) chunks.push(await file.text());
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
$('markFilter').onchange = () => loadAccounts().catch(e => setStatus('accountStatus', e.message, 'error'));
$('selectVisible').onclick = () => { visibleAccountIds.forEach(id => selectedAccountIds.add(id)); loadAccounts(); };
$('clearSelected').onclick = () => { selectedAccountIds.clear(); loadAccounts(); };
$('markUsed').onclick = () => applyMark('used').catch(e => setStatus('accountStatus', e.message, 'error'));
$('markUnused').onclick = () => applyMark('unused').catch(e => setStatus('accountStatus', e.message, 'error'));
$('markUnknown').onclick = () => applyMark('unknown').catch(e => setStatus('accountStatus', e.message, 'error'));
$('clearAccounts').onclick = async () => { await api('/api/accounts', {method:'DELETE'}); selectedAccount = null; selectedMail = null; selectedAccountIds.clear(); renderEmptyMail(); await loadAccounts(); $('mails').innerHTML=''; setStatus('mailStatus','请选择左侧邮箱'); };
$('refresh').onclick = () => loadMessages(true).catch(e => setStatus('mailStatus', e.message, 'error'));
$('riskCheck').onclick = () => riskCheck().catch(e => setStatus('bulkStatus', e.message, 'error'));
$('bulkStart').onclick = () => bulkStart().catch(e => setStatus('bulkStatus', e.message, 'error'));
$('bulkPause').onclick = () => bulkAction('pause').catch(e => setStatus('bulkStatus', e.message, 'error'));
$('bulkResume').onclick = () => bulkAction('resume').catch(e => setStatus('bulkStatus', e.message, 'error'));
$('bulkStop').onclick = () => bulkAction('stop').catch(e => setStatus('bulkStatus', e.message, 'error'));
$('autoRefresh').onchange = updateTimer; $('interval').onchange = updateTimer;
$('htmlTab').onclick = () => setTab(true); $('textTab').onclick = () => setTab(false);
loadAccounts().catch(e => setStatus('accountStatus', e.message, 'error'));
loadBulkStatus().catch(e => setStatus('bulkStatus', e.message, 'error'));
</script>
</body>
</html>
"""


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def normalized_keywords(keywords: Optional[List[str]] = None) -> List[str]:
    values = keywords or DEFAULT_KEYWORDS
    return [item.strip() for item in values if item and item.strip()]


def scan_messages_for_keywords(messages: List[ParsedEmail], keywords: Optional[List[str]] = None) -> List[dict]:
    search_terms = normalized_keywords(keywords)
    hits = []
    for index, message in enumerate(messages):
        haystack = "\n".join(
            [
                message.subject,
                message.from_address,
                message.to_addresses,
                message.text_body,
                message.html_body,
                "\n".join(attachment.filename for attachment in message.attachments),
            ]
        ).lower()
        for keyword in search_terms:
            if keyword.lower() in haystack:
                hits.append(
                    {
                        "message_index": index,
                        "keyword": keyword,
                        "subject": message.subject,
                        "from": message.from_address,
                        "date": message.date,
                    }
                )
    return hits


def evaluate_bulk_refresh_risk(account_count: int, limit: int, concurrency: int = 1) -> dict:
    estimated_messages = account_count * limit
    reasons = []
    level = "低"
    if account_count > 200:
        level = "高"
        reasons.append("账号数超过 200，建议分批刷新")
    elif account_count > 50:
        level = "中"
        reasons.append("账号数超过 50，建议低并发顺序刷新")
    if concurrency > 5:
        level = "高"
        reasons.append("并发超过 5，容易触发 IMAP/OAuth 频率限制")
    elif concurrency > 2 and level == "低":
        level = "中"
        reasons.append("并发超过 2，建议降低并发")
    if estimated_messages > 10000 and level != "高":
        level = "中"
        reasons.append("预计检查邮件数量较多")
    if not reasons:
        reasons.append("账号量和刷新参数较保守")
    recommendation = "默认顺序刷新，每个账号之间延迟 2 秒；如账号很多，建议分批运行。"
    return {
        "level": level,
        "account_count": account_count,
        "limit": limit,
        "concurrency": concurrency,
        "estimated_messages": estimated_messages,
        "reasons": reasons,
        "recommendation": recommendation,
    }


class WebMailState:
    def __init__(self, storage_path: Path = DEFAULT_STORAGE_PATH):
        self.lock = threading.RLock()
        self.storage_path = storage_path
        self.data_dir = storage_path.parent
        self.index_path = self.data_dir / "mail_index.json"
        self.marks_path = self.data_dir / "account_marks.json"
        self.settings_path = self.data_dir / "settings.json"
        self.accounts: List[AccountConfig] = []
        self.messages: Dict[int, List[ParsedEmail]] = {}
        self.status: Dict[int, str] = {}
        self.index: Dict[str, dict] = {}
        self.marks: Dict[str, dict] = {}
        self.settings: Dict[str, Any] = {"keywords": DEFAULT_KEYWORDS}
        self.bulk_job: Dict[str, Any] = self._empty_bulk_job()
        self.load_saved_accounts()
        self.load_index()
        self.load_marks()
        self.load_settings()

    def _empty_bulk_job(self) -> Dict[str, Any]:
        return {
            "running": False,
            "paused": False,
            "stop_requested": False,
            "total": 0,
            "completed": 0,
            "failed": 0,
            "current_email": "",
            "limit": 50,
            "started_at": None,
            "finished_at": None,
            "errors": [],
        }

    def _read_json(self, path: Path, default: dict) -> dict:
        if not path.exists():
            return default
        return json.loads(path.read_text(encoding="utf-8"))

    def _write_json(self, path: Path, payload: dict) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    def load_saved_accounts(self) -> None:
        payload = self._read_json(self.storage_path, {"accounts": []})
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

    def load_index(self) -> None:
        self.index = self._read_json(self.index_path, {})

    def load_marks(self) -> None:
        self.marks = self._read_json(self.marks_path, {})

    def load_settings(self) -> None:
        self.settings = self._read_json(self.settings_path, {"keywords": DEFAULT_KEYWORDS})

    def save_accounts(self) -> None:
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
        self._write_json(self.storage_path, payload)

    def save_index(self) -> None:
        self._write_json(self.index_path, self.index)

    def save_marks(self) -> None:
        self._write_json(self.marks_path, self.marks)

    def save_settings(self) -> None:
        self._write_json(self.settings_path, self.settings)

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
            self.index.clear()
            self.marks.clear()
            self.save_accounts()
            self.save_index()
            self.save_marks()

    def list_accounts(self) -> List[dict]:
        with self.lock:
            return [self._account_payload(index, account) for index, account in enumerate(self.accounts)]

    def refresh_messages(self, account_id: int, limit: int, keywords: Optional[List[str]] = None) -> List[ParsedEmail]:
        account = self.get_account(account_id)
        messages, resolved_mode = fetch_latest(account, limit=limit)
        if resolved_mode != (account.access_mode or "auto"):
            with self.lock:
                self.accounts[account_id] = apply_resolved_mode(account, resolved_mode)
                account = self.accounts[account_id]
                self.save_accounts()
        hits = scan_messages_for_keywords(messages, keywords or self.settings.get("keywords"))
        with self.lock:
            self.messages[account_id] = messages
            self.status[account_id] = f"last refresh ok via {resolved_mode}"
            self.index[account.email_address] = {
                "last_refresh": now_iso(),
                "status": "ok",
                "access_mode": resolved_mode,
                "messages_checked": len(messages),
                "keyword_hits": hits,
            }
            if hits:
                self.marks[account.email_address] = {"mark": "used", "note": "keyword hit", "updated_at": now_iso()}
                self.save_marks()
            self.save_index()
        return messages

    def mark_accounts(self, account_ids: List[int], mark: str, note: str = "") -> List[dict]:
        if mark not in {"used", "unused", "unknown", "failed"}:
            raise ValueError("unsupported mark")
        updated = []
        with self.lock:
            for account_id in account_ids:
                account = self.get_account(account_id)
                if mark == "unknown":
                    self.marks.pop(account.email_address, None)
                else:
                    self.marks[account.email_address] = {"mark": mark, "note": note, "updated_at": now_iso()}
                updated.append(self._account_payload(account_id, account))
            self.save_marks()
        return updated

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

    def risk(self, limit: int, concurrency: int = 1) -> dict:
        return evaluate_bulk_refresh_risk(len(self.accounts), limit, concurrency)

    def start_bulk_refresh(self, limit: int, keywords: Optional[List[str]], delay_seconds: float = 2.0) -> dict:
        with self.lock:
            if self.bulk_job["running"]:
                raise RuntimeError("bulk refresh already running")
            self.settings["keywords"] = normalized_keywords(keywords)
            self.save_settings()
            self.bulk_job = self._empty_bulk_job()
            self.bulk_job.update(
                {
                    "running": True,
                    "total": len(self.accounts),
                    "limit": limit,
                    "started_at": now_iso(),
                    "keywords": self.settings["keywords"],
                }
            )
            account_ids = list(range(len(self.accounts)))
        thread = threading.Thread(target=self._bulk_worker, args=(account_ids, limit, self.settings["keywords"], delay_seconds), daemon=True)
        thread.start()
        return self.bulk_status()

    def _bulk_worker(self, account_ids: List[int], limit: int, keywords: List[str], delay_seconds: float) -> None:
        for account_id in account_ids:
            with self.lock:
                if self.bulk_job["stop_requested"]:
                    break
            while True:
                with self.lock:
                    paused = self.bulk_job["paused"]
                    stopped = self.bulk_job["stop_requested"]
                if stopped:
                    break
                if not paused:
                    break
                time.sleep(0.5)
            with self.lock:
                if self.bulk_job["stop_requested"]:
                    break
                account = self.accounts[account_id]
                self.bulk_job["current_email"] = account.email_address
            try:
                self.refresh_messages(account_id, limit, keywords)
            except Exception as exc:
                with self.lock:
                    account = self.accounts[account_id]
                    self.status[account_id] = f"failed: {exc}"
                    self.index[account.email_address] = {
                        "last_refresh": now_iso(),
                        "status": "failed",
                        "error": str(exc),
                        "messages_checked": 0,
                        "keyword_hits": [],
                    }
                    self.marks[account.email_address] = {"mark": "failed", "note": str(exc), "updated_at": now_iso()}
                    self.bulk_job["failed"] += 1
                    self.bulk_job["errors"].append({"email": account.email_address, "error": str(exc)})
                    self.save_index()
                    self.save_marks()
            finally:
                with self.lock:
                    self.bulk_job["completed"] += 1
                if delay_seconds > 0:
                    time.sleep(delay_seconds)
        with self.lock:
            self.bulk_job["running"] = False
            self.bulk_job["paused"] = False
            self.bulk_job["current_email"] = ""
            self.bulk_job["finished_at"] = now_iso()

    def pause_bulk_refresh(self) -> dict:
        with self.lock:
            if self.bulk_job["running"]:
                self.bulk_job["paused"] = True
        return self.bulk_status()

    def resume_bulk_refresh(self) -> dict:
        with self.lock:
            if self.bulk_job["running"]:
                self.bulk_job["paused"] = False
        return self.bulk_status()

    def stop_bulk_refresh(self) -> dict:
        with self.lock:
            if self.bulk_job["running"]:
                self.bulk_job["stop_requested"] = True
                self.bulk_job["paused"] = False
        return self.bulk_status()

    def bulk_status(self) -> dict:
        with self.lock:
            return dict(self.bulk_job)

    def message_hits(self, account_id: int, message_id: int) -> List[dict]:
        account = self.get_account(account_id)
        hits = self.index.get(account.email_address, {}).get("keyword_hits", [])
        return [hit for hit in hits if hit.get("message_index") == message_id]

    def _account_payload(self, index: int, account: AccountConfig) -> dict:
        mark_payload = self.marks.get(account.email_address, {})
        index_payload = self.index.get(account.email_address, {})
        hits = index_payload.get("keyword_hits", [])
        return {
            "id": index,
            "email": account.email_address,
            "auth_mode": account.auth_mode,
            "secret": account.secret_preview(),
            "mark": mark_payload.get("mark", "unknown"),
            "note": mark_payload.get("note", ""),
            "scan_status": index_payload.get("status", "not_scanned"),
            "hit_count": len(hits),
            "last_refresh": index_payload.get("last_refresh"),
        }


def message_summary(message_id: int, message: ParsedEmail, hits: Optional[List[dict]] = None) -> dict:
    return {
        "id": message_id,
        "subject": message.subject,
        "from": message.from_address,
        "date": message.date,
        "attachments": [attachment_payload(index, item) for index, item in enumerate(message.attachments)],
        "hits": hits or [],
    }


def message_payload(message_id: int, message: ParsedEmail, hits: Optional[List[dict]] = None) -> dict:
    payload = message_summary(message_id, message, hits)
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
            if parsed.path == "/api/bulk-refresh/risk":
                query = parse_qs(parsed.query)
                limit = max(1, min(200, int(query.get("limit", ["50"])[0])))
                self.send_json(self.state.risk(limit=limit, concurrency=1))
                return
            if parsed.path == "/api/bulk-refresh/status":
                self.send_json(self.state.bulk_status())
                return

            parts = [part for part in parsed.path.split("/") if part]
            if len(parts) == 4 and parts[:2] == ["api", "accounts"] and parts[3] == "messages":
                account_id = int(parts[2])
                query = parse_qs(parsed.query)
                limit = max(1, min(200, int(query.get("limit", ["50"])[0])))
                refresh = query.get("refresh", ["0"])[0] == "1"
                keywords = normalized_keywords(query.get("keywords", [""])[0].split(",")) if query.get("keywords") else None
                messages = self.state.refresh_messages(account_id, limit, keywords) if refresh else self.state.get_messages(account_id)
                self.send_json(
                    {
                        "messages": [message_summary(index, message, self.state.message_hits(account_id, index)) for index, message in enumerate(messages)],
                        "status": self.state.account_status(account_id),
                    }
                )
                return

            if len(parts) == 5 and parts[:2] == ["api", "accounts"] and parts[3] == "messages":
                account_id = int(parts[2])
                message_id = int(parts[4])
                self.send_json(message_payload(message_id, self.state.get_message(account_id, message_id), self.state.message_hits(account_id, message_id)))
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
            if parsed.path == "/api/accounts/marks":
                payload = self.read_json()
                updated = self.state.mark_accounts([int(item) for item in payload.get("account_ids", [])], str(payload.get("mark", "unknown")), str(payload.get("note", "")))
                self.send_json({"accounts": updated})
                return
            if parsed.path == "/api/bulk-refresh/start":
                payload = self.read_json()
                status = self.state.start_bulk_refresh(
                    limit=max(1, min(200, int(payload.get("limit", 50)))),
                    keywords=payload.get("keywords") or DEFAULT_KEYWORDS,
                    delay_seconds=max(0.0, float(payload.get("delay_seconds", 2))),
                )
                self.send_json(status)
                return
            if parsed.path == "/api/bulk-refresh/pause":
                self.send_json(self.state.pause_bulk_refresh())
                return
            if parsed.path == "/api/bulk-refresh/resume":
                self.send_json(self.state.resume_bulk_refresh())
                return
            if parsed.path == "/api/bulk-refresh/stop":
                self.send_json(self.state.stop_bulk_refresh())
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
