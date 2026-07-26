import tempfile
import unittest
from email.message import EmailMessage
from pathlib import Path

from mailtool.graph_client import parse_graph_message
from mailtool.imap_client import parse_email_message, save_parsed_email


class EmailParsingTests(unittest.TestCase):
    def test_parse_plain_text_message(self):
        msg = EmailMessage()
        msg["From"] = "sender@example.com"
        msg["To"] = "receiver@example.com"
        msg["Subject"] = "Hello"
        msg.set_content("Plain body")

        parsed = parse_email_message(msg.as_bytes())

        self.assertEqual(parsed.subject, "Hello")
        self.assertEqual(parsed.from_address, "sender@example.com")
        self.assertEqual(parsed.text_body.strip(), "Plain body")
        self.assertEqual(parsed.attachments, [])

    def test_parse_html_and_attachment(self):
        msg = EmailMessage()
        msg["From"] = "sender@example.com"
        msg["To"] = "receiver@example.com"
        msg["Subject"] = "Report"
        msg.set_content("Text body")
        msg.add_alternative("<p>HTML body</p>", subtype="html")
        msg.add_attachment(b"abc", maintype="text", subtype="plain", filename="a.txt")

        parsed = parse_email_message(msg.as_bytes())

        self.assertEqual(parsed.subject, "Report")
        self.assertIn("Text body", parsed.text_body)
        self.assertIn("HTML body", parsed.html_body)
        self.assertEqual(len(parsed.attachments), 1)
        self.assertEqual(parsed.attachments[0].filename, "a.txt")
        self.assertEqual(parsed.attachments[0].content, b"abc")

    def test_save_parsed_email_writes_html_text_and_attachments(self):
        msg = EmailMessage()
        msg["From"] = "sender@example.com"
        msg["To"] = "receiver@example.com"
        msg["Subject"] = "Report"
        msg.set_content("Text body")
        msg.add_alternative("<p>HTML body</p>", subtype="html")
        msg.add_attachment(b"abc", maintype="text", subtype="plain", filename="a.txt")
        parsed = parse_email_message(msg.as_bytes())

        with tempfile.TemporaryDirectory() as tmpdir:
            output_dir = save_parsed_email(parsed, Path(tmpdir), 1)

            self.assertTrue((output_dir / "message.html").exists())
            self.assertTrue((output_dir / "message.txt").exists())
            self.assertTrue((output_dir / "metadata.txt").exists())
            self.assertEqual((output_dir / "attachments" / "a.txt").read_bytes(), b"abc")
            self.assertIn("HTML body", (output_dir / "message.html").read_text(encoding="utf-8"))
            self.assertIn("Text body", (output_dir / "message.txt").read_text(encoding="utf-8"))

    def test_parse_graph_message_maps_fields_and_attachments(self):
        item = {
            "id": "AAMkAGIAAA=",
            "subject": "Your temporary ChatGPT verification code",
            "from": {"emailAddress": {"name": "ChatGPT", "address": "noreply@tm.openai.com"}},
            "receivedDateTime": "2026-07-26T08:54:22Z",
            "toRecipients": [{"emailAddress": {"address": "RaymondNguyen14746JU@outlook.com"}}],
            "body": {"contentType": "html", "content": "<p>Your code is 123456</p>"},
            "bodyPreview": "Your code is 123456",
            "hasAttachments": True,
        }
        attachments_raw = [
            {"name": "logo.png", "contentType": "image/png", "contentBytes": "iVBORw0KGgo="},
        ]

        parsed = parse_graph_message(item, attachments_raw)

        self.assertEqual(parsed.subject, "Your temporary ChatGPT verification code")
        self.assertEqual(parsed.from_address, "ChatGPT <noreply@tm.openai.com>")
        self.assertEqual(parsed.to_addresses, "RaymondNguyen14746JU@outlook.com")
        self.assertEqual(parsed.date, "2026-07-26T08:54:22Z")
        self.assertIn("Your code is 123456", parsed.html_body)
        self.assertEqual(parsed.attachments[0].filename, "logo.png")
        self.assertEqual(parsed.attachments[0].content[:4], b"\x89PNG")


if __name__ == "__main__":
    unittest.main()
