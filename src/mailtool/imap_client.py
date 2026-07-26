import re
from dataclasses import dataclass, field
from email import policy
from email.header import decode_header, make_header
from email.message import Message
from email.parser import BytesParser
from html import escape
from imaplib import IMAP4_SSL
from pathlib import Path
from typing import List, Optional

from .accounts import AccountConfig
from .oauth2 import SCOPE_IMAP, get_microsoft_access_token


@dataclass(frozen=True)
class Attachment:
    filename: str
    content_type: str
    content: bytes


@dataclass(frozen=True)
class ParsedEmail:
    subject: str
    from_address: str
    to_addresses: str
    date: str
    message_id: str
    text_body: str = ""
    html_body: str = ""
    attachments: List[Attachment] = field(default_factory=list)


def _decode_header_value(value: Optional[str]) -> str:
    if not value:
        return ""
    return str(make_header(decode_header(value)))


def _payload_text(part: Message) -> str:
    payload = part.get_payload(decode=True)
    if payload is None:
        return ""
    charset = part.get_content_charset() or "utf-8"
    return payload.decode(charset, errors="replace")


def _safe_filename(value: str, fallback: str) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", value).strip().strip(".")
    return cleaned[:120] or fallback


def _attachment_name(part: Message, index: int) -> str:
    filename = _decode_header_value(part.get_filename())
    if filename:
        return _safe_filename(filename, f"attachment-{index}")

    content_id = (part.get("Content-ID") or "").strip("<>")
    if content_id:
        return _safe_filename(content_id, f"inline-{index}")

    extension = part.get_content_subtype() or "bin"
    prefix = "inline" if part.get_content_disposition() == "inline" else "attachment"
    return f"{prefix}-{index}.{extension}"


def parse_email_message(raw_message: bytes) -> ParsedEmail:
    message = BytesParser(policy=policy.default).parsebytes(raw_message)
    text_parts: List[str] = []
    html_parts: List[str] = []
    attachments: List[Attachment] = []

    for index, part in enumerate(message.walk(), start=1):
        if part.is_multipart():
            continue

        disposition = part.get_content_disposition()
        content_type = part.get_content_type()
        filename = part.get_filename()

        if disposition in {"attachment", "inline"} or filename:
            attachments.append(
                Attachment(
                    filename=_attachment_name(part, index),
                    content_type=content_type,
                    content=part.get_payload(decode=True) or b"",
                )
            )
            continue

        if content_type == "text/plain":
            text_parts.append(_payload_text(part))
        elif content_type == "text/html":
            html_parts.append(_payload_text(part))

    return ParsedEmail(
        subject=_decode_header_value(message.get("Subject")),
        from_address=_decode_header_value(message.get("From")),
        to_addresses=_decode_header_value(message.get("To")),
        date=_decode_header_value(message.get("Date")),
        message_id=_decode_header_value(message.get("Message-ID")),
        text_body="\n".join(part for part in text_parts if part),
        html_body="\n".join(part for part in html_parts if part),
        attachments=attachments,
    )


def save_parsed_email(message: ParsedEmail, output_dir: str | Path, index: int) -> Path:
    subject = _safe_filename(message.subject, "no-subject")
    message_dir = Path(output_dir) / f"{index:03d}-{subject}"
    attachments_dir = message_dir / "attachments"
    message_dir.mkdir(parents=True, exist_ok=True)
    attachments_dir.mkdir(exist_ok=True)

    metadata = (
        f"Subject: {message.subject}\n"
        f"From: {message.from_address}\n"
        f"To: {message.to_addresses}\n"
        f"Date: {message.date}\n"
        f"Message-ID: {message.message_id}\n"
    )
    (message_dir / "metadata.txt").write_text(metadata, encoding="utf-8")
    (message_dir / "message.txt").write_text(message.text_body or "", encoding="utf-8")

    html_body = message.html_body
    if not html_body:
        html_body = f"<pre>{escape(message.text_body)}</pre>"

    (message_dir / "message.html").write_text(html_body, encoding="utf-8")

    saved_attachments = []
    for attachment in message.attachments:
        attachment_path = attachments_dir / _safe_filename(attachment.filename, "attachment")
        attachment_path.write_bytes(attachment.content)
        saved_attachments.append(f"{attachment.filename}\t{attachment.content_type}\t{attachment_path}\n")

    (message_dir / "attachments.txt").write_text("".join(saved_attachments), encoding="utf-8")
    return message_dir


def build_xoauth2_string(email_address: str, access_token: str) -> str:
    return f"user={email_address}\x01auth=Bearer {access_token}\x01\x01"


class ImapMailClient:
    def __init__(self, account: AccountConfig, timeout: int = 30):
        self.account = account
        self.timeout = timeout

    def _connect(self) -> IMAP4_SSL:
        client = IMAP4_SSL(self.account.imap_host, self.account.imap_port, timeout=self.timeout)
        if self.account.auth_mode == "password":
            if not self.account.password:
                raise ValueError("password authentication requires password")
            client.login(self.account.email_address, self.account.password)
            return client

        if self.account.auth_mode == "oauth2":
            token = get_microsoft_access_token(self.account, scope=self.account.scope or SCOPE_IMAP)
            auth_string = build_xoauth2_string(self.account.email_address, token)
            client.authenticate("XOAUTH2", lambda _challenge: auth_string.encode("utf-8"))
            return client

        raise ValueError(f"unsupported auth mode: {self.account.auth_mode}")

    def fetch_latest(
        self,
        mailbox: str = "INBOX",
        limit: int = 10,
        criteria: str = "ALL",
        recipient: Optional[str] = None,
    ) -> List[ParsedEmail]:
        client = self._connect()
        try:
            status, _ = client.select(mailbox, readonly=True)
            if status != "OK":
                raise RuntimeError(f"failed to select mailbox: {mailbox}")

            if recipient:
                status, data = client.search(None, "TO", recipient)
            else:
                status, data = client.search(None, criteria)
            if status != "OK" or not data or not data[0]:
                return []

            ids = data[0].split()[-limit:]
            messages: List[ParsedEmail] = []
            for message_id in reversed(ids):
                status, fetched = client.fetch(message_id, "(RFC822)")
                if status != "OK":
                    continue
                for item in fetched:
                    if isinstance(item, tuple) and item[1]:
                        messages.append(parse_email_message(item[1]))
            return messages
        finally:
            try:
                client.close()
            except Exception:
                pass
            client.logout()
