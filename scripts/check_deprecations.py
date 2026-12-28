"""Fail on deprecated APIs or warning suppression in repository-owned files."""

from __future__ import annotations

import re
import sys
from pathlib import Path

if __package__:
    from .repo_checks import Pattern, find_issues, tracked_files
else:
    from repo_checks import Pattern, find_issues, tracked_files

SCAN_PREFIXES = (
    ".github/workflows/",
    "custom_components/stiebel_dhe_connect/",
    "docs/",
    "scripts/",
    "tests/",
)
SCAN_FILES = {
    "CHANGELOG.md",
    "README.md",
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
    "scripts/check_deprecations.py",
    "tests/test_check_deprecations.py",
}


PATTERNS = (
    Pattern(
        re.compile(
            r"\b(?:self[.])?_attr_(?:temperature_unit|current_temperature|"
            r"target_temperature(?:_high|_low)?)(?:\b(?=[.\s,)]|$)|\s*[:=])"
        ),
        "Use native water_heater temperature attributes introduced in Home Assistant 2026.11.",
    ),
    Pattern(
        re.compile(r"\basyncio[.]iscoroutinefunction\b"),
        "Use inspect.iscoroutinefunction instead of asyncio.iscoroutinefunction.",
    ),
    Pattern(
        re.compile(r"\bdatetime[.]utcnow\s*[(]|\butcnow\s*[(]"),
        "Use timezone-aware datetime.now(UTC) instead of utcnow().",
    ),
    Pattern(
        re.compile(r"@\s*asyncio[.]coroutine\b"),
        "Use async def instead of deprecated @asyncio.coroutine.",
    ),
    Pattern(
        re.compile(r"\bwarnings[.](?:filterwarnings|simplefilter)\s*[(]"),
        "Do not suppress warnings; fix owned deprecations instead.",
    ),
    Pattern(
        re.compile(r"\bpytest[.]mark[.]filterwarnings\b"),
        "Do not mark tests with warning filters; fix owned deprecations instead.",
    ),
    Pattern(
        re.compile(r"ignore::DeprecationWarning|PYTHONWARNINGS\s*[:=].*ignore"),
        "Do not hide DeprecationWarning in test or CI configuration.",
    ),
    Pattern(
        re.compile(r"--disable-warnings\b"),
        "Do not hide pytest warnings in CI or validation commands.",
    ),
    Pattern(
        re.compile(r"\basync_forward_entry_setup\s*[(]"),
        "Use async_forward_entry_setups() instead of async_forward_entry_setup().",
    ),
    Pattern(
        re.compile(r"\basync_forward_entry_unload\s*[(]"),
        "Use async_unload_platforms() instead of async_forward_entry_unload().",
    ),
    Pattern(
        re.compile(r"\basync_update_reload_and_abort\s*[(]"),
        "Use async_update_entry/update listeners or async_update_and_abort instead of async_update_reload_and_abort().",
    ),
    Pattern(
        re.compile(r"\bnative_unit_of_measurement\s*=\s*PERCENTAGE\b"),
        "Use the literal '%' unit instead of deprecated PERCENTAGE for native unit of measurement.",
    ),
)


def find_deprecation_issues(paths: list[Path]) -> list[str]:
    return find_issues(paths, PATTERNS)


def main() -> int:
    paths = tracked_files(SCAN_PREFIXES, SCAN_FILES, EXCLUDED_FILES, TEXT_SUFFIXES)
    issues = find_deprecation_issues(paths)
    if issues:
        for issue in issues:
            print(f"ERROR: {issue}", file=sys.stderr)
        return 1
    print("deprecation guard ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
