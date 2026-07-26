import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional, Union

OUTLOOK_IMAP_HOST = "outlook.office365.com"
OUTLOOK_SMTP_HOST = "smtp.office365.com"
ACCOUNT_DELIMITER = "----x----"

UUID_RE = re.compile(
    r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
)


@dataclass(frozen=True)
class AccountConfig:
    email_address: str
    auth_mode: str
    password: Optional[str] = None
    client_id: Optional[str] = None
    refresh_token: Optional[str] = None
    imap_host: str = OUTLOOK_IMAP_HOST
    imap_port: int = 993
    smtp_host: str = OUTLOOK_SMTP_HOST
    smtp_port: int = 587
    access_mode: str = "auto"
    scope: Optional[str] = None

    def secret_preview(self) -> str:
        secret = self.refresh_token or self.password or ""
        if not secret:
            return ""
        if len(secret) <= 8:
            return "*" * len(secret)
        return f"{secret[:4]}...{secret[-4:]}"

    def __repr__(self) -> str:
        return (
            "AccountConfig("
            f"email_address={self.email_address!r}, "
            f"auth_mode={self.auth_mode!r}, "
            f"access_mode={self.access_mode!r}, "
            f"imap_host={self.imap_host!r}, "
            f"smtp_host={self.smtp_host!r})"
        )


def _identify_client_and_token(a: str, b: str) -> "tuple[str, str]":
    """Return (client_id, refresh_token) regardless of the field order.

    Microsoft client_id values are UUIDs; refresh tokens are long strings.
    When neither matches a UUID we fall back to the shorter value being the client_id.
    """
    a_uuid = bool(UUID_RE.match(a.strip()))
    b_uuid = bool(UUID_RE.match(b.strip()))
    if a_uuid and not b_uuid:
        return a, b
    if b_uuid and not a_uuid:
        return b, a
    if len(a) <= len(b):
        return a, b
    return b, a


def parse_account_line(line: str) -> AccountConfig:
    stripped = line.strip().lstrip("﻿")
    if not stripped:
        raise ValueError("account line is empty")

    if ACCOUNT_DELIMITER in stripped:
        email_address, secret = stripped.split(ACCOUNT_DELIMITER, 1)
        if not email_address or not secret:
            raise ValueError("account line must include email and secret")

        if "----" not in secret:
            return AccountConfig(email_address=email_address, auth_mode="password", password=secret)

        first, second = secret.split("----", 1)
        client_id, refresh_token = _identify_client_and_token(first, second)
        if not client_id or not refresh_token:
            raise ValueError("oauth2 account line must include client_id and refresh_token")
        return AccountConfig(
            email_address=email_address,
            auth_mode="oauth2",
            client_id=client_id,
            refresh_token=refresh_token,
            access_mode="auto",
        )

    parts = stripped.split("----")
    if len(parts) == 2:
        email_address, password = parts
        if not email_address or not password:
            raise ValueError("password account line must include email and password")
        return AccountConfig(email_address=email_address, auth_mode="password", password=password)

    if len(parts) == 4:
        email_address, password, third, fourth = parts
        client_id, refresh_token = _identify_client_and_token(third, fourth)
        if not email_address or not client_id or not refresh_token:
            raise ValueError("oauth2 account line must include email, client_id, and refresh_token")
        return AccountConfig(
            email_address=email_address,
            auth_mode="oauth2",
            password=password or None,
            client_id=client_id,
            refresh_token=refresh_token,
            access_mode="auto",
        )

    raise ValueError(
        "unsupported account format; expected email----password, "
        "email----client_id----refresh_token, email----token----client_id, "
        "email----x----password, or email----x----token----client_id"
    )


def load_accounts(path: Union[str, Path]) -> List[AccountConfig]:
    account_path = Path(path)
    accounts: List[AccountConfig] = []
    for line in account_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        accounts.append(parse_account_line(line))
    return accounts
