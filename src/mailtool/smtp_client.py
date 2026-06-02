from base64 import b64encode
from email.message import EmailMessage
from smtplib import SMTP
from typing import Iterable, Optional

from .accounts import AccountConfig
from .imap_client import build_xoauth2_string
from .oauth2 import get_microsoft_access_token


def build_email_message(
    sender: str,
    recipients: Iterable[str],
    subject: str,
    body: str,
    html: Optional[str] = None,
) -> EmailMessage:
    message = EmailMessage()
    recipient_list = list(recipients)
    message["From"] = sender
    message["To"] = ", ".join(recipient_list)
    message["Subject"] = subject
    message.set_content(body)
    if html:
        message.add_alternative(html, subtype="html")
    return message


class SmtpMailClient:
    def __init__(self, account: AccountConfig, timeout: int = 30):
        self.account = account
        self.timeout = timeout

    def send(self, recipients: Iterable[str], subject: str, body: str, html: Optional[str] = None) -> None:
        recipient_list = list(recipients)
        message = build_email_message(self.account.email_address, recipient_list, subject, body, html)
        with SMTP(self.account.smtp_host, self.account.smtp_port, timeout=self.timeout) as client:
            client.ehlo()
            client.starttls()
            client.ehlo()

            if self.account.auth_mode == "password":
                if not self.account.password:
                    raise ValueError("password authentication requires password")
                client.login(self.account.email_address, self.account.password)
            elif self.account.auth_mode == "oauth2":
                token = get_microsoft_access_token(self.account)
                auth_string = build_xoauth2_string(self.account.email_address, token)
                encoded_auth = b64encode(auth_string.encode("utf-8")).decode("ascii")
                code, response = client.docmd("AUTH", "XOAUTH2 " + encoded_auth)
                if code != 235:
                    raise RuntimeError(f"smtp xoauth2 authentication failed: {code} {response!r}")
            else:
                raise ValueError(f"unsupported auth mode: {self.account.auth_mode}")

            client.send_message(message)
