import argparse
import json
from pathlib import Path

from .accounts import load_accounts
from .fetcher import apply_resolved_mode, fetch_latest
from .imap_client import save_parsed_email
from .smtp_client import SmtpMailClient


def _account(path: Path, index: int):
    accounts = load_accounts(path)
    if index < 0 or index >= len(accounts):
        raise SystemExit(f"account index out of range: {index}; loaded {len(accounts)} account(s)")
    return accounts[index]


def cmd_parse_test(args):
    accounts = load_accounts(args.accounts)
    print(
        json.dumps(
            [
                {
                    "email": account.email_address,
                    "auth_mode": account.auth_mode,
                    "imap_host": account.imap_host,
                    "smtp_host": account.smtp_host,
                    "secret": account.secret_preview(),
                }
                for account in accounts
            ],
            ensure_ascii=False,
            indent=2,
        )
    )


def cmd_receive(args):
    account = _account(args.accounts, args.account_index)
    messages, resolved_mode = fetch_latest(account, limit=args.limit)
    saved_dirs = []
    if args.output_dir:
        args.output_dir.mkdir(parents=True, exist_ok=True)
        for index, message in enumerate(messages, start=1):
            saved_dirs.append(str(save_parsed_email(message, args.output_dir, index)))

    print(
        json.dumps(
            [
                {
                    "subject": message.subject,
                    "from": message.from_address,
                    "date": message.date,
                    "text_body": message.text_body[: args.body_chars],
                    "html_body_preview": message.html_body[: args.body_chars],
                    "attachments": [attachment.filename for attachment in message.attachments],
                    "saved_to": saved_dirs[index] if index < len(saved_dirs) else None,
                }
                for index, message in enumerate(messages)
            ],
            ensure_ascii=False,
            indent=2,
        )
    )
    print(f"resolved_mode: {resolved_mode}")


def cmd_fetch_test(args):
    account = _account(args.accounts, args.account_index)
    recipient = None if args.all else (args.to or "__own__")
    messages, resolved_mode = fetch_latest(account, limit=args.limit, prefer=args.mode, recipient=recipient)
    print(f"resolved_mode: {resolved_mode}")
    print(f"email: {account.email_address}")
    filter_desc = "all (shared inbox)" if args.all else (args.to or account.email_address)
    print(f"filtered_to: {filter_desc}")
    print(f"count: {len(messages)}")
    print(
        json.dumps(
            [
                {
                    "subject": message.subject,
                    "from": message.from_address,
                    "date": message.date,
                    "to": message.to_addresses,
                    "attachments": [attachment.filename for attachment in message.attachments],
                }
                for message in messages
            ],
            ensure_ascii=False,
            indent=2,
        )
    )


def cmd_send(args):
    account = _account(args.accounts, args.account_index)
    SmtpMailClient(account).send(args.to, args.subject, args.body, args.html)
    print("sent")


def build_parser():
    parser = argparse.ArgumentParser(description="IMAP/SMTP mail receive, parse, and send utility")
    parser.add_argument("--accounts", type=Path, default=Path("test.txt"), help="account file path")
    parser.add_argument("--account-index", type=int, default=0, help="zero-based account index")
    subparsers = parser.add_subparsers(dest="command", required=True)

    parse_test = subparsers.add_parser("parse-test", help="parse account file without network access")
    parse_test.set_defaults(func=cmd_parse_test)

    receive = subparsers.add_parser("receive", help="fetch and parse latest messages (IMAP or Graph)")
    receive.add_argument("--limit", type=int, default=10)
    receive.add_argument("--body-chars", type=int, default=500)
    receive.add_argument("--output-dir", type=Path, help="save full message.html, message.txt, and attachments")
    receive.set_defaults(func=cmd_receive)

    fetch_test = subparsers.add_parser("fetch-test", help="fetch latest messages and report which mode worked")
    fetch_test.add_argument("--limit", type=int, default=10)
    fetch_test.add_argument("--mode", default="", choices=["", "auto", "imap", "graph"])
    fetch_test.add_argument("--to", default="", help="filter by recipient address (default: the account's own email)")
    fetch_test.add_argument("--all", action="store_true", help="do not filter by recipient (shared inbox)")
    fetch_test.set_defaults(func=cmd_fetch_test)

    send = subparsers.add_parser("send", help="send an SMTP email")
    send.add_argument("--to", nargs="+", required=True)
    send.add_argument("--subject", required=True)
    send.add_argument("--body", required=True)
    send.add_argument("--html")
    send.set_defaults(func=cmd_send)

    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
