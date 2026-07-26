from dataclasses import replace
from typing import List, Optional, Tuple

from .accounts import AccountConfig
from .graph_client import GraphMailClient
from .imap_client import ImapMailClient, ParsedEmail


def fetch_latest(
    account: AccountConfig,
    limit: int = 10,
    prefer: str = "",
    recipient: Optional[str] = "__own__",
) -> Tuple[List[ParsedEmail], str]:
    """Fetch the latest messages, returning (messages, resolved_mode).

    By default only messages addressed to the account's own email are
    returned. This matters for shared/sub-mailboxes that share one receiving
    system: the raw inbox contains mail for many sub-addresses, so filtering by
    recipient isolates this account's mail. Pass recipient=None or "" to fetch
    the shared inbox unfiltered.

    resolved_mode is "imap" or "graph". When access_mode is "auto" we try IMAP
    first and fall back to the Microsoft Graph REST API when IMAP is not
    available for the account (e.g. shared/sub-mailboxes that are Graph-only).
    """
    requested = (prefer or account.access_mode or "auto").lower()
    if requested == "graph":
        order = ["graph"]
    elif requested == "imap":
        order = ["imap", "graph"]
    else:
        order = ["imap", "graph"]

    to_address = account.email_address if recipient == "__own__" else (recipient or "")

    last_error: Exception = RuntimeError("no fetch mode attempted")
    for mode in order:
        try:
            if mode == "imap":
                messages = ImapMailClient(account).fetch_latest(limit=limit, recipient=to_address)
            else:
                messages = GraphMailClient(account).fetch_latest(limit=limit, recipient=to_address)
            return messages, mode
        except Exception as exc:
            last_error = exc
    raise RuntimeError(f"all mail fetch modes failed: {last_error}")


def apply_resolved_mode(account: AccountConfig, resolved_mode: str) -> AccountConfig:
    if not resolved_mode or resolved_mode == (account.access_mode or "auto"):
        return account
    return replace(account, access_mode=resolved_mode)
