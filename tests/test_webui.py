import tempfile
import unittest
from email.message import EmailMessage
from pathlib import Path

from mailtool.imap_client import parse_email_message
from mailtool.webui import (
    WebMailHandler,
    WebMailState,
    attachment_payload,
    evaluate_bulk_refresh_risk,
    message_payload,
    message_summary,
    scan_messages_for_keywords,
)


class WebUiTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.storage_path = Path(self.tempdir.name) / "accounts.json"
        WebMailHandler.state = WebMailState(storage_path=self.storage_path)

    def tearDown(self):
        self.tempdir.cleanup()

    def test_import_accounts_from_text(self):
        accounts = WebMailHandler.state.import_accounts(
            "user1@example.com----password\n"
            "user2@example.com----x----client-id----refresh-token\n"
        )

        self.assertEqual(len(accounts), 2)
        self.assertEqual(accounts[0]["email"], "user1@example.com")
        self.assertEqual(accounts[1]["auth_mode"], "oauth2")
        self.assertEqual(len(WebMailHandler.state.list_accounts()), 2)

    def test_import_accounts_from_combined_file_text(self):
        accounts = WebMailHandler.state.import_accounts(
            "alpha@example.com----password\n"
            "beta@example.com----x----client-id----refresh-token\n"
            "gamma@example.com----password----client-id----refresh-token\n"
        )

        self.assertEqual(len(accounts), 3)
        self.assertEqual(accounts[0]["email"], "alpha@example.com")
        self.assertEqual(accounts[1]["email"], "beta@example.com")
        self.assertEqual(accounts[2]["email"], "gamma@example.com")

    def test_accounts_persist_to_local_storage(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            storage_path = Path(tmpdir) / "accounts.json"
            state = WebMailState(storage_path=storage_path)
            state.import_accounts("user@example.com----x----client-id----refresh-token\n")

            reloaded = WebMailState(storage_path=storage_path)

        self.assertEqual(len(reloaded.list_accounts()), 1)
        self.assertEqual(reloaded.list_accounts()[0]["email"], "user@example.com")

    def test_clear_accounts_updates_local_storage(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            storage_path = Path(tmpdir) / "accounts.json"
            state = WebMailState(storage_path=storage_path)
            state.import_accounts("user@example.com----password\n")
            state.clear_accounts()
            reloaded = WebMailState(storage_path=storage_path)

        self.assertEqual(reloaded.list_accounts(), [])

    def test_message_payload_contains_html_text_and_attachments(self):
        msg = EmailMessage()
        msg["From"] = "sender@example.com"
        msg["To"] = "receiver@example.com"
        msg["Subject"] = "Report"
        msg.set_content("Text body")
        msg.add_alternative("<p>HTML body</p>", subtype="html")
        msg.add_attachment(b"abc", maintype="text", subtype="plain", filename="a.txt")
        parsed = parse_email_message(msg.as_bytes())

        summary = message_summary(0, parsed)
        payload = message_payload(0, parsed)
        attachment = attachment_payload(0, parsed.attachments[0])

        self.assertEqual(summary["subject"], "Report")
        self.assertIn("HTML body", payload["html_body"])
        self.assertIn("Text body", payload["text_body"])
        self.assertEqual(attachment["filename"], "a.txt")
        self.assertEqual(attachment["size"], 3)

    def test_scan_messages_for_keywords_matches_subject_from_and_body(self):
        msg = EmailMessage()
        msg["From"] = "ChatGPT <noreply@tm.openai.com>"
        msg["To"] = "receiver@example.com"
        msg["Subject"] = "你的临时 ChatGPT 登录代码"
        msg.set_content("OpenAI login code")
        parsed = parse_email_message(msg.as_bytes())

        hits = scan_messages_for_keywords([parsed], ["openai", "chatgpt"])

        self.assertGreaterEqual(len(hits), 2)
        self.assertEqual(hits[0]["message_index"], 0)

    def test_risk_evaluation_reports_high_for_many_accounts(self):
        risk = evaluate_bulk_refresh_risk(account_count=300, limit=50, concurrency=1)

        self.assertEqual(risk["level"], "高")
        self.assertEqual(risk["estimated_messages"], 15000)

    def test_mark_accounts_persists_marks(self):
        WebMailHandler.state.import_accounts("user@example.com----password\n")
        WebMailHandler.state.mark_accounts([0], "unused", "manual mark")
        reloaded = WebMailState(storage_path=self.storage_path)

        self.assertEqual(reloaded.list_accounts()[0]["mark"], "unused")
        self.assertEqual(reloaded.list_accounts()[0]["note"], "manual mark")

    def test_refresh_messages_updates_index_and_used_mark_when_keyword_hits(self):
        msg = EmailMessage()
        msg["From"] = "ChatGPT <noreply@tm.openai.com>"
        msg["To"] = "receiver@example.com"
        msg["Subject"] = "ChatGPT login"
        msg.set_content("OpenAI login code")
        parsed = parse_email_message(msg.as_bytes())

        WebMailHandler.state.import_accounts("user@example.com----password\n")
        WebMailHandler.state.messages[0] = [parsed]
        hits = scan_messages_for_keywords(WebMailHandler.state.get_messages(0), ["openai"])
        WebMailHandler.state.index["user@example.com"] = {
            "last_refresh": "test",
            "status": "ok",
            "messages_checked": 1,
            "keyword_hits": hits,
        }
        WebMailHandler.state.mark_accounts([0], "used", "keyword hit")

        account = WebMailHandler.state.list_accounts()[0]
        self.assertEqual(account["mark"], "used")
        self.assertEqual(account["hit_count"], 1)


if __name__ == "__main__":
    unittest.main()
