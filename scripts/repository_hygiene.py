"""Shared release, source tree and history checks. No GitHub writes."""

from __future__ import annotations

import re
import subprocess
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path

if __package__:
    from .ha_test_redaction import redact_sensitive_text
else:
    from ha_test_redaction import redact_sensitive_text

SECRET_PATTERNS = (
    (
        "private key",
        re.compile(rb"-----BEGIN (?:RSA |OPENSSH |EC |DSA )?PRIVATE KEY-----"),
    ),
    ("github token", re.compile(rb"\bgh[opsu]_[A-Za-z0-9_]{36,}\b")),
    (
        "literal HA test password",
        re.compile(rb"HA_TEST_PASSWORD\s*=\s*['\"][^'\"\r\n]{8,}['\"]"),
    ),
    (
        "JSON access token",
        re.compile(
            rb'"(?:access_token|refresh_token)"\s*:\s*"'
            rb'[A-Za-z0-9._~+/=-]{20,}"'
        ),
    ),
)
SECRET_PATH_MARKERS = (
    "/.storage/",
    ".storage/",
    ".tmp_pairing_token",
    "stiebel_dhe_connect_token",
)
SECRET_SCAN_EXCLUDED_FILES = {
    # Synthetic fixtures that intentionally contain secret-like literals
    # to verify guard behavior.
    "tests/test_check_privacy_markers.py",
}
GENERATED_ARTIFACT_PATH_PATTERNS = (
    re.compile(r"(^|/)__pycache__/"),
    re.compile(r"\.py[co]$"),
    re.compile(r"(^|/)\.coverage$"),
    re.compile(r"(^|/)coverage\.xml$"),
    re.compile(r"(^|/)htmlcov(?:/|$)"),
    re.compile(r"(^|/)\.(?:mypy|pytest|ruff)_cache(?:/|$)"),
)
VENDOR_WEB_ASSET_PATH_PATTERNS = (
    re.compile(r"(^|/)dhe-js-check(?:/|$)", re.IGNORECASE),
    re.compile(r"(^|/)ste-dhe-[^/]*\.(?:js|css|map|html)$", re.IGNORECASE),
    re.compile(r"(^|/)assets/ste-dhe-[^/]*\.(?:js|css|map|html)$", re.IGNORECASE),
)
PROPRIETARY_VENDOR_CONTENT_PATTERNS = (
    (
        "proprietary DHE license header",
        re.compile(
            rb"ste-dhe\s*-\s*v[0-9].{0,80}"
            + b"Licensed "
            + b"proprietary",
            re.IGNORECASE | re.DOTALL,
        ),
    ),
    (
        "proprietary license marker",
        re.compile(b"Licensed " + b"proprietary", re.IGNORECASE),
    ),
    (
        "vendor copyright ownership text",
        re.compile(b"This software " + b"is copyrighted", re.IGNORECASE),
    ),
    (
        "vendor legal entity copyright block",
        re.compile(
            bytes.fromhex("5354494542454c20454c54524f4e")
            + rb"\s+GmbH\s*&\s*Co\.?\s*KG",
            re.IGNORECASE,
        ),
    ),
    (
        "vendor redistribution prohibition",
        re.compile(
            b"unauthorized use, "
            + b"duplication, transmission, distribution",
            re.IGNORECASE,
        ),
    ),
    (
        "copied DHE web-template marker",
        re.compile(
            b"temperature/tpl/" + b"display" + rb"\.tpl\.html|display" + b"Wrench",
            re.IGNORECASE,
        ),
    ),
)
HISTORY_SENSITIVE_REGEXES_GIT = (
    (
        r"(10\.[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}"
        r"|192\.168\.[0-9]{1,3}\.[0-9]{1,3}"
        r"|172\.((1[6-9])|(2[0-9])|(3[0-1]))\.[0-9]{1,3}\.[0-9]{1,3})"
    ),
    r"--username[[:space:]]+[A-Za-z0-9._][A-Za-z0-9._]*",
)
HISTORY_SENSITIVE_REGEXES_PYTHON = (
    (
        r"\b(?:10\.[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}"
        r"|192\.168\.[0-9]{1,3}\.[0-9]{1,3}"
        r"|172\.(?:1[6-9]|2[0-9]|3[0-1])\.[0-9]{1,3}\.[0-9]{1,3})\b"
    ),
    r"--username\s+[A-Za-z0-9._][A-Za-z0-9._]*",
)
SAFE_HISTORY_MARKER_SNIPPETS = (
    "`192.168.1.0`",
    "`192.168.1.0/24`",
)
PROPRIETARY_HISTORY_MARKERS = (
    "Licensed " + "proprietary",
    "This software " + "is copyrighted",
    "unauthorized use, " + "duplication, transmission, distribution",
    "STIEBEL " + "ELTRON GmbH & Co. KG",
    "ste-" + "dhe - v1.9.00",
)
HISTORY_HYGIENE_PATHS = (
    "CHANGELOG.md",
    "README.md",
    "docs",
)
HISTORY_GREP_REVISION_CHUNK_SIZE = 200


