"""Fail when sensitive runtime credentials or private lab targets are committed."""

from __future__ import annotations

import hashlib
import re
import subprocess
import sys
from pathlib import Path

if __package__:
    from .repo_checks import Pattern, find_issues, tracked_files
else:
    from repo_checks import Pattern, find_issues, tracked_files

SCAN_PREFIXES = (
    ".github/workflows/",
    ".github/release-notes/",
    "custom_components/stiebel_dhe_connect/",
    "docs/",
    "scripts/",
)
SCAN_FILES = {
    "CHANGELOG.md",
    "README.md",
    "SECURITY.md",
    "PRIVACY.md",
    "hacs.json",
    "pyproject.toml",
}
TEXT_SUFFIXES = {
    ".json",
    ".md",
    ".py",
    ".toml",
    ".yaml",
    ".yml",
}
EXCLUDED_FILES = {
    "scripts/check_privacy_markers.py",
    "tests/test_check_privacy_markers.py",
}


PRIVACY_PATTERNS = (
    Pattern(
        re.compile(
            r"\bHA_TEST_USERNAME\s*=\s*"
            r"(?!['\"]?your-ha-user['\"]?(?:\s|#|$))[^\s#]+"
        ),
        "Remove non-placeholder HA_TEST_USERNAME from tracked files.",
    ),
    Pattern(
        re.compile(
            r"\bHA_TEST_PASSWORD\s*=\s*"
            r"(?!['\"]?your-ha-password['\"]?(?:\s|#|$))[^\s#]+"
        ),
        "Remove non-placeholder HA_TEST_PASSWORD from tracked files.",
    ),
    Pattern(
        re.compile(
            r"\bHA_TEST_URL\s*=\s*https?://"
            r"(?:10[.]\d{1,3}[.]\d{1,3}[.]\d{1,3}"
            r"|172[.](?:1[6-9]|2\d|3[01])[.]\d{1,3}[.]\d{1,3}"
            r"|192[.]168[.]\d{1,3}[.]\d{1,3})"
            r"(?::\d+)?\b"
        ),
        "Remove private-IP HA_TEST_URL from tracked files.",
    ),
    Pattern(
        re.compile(
            r"\bHA_TEST_URL\s*=\s*['\"]https?://"
            r"(?:10[.]\d{1,3}[.]\d{1,3}[.]\d{1,3}"
            r"|172[.](?:1[6-9]|2\d|3[01])[.]\d{1,3}[.]\d{1,3}"
            r"|192[.]168[.]\d{1,3}[.]\d{1,3})"
            r"(?::\d+)?['\"](?:\s|#|$)"
        ),
        "Remove private-IP HA_TEST_URL from tracked files.",
    ),
    Pattern(
        re.compile(
            r"\beyJ[A-Za-z0-9_-]{8,}[.][A-Za-z0-9_-]{8,}[.][A-Za-z0-9_-]{8,}\b"
        ),
        "Remove JWT-like token value; keep secrets in env vars only.",
    ),
)


def find_privacy_issues(paths: list[Path]) -> list[str]:
    return find_issues(paths, PRIVACY_PATTERNS)


_ADDRESS = re.compile(rb"[\w.+%!\[\]-]+@[\w.-]+\.[a-zA-Z]{2,}")
_SERVICE_ADDRESSES = {
    b"noreply" + b"@github.com",
    b"support" + b"@github.com",
    b"noreply" + b"@anthropic.com",
}


def contains_private_address(data: bytes) -> bool:
    """Reject personal addresses without echoing any matched content."""
    return any(
        address != b"icon@2x.png" and address not in _SERVICE_ADDRESSES and not address.endswith(b"@users.noreply.github.com")
        for address in _ADDRESS.findall(data.lower())
    )


# Exact synthetic URL and address fixtures, not a blanket domain exemption.
_FIXTURES = {
    "12428914246ff32c", "852e7b941ea20521", "c3df82bf8d406f1c",
    "7de9d906c2911b55", "e79a84ee524eb303", "219cf7b56ee3ea82",
}


def _private_object(kind: bytes, data: bytes) -> bool:
    if kind != b"blob":
        return contains_private_address(data)
    return any(
        contains_private_address(value)
        and hashlib.sha256(value.lower()).hexdigest()[:16] not in _FIXTURES
        for value in _ADDRESS.findall(data)
    )


def history_has_private_address() -> bool:
    """Read each reachable object once, including deleted blobs and tree names."""
    git = ["git", "--no-replace-objects"]
    if subprocess.check_output([*git, "rev-parse", "--is-shallow-repository"]).strip() != b"false":
        raise RuntimeError("privacy audit requires a full clone")
    refs = subprocess.check_output([*git, "for-each-ref", "--format=%(refname)"])
    if contains_private_address(refs):
        return True
    objects = subprocess.check_output([*git, "rev-list", "--objects", "--no-object-names", "--all", "HEAD"])
    with subprocess.Popen([*git, "cat-file", "--batch"], stdin=subprocess.PIPE, stdout=subprocess.PIPE) as proc:
        assert proc.stdin and proc.stdout
        for oid in objects.splitlines():
            proc.stdin.write(oid + b"\n")
            proc.stdin.flush()
            _, kind, size = proc.stdout.readline().split()
            if int(size) > 25 * 1024**2:
                raise RuntimeError("oversized Git object")
            data = proc.stdout.read(int(size))
            if proc.stdout.read(1) != b"\n":
                raise RuntimeError("incomplete Git object")
            if _private_object(kind, data):
                return True
        proc.stdin.close()
        if proc.wait():
            raise RuntimeError("incomplete Git history")
    return False


def main() -> int:
    paths = tracked_files(SCAN_PREFIXES, SCAN_FILES, EXCLUDED_FILES, TEXT_SUFFIXES)
    issues = find_privacy_issues(paths)
    if history_has_private_address():
        issues.append("Git history contains an unapproved email address")
    if issues:
        for issue in issues:
            print(f"ERROR: {issue}", file=sys.stderr)
        return 1
    print("privacy marker guard ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
