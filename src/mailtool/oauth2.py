import json
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from .accounts import AccountConfig

MICROSOFT_TOKEN_URL = "https://login.microsoftonline.com/common/oauth2/v2.0/token"
MICROSOFT_SCOPE = "https://outlook.office.com/IMAP.AccessAsUser.All https://outlook.office.com/SMTP.Send offline_access"


def get_microsoft_access_token(account: AccountConfig, timeout: int = 30) -> str:
    if not account.client_id or not account.refresh_token:
        raise ValueError("oauth2 authentication requires client_id and refresh_token")

    body = urlencode(
        {
            "client_id": account.client_id,
            "grant_type": "refresh_token",
            "refresh_token": account.refresh_token,
            "scope": MICROSOFT_SCOPE,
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
