"""Tests for the repository privacy-marker guard."""

from __future__ import annotations

import subprocess
import tempfile
import unittest
from contextlib import chdir
from pathlib import Path

from scripts import check_privacy_markers


class TestCheckPrivacyMarkers(unittest.TestCase):
    """Validate privacy-marker guard behavior on synthetic files."""

    def test_deleted_files_and_annotated_tags_remain_in_scope(self) -> None:
        address = "private" + "@" + "example.invalid"
        for kind in ("blob", "tree", "commit", "tag"):
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as tmp, chdir(tmp):
                def git(*args):
                    subprocess.run(["git", *args], check=True, capture_output=True)

                git("init")
                git("config", "user.name", "Fixture")
                git("config", "user.email", "")
                git("config", "commit.gpgsign", "false")
                git("commit", "--allow-empty", "-m", "clean")
                self.assertFalse(check_privacy_markers.history_has_private_address())
                path = Path(address if kind == "tree" else "data")
                path.write_text(address if kind == "blob" else "clean", encoding="utf-8")
                git("add", ".")
                git("commit", "-m", address if kind == "commit" else "fixture")
                git("rm", str(path))
                git("commit", "-m", "remove")
                if kind == "tag":
                    git("tag", "-a", "fixture", "-m", address)
                self.assertTrue(check_privacy_markers.history_has_private_address())

    def test_provider_aliases_do_not_exempt_other_domains(self) -> None:
        alias = b"bot" + b"@" + b"users.noreply.github.com"
        self.assertFalse(check_privacy_markers.contains_private_address(alias))
        self.assertTrue(check_privacy_markers.contains_private_address(alias + b".invalid"))

    def test_accepts_clean_content(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "clean.md"
            path.write_text(
                "Use docs examples with TEST-NET addresses like 192.0.2.10.\n",
                encoding="utf-8",
            )
            self.assertEqual(check_privacy_markers.find_privacy_issues([path]), [])

    def test_rejects_non_placeholder_username(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "username.md"
            key = "HA_TEST_USERNAME"
            value = "-".join(("real", "user"))  # noqa: FLY002
            path.write_text(f"{key}={value}\n", encoding="utf-8")
            issues = check_privacy_markers.find_privacy_issues([path])
            self.assertEqual(len(issues), 1)
            self.assertIn("HA_TEST_USERNAME", issues[0])

    def test_accepts_quoted_placeholder_credentials(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "placeholders.md"
            path.write_text(
                (
                    "HA_TEST_USERNAME=\"your-ha-user\"\n"
                    "HA_TEST_PASSWORD='your-ha-password'\n"
                ),
                encoding="utf-8",
            )
            issues = check_privacy_markers.find_privacy_issues([path])
            self.assertEqual(issues, [])

    def test_rejects_private_ip_test_url(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "ip.md"
            key = "HA_TEST_URL"
            host = ".".join(("10", "23", "45", "67"))  # noqa: FLY002
            path.write_text(f"{key}=http://{host}:8123\n", encoding="utf-8")
            issues = check_privacy_markers.find_privacy_issues([path])
            self.assertEqual(len(issues), 1)
            self.assertIn("private-IP HA_TEST_URL", issues[0])

    def test_rejects_private_ip_test_url_when_quoted(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "ip-quoted.md"
            path.write_text(
                'HA_TEST_URL="http://192.168.1.42:8123"\n',
                encoding="utf-8",
            )
            issues = check_privacy_markers.find_privacy_issues([path])
            self.assertEqual(len(issues), 1)
            self.assertIn("private-IP HA_TEST_URL", issues[0])

    def test_rejects_jwt_like_token(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "token.md"
            token = ".".join(
                (
                    "eyJ" + "hbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9",
                    "eyJpc3MiOiIxMjM0NTY3ODkwIiwiaWF0IjoxNzAwMDAwMDAwfQ",
                    "A1234567890BCDEFGHIJKLMNOPQRSTUVWX",
                )
            )
            path.write_text(
                f"{token}\n",
                encoding="utf-8",
            )
            issues = check_privacy_markers.find_privacy_issues([path])
            self.assertEqual(len(issues), 1)
            self.assertIn("JWT-like token", issues[0])


if __name__ == "__main__":
    unittest.main()
