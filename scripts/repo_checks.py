"""Shared file selection and pattern matching for repository checks."""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def changelog_section_body(changelog: str, version: str) -> str | None:
    """Return section body for a top-level changelog version heading."""
    match = re.search(
        rf"^##[ \t]+v{re.escape(version)}(?:[ \t]+.*)?$",
        changelog,
        re.MULTILINE,
    )
    if match is None:
        return None
    next_heading = re.search(r"^##\s+", changelog[match.end() :], re.MULTILINE)
    if next_heading is None:
        return changelog[match.end() :]
    return changelog[match.end() : match.end() + next_heading.start()]


@dataclass(frozen=True)
class Pattern:
    regex: re.Pattern[str]
    message: str


def tracked_files(
    prefixes: tuple[str, ...], files: set[str], excluded: set[str], suffixes: set[str]
) -> list[Path]:
    result = subprocess.run(
        ["git", "ls-files", "-z"], cwd=ROOT, check=True, capture_output=True, text=True
    )
    return [
        ROOT / name
        for name in result.stdout.split("\0")
        if name not in excluded
        and (name in files or name.startswith(prefixes))
        and Path(name).suffix in suffixes
    ]


def find_issues(paths: list[Path], patterns: tuple[Pattern, ...]) -> list[str]:
    issues = []
    for path in paths:
        text = path.read_text(encoding="utf-8")
        relative = path.relative_to(ROOT) if path.is_relative_to(ROOT) else path
        for pattern in patterns:
            for match in pattern.regex.finditer(text):
                line = text.count("\n", 0, match.start()) + 1
                issues.append(f"{relative}:{line}: {pattern.message}")
    return issues