@dataclass(frozen=True)
class CommandResult:
    """Captured command result."""

    args: tuple[str, ...]
    returncode: int
    stdout: str
    stderr: str


@dataclass(frozen=True)
class CheckResult:
    """One release check result."""

    ok: bool
    message: str


Runner = Callable[[Sequence[str]], CommandResult]


def run_command(args: Sequence[str]) -> CommandResult:
    """Run a command in the repository root."""
    try:
        completed = subprocess.run(
            list(args),
            cwd=Path(__file__).resolve().parents[1],
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError as err:
        return CommandResult(
            args=tuple(args),
            returncode=127,
            stdout="",
            stderr=str(err),
        )
    return CommandResult(
        args=tuple(args),
        returncode=completed.returncode,
        stdout=completed.stdout,
        stderr=completed.stderr,
    )


def _command_failed_message(result: CommandResult) -> str:
    command = redact_sensitive_text(" ".join(result.args))
    detail = redact_sensitive_text((result.stderr or result.stdout or "").strip())
    if len(detail) > 1000:
        detail = detail[-1000:]
    return f"{command} failed with exit code {result.returncode}: {detail}"


def scan_tracked_files_for_secrets(root: Path, runner: Runner) -> CheckResult:
    """Scan tracked repository files for obvious committed secret artifacts."""
    result = runner(["git", "ls-files", "-z", "--cached"])
    if result.returncode != 0:
        return CheckResult(False, _command_failed_message(result))

    failures: list[str] = []
    for relative in (item for item in result.stdout.split("\0") if item):
        normalized = relative.replace("\\", "/")
        if normalized in SECRET_SCAN_EXCLUDED_FILES:
            continue
        if any(marker in normalized for marker in SECRET_PATH_MARKERS):
            failures.append(f"tracked secret-like path: {relative}")
            continue
        if any(pattern.search(normalized) for pattern in GENERATED_ARTIFACT_PATH_PATTERNS):
            failures.append(f"tracked generated artifact path: {relative}")
            continue
        if any(pattern.search(normalized) for pattern in VENDOR_WEB_ASSET_PATH_PATTERNS):
            failures.append(f"tracked vendor web asset path: {relative}")
            continue
        path = root / relative
        try:
            data = path.read_bytes()
        except OSError as err:
            failures.append(f"could not read tracked file {relative}: {err}")
            continue
        if b"\0" in data[:4096]:
            continue
        for label, pattern in SECRET_PATTERNS:
            if pattern.search(data):
                failures.append(f"{relative}: possible {label}")
                break
        for label, pattern in PROPRIETARY_VENDOR_CONTENT_PATTERNS:
            if pattern.search(data):
                failures.append(f"{relative}: possible {label}")
                break

    if failures:
        return CheckResult(False, "secret scan failed:\n" + "\n".join(failures))
    return CheckResult(True, "tracked-file secret/legal scan passed")


def scan_git_history_for_sensitive_literals(runner: Runner) -> CheckResult:
    """Scan git history for non-anonymized local and proprietary markers."""
    rev_list = runner(["git", "rev-list", "--all"])
    if rev_list.returncode != 0:
        return CheckResult(False, _command_failed_message(rev_list))
    commits = [line.strip() for line in rev_list.stdout.splitlines() if line.strip()]
    if not commits:
        return CheckResult(True, "git history sensitive-marker scan passed (no commits)")

    marker_expr = "|".join(
        (
            *HISTORY_SENSITIVE_REGEXES_GIT,
            *(re.escape(marker) for marker in PROPRIETARY_HISTORY_MARKERS),
        )
    )
    marker_pattern = re.compile(
        "|".join(
            (
                *HISTORY_SENSITIVE_REGEXES_PYTHON,
                *(re.escape(marker) for marker in PROPRIETARY_HISTORY_MARKERS),
            )
        ),
        re.IGNORECASE,
    )
    hits: list[str] = []
    for commit_chunk in _iter_chunks(commits, HISTORY_GREP_REVISION_CHUNK_SIZE):
        grep_result = runner(
            [
                "git",
                "grep",
                "-nE",
                marker_expr,
                *commit_chunk,
                "--",
                *HISTORY_HYGIENE_PATHS,
            ]
        )
        if grep_result.returncode == 1:
            continue
        if grep_result.returncode != 0:
            return CheckResult(False, _command_failed_message(grep_result))
        for line in grep_result.stdout.splitlines():
            if not line.strip():
                continue
            _, matched_text = _split_git_grep_history_line(line)
            if matched_text is None:
                hits.append(line)
                continue
            if not _has_non_safe_history_match(matched_text, marker_pattern):
                continue
            hits.append(line)

    if not hits:
        return CheckResult(True, "git history sensitive-marker scan passed")
    preview = "\n".join(hits[:10])
    remaining = len(hits) - 10
    if remaining > 0:
        preview = f"{preview}\n... ({remaining} more)"
    return CheckResult(
        False,
        "git history contains non-anonymized or proprietary markers:\n" + preview,
    )


def _split_git_grep_history_line(line: str) -> tuple[str, str | None]:
    """Split `git grep` output into a stable prefix and matched content."""
    parts = line.split(":", 3)
    if len(parts) != 4:
        return line, None
    return ":".join(parts[:3]), parts[3]


def _has_non_safe_history_match(text: str, marker_pattern: re.Pattern[str]) -> bool:
    """Return true when the line has at least one non-whitelisted sensitive marker."""
    safe_ranges = _safe_history_snippet_ranges(text)
    for match in marker_pattern.finditer(text):
        if _is_history_match_within_ranges(match.span(), safe_ranges):
            continue
        return True
    return False


def _safe_history_snippet_ranges(text: str) -> list[tuple[int, int]]:
    """Return index ranges for whitelisted documentation snippets on one line."""
    ranges: list[tuple[int, int]] = []
    for snippet in SAFE_HISTORY_MARKER_SNIPPETS:
        start = 0
        while True:
            index = text.find(snippet, start)
            if index < 0:
                break
            ranges.append((index, index + len(snippet)))
            start = index + len(snippet)
    return ranges


def _is_history_match_within_ranges(
    span: tuple[int, int], safe_ranges: Sequence[tuple[int, int]]
) -> bool:
    """Return true when a marker match is fully inside a safe snippet range."""
    start, end = span
    return any(start >= safe_start and end <= safe_end for safe_start, safe_end in safe_ranges)


def _iter_chunks(items: Sequence[str], chunk_size: int) -> Iterator[tuple[str, ...]]:
    """Yield chunked tuples from one sequence."""
    if chunk_size <= 0:
        raise ValueError("chunk_size must be positive")
    for start in range(0, len(items), chunk_size):
        yield tuple(items[start : start + chunk_size])
