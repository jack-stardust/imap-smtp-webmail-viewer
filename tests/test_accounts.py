import tempfile
import unittest
from pathlib import Path

from mailtool.accounts import AccountConfig, load_accounts, parse_account_line


class AccountParserTests(unittest.TestCase):
    def test_parse_oauth2_line(self):
        account = parse_account_line("user@example.com----x----client-id----refresh-token")
        self.assertEqual(account.email_address, "user@example.com")
        self.assertEqual(account.auth_mode, "oauth2")
        self.assertEqual(account.client_id, "client-id")
        self.assertEqual(account.refresh_token, "refresh-token")
        self.assertEqual(account.imap_host, "outlook.office365.com")
        self.assertEqual(account.smtp_host, "smtp.office365.com")

    def test_parse_password_line(self):
        account = parse_account_line("user@example.com----x----password")
        self.assertEqual(account.auth_mode, "password")
        self.assertEqual(account.password, "password")

    def test_parse_bat_oauth2_line_with_password(self):
        account = parse_account_line("user@example.com----password----client-id----refresh-token")
        self.assertEqual(account.email_address, "user@example.com")
        self.assertEqual(account.auth_mode, "oauth2")
        self.assertEqual(account.password, "password")
        self.assertEqual(account.client_id, "client-id")
        self.assertEqual(account.refresh_token, "refresh-token")

    def test_parse_bat_password_line(self):
        account = parse_account_line("user@example.com----password")
        self.assertEqual(account.auth_mode, "password")
        self.assertEqual(account.password, "password")

    def test_parse_swapped_token_client_id_order(self):
        # test_2.txt style: email----x----refresh_token----client_id
        account = parse_account_line(
            "RaymondNguyen14746JU@outlook.com----x----"
            "M.C525_BL2.0.U.MsaArtifacts.fake-token$----"
            "9e5f94bc-e8a4-4e73-b8be-63364c29d753"
        )
        self.assertEqual(account.email_address, "RaymondNguyen14746JU@outlook.com")
        self.assertEqual(account.auth_mode, "oauth2")
        self.assertEqual(account.client_id, "9e5f94bc-e8a4-4e73-b8be-63364c29d753")
        self.assertEqual(account.refresh_token, "M.C525_BL2.0.U.MsaArtifacts.fake-token$")
        self.assertEqual(account.access_mode, "auto")

    def test_parse_bat_swapped_token_client_id_order(self):
        # 4-part without x delimiter, token before client_id
        account = parse_account_line(
            "RaymondNguyen14746JU@outlook.com----password----"
            "M.C525_BL2.0.U.MsaArtifacts.fake-token$----"
            "9e5f94bc-e8a4-4e73-b8be-63364c29d753"
        )
        self.assertEqual(account.client_id, "9e5f94bc-e8a4-4e73-b8be-63364c29d753")
        self.assertEqual(account.refresh_token, "M.C525_BL2.0.U.MsaArtifacts.fake-token$")
        self.assertEqual(account.password, "password")

    def test_load_accounts_from_file(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "accounts.txt"
            path.write_text("user@example.com----x----client-id----refresh-token\n", encoding="utf-8")

            accounts = load_accounts(path)

        self.assertEqual(len(accounts), 1)
        self.assertIsInstance(accounts[0], AccountConfig)
        self.assertIn("@", accounts[0].email_address)
        self.assertNotIn(accounts[0].secret_preview(), repr(accounts[0]))


if __name__ == "__main__":
    unittest.main()
