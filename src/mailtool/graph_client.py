import base64
import json
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

from .accounts import AccountConfig
from .imap_client import Attachment, ParsedEmail
from .oauth2 import SCOPE_GRAPH, get_microsoft_access_token

GRAPH_BASE = "https://graph.microsoft.com/v1.0"


def _address_string(email_address: dict) -> str:
    name = email_address.get("name") or ""
    address = email_address.get("address") or ""
    if not address:
        return ""
    if name:
        return f"{name} <{address}>"
    return address


def parse_graph_message(item: dict, attachments_raw: list) -> ParsedEmail:
    body = item.get("body") or {}
    content_type = (body.get("contentType") or "").lower()
    content = body.get("content") or ""

    if content_type == "text":
        text_body = content
        html_body = ""
    else:
        html_body = content
        text_body = item.get("bodyPreview") or ""

    attachments: list = []
    for raw in attachments_raw:
        content_bytes = b""
        content_b64 = raw.get("contentBytes")
        if content_b64:
            try:
                content_bytes = base64.b64decode(content_b64)
            except (ValueError, TypeError):
                content_bytes = b""
        attachments.append(
            Attachment(
                filename=raw.get("name") or "attachment",
                content_type=raw.get("contentType") or "application/octet-stream",
                content=content_bytes,
            )
        )

    from_address = _address_string(item.get("from", {}).get("emailAddress", {}) or {})
    to_addresses = ", ".join(
        _address_string(recipient.get("emailAddress", {}) or {})
        for recipient in item.get("toRecipients", [])
    )

    return ParsedEmail(
        subject=item.get("subject") or "",
        from_address=from_address,
        to_addresses=to_addresses,
        date=item.get("receivedDateTime") or "",
        message_id=item.get("id") or "",
        text_body=text_body,
        html_body=html_body,
        attachments=attachments,
    )


class GraphMailClient:
    def __init__(self, account: AccountConfig, timeout: int = 30):
        self.account = account
        self.timeout = timeout
        self._token: str = ""

    def _auth_headers(self) -> dict:
        if not self._token:
            self._token = get_microsoft_access_token(self.account, scope=SCOPE_GRAPH, timeout=self.timeout)
        return {
            "Authorization": f"Bearer {self._token}",
            "Accept": "application/json",
        }

    def _get_json(self, url: str) -> dict:
        request = Request(url, headers=self._auth_headers(), method="GET")
        with urlopen(request, timeout=self.timeout) as response:
            return json.loads(response.read().decode("utf-8"))

    def _list_messages(self, limit: int, recipient: str = "") -> list:
        select = ",".join(
            [
                "id",
                "subject",
                "from",
                "receivedDateTime",
                "toRecipients",
                "ccRecipients",
                "body",
                "bodyPreview",
                "hasAttachments",
            ]
        )
        if recipient:
            params = {
                "$count": "true",
                "$top": str(max(1, min(50, limit))),
                "$select": select,
                "$search": f'to:{recipient}',
            }
            url = f"{GRAPH_BASE}/me/messages?{urlencode(params)}"
            headers = {**self._auth_headers(), "ConsistencyLevel": "eventual"}
        else:
            params = {
                "$top": str(max(1, min(50, limit))),
                "$orderby": "receivedDateTime desc",
                "$select": select,
            }
            url = f"{GRAPH_BASE}/me/mailFolders/inbox/messages?{urlencode(params)}"
            headers = self._auth_headers()
        request = Request(url, headers=headers, method="GET")
        with urlopen(request, timeout=self.timeout) as response:
            return json.loads(response.read().decode("utf-8")).get("value", [])

    def _list_attachments(self, message_id: str) -> list:
        url = f"{GRAPH_BASE}/me/messages/{quote(message_id, safe='')}/attachments"
        data = self._get_json(url)
        return data.get("value", [])

    def fetch_latest(self, limit: int = 10, mailbox: str = "INBOX", recipient: str = "") -> list:
        items = self._list_messages(limit, recipient=recipient)
        messages: list = []
        for item in items[:limit]:
            attachments_raw = []
            if item.get("hasAttachments"):
                try:
                    attachments_raw = self._list_attachments(item.get("id", ""))
                except Exception:
                    attachments_raw = []
            messages.append(parse_graph_message(item, attachments_raw))
        return messages
