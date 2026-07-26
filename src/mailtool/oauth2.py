import json
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from .accounts import AccountConfig

MICROSOFT_TOKEN_URL = "https://login.microsoftonline.com/common/oauth2/v2.0/token"

# Scopes requested when exchanging the refresh token for an access token.
# https://outlook.office.com/.default  -> token usable with IMAP/POP3/SMTP via outlook.office365.com (XOAUTH2)
# https://graph.microsoft.com/.default -> token usable with the Microsoft Graph REST API (/me/messages)
SCOPE_IMAP = "https://outlook.office.com/.default"
SCOPE_GRAPH = "https://graph.microsoft.com/.default"


def get_microsoft_access_token(
    account: AccountConfig,
    scope: str = SCOPE_IMAP,
    timeout: int = 30,
) -> str:
    if not account.client_id or not account.refresh_token:
        raise ValueError("oauth2 authentication requires client_id and refresh_token")

    body = urlencode(
        {
            "client_id": account.client_id,
            "grant_type": "refresh_token",
            "refresh_token": account.refresh_token,
            "scope": scope,
        }
    ).encode("utf-8")
    request = Request(
        MICROSOFT_TOKEN_URL,
        data=body,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    with urlopen(request, timeout=timeout) as response:
        payload = json.loads(response.read().decode("utf-8"))
    access_token = payload.get("access_token")
    if not access_token:
        raise RuntimeError(f"token response did not include access_token: {payload}")
    return access_token
