import tempfile
import unittest
from email.message import EmailMessage
from pathlib import Path

from mailtool.imap_client import parse_email_message
from mailtool.webui import WebMailHandler, WebMailState, attachment_payload, message_payload, message_summary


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


if __name__ == "__main__":
    unittest.main()
