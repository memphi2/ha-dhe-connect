"""Release metadata consistency checks."""

from __future__ import annotations

import re
import sys
from pathlib import Path

if __package__:
    from .repo_checks import changelog_section_body
else:
    from repo_checks import changelog_section_body

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "custom_components" / "stiebel_dhe_connect" / "manifest.json"
README = ROOT / "README.md"
CHANGELOG = ROOT / "CHANGELOG.md"
SEMVER_RE = re.compile(r"^\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?$")
STABLE_CHANGELOG_DISALLOWED_TERMS = (
    "beta",
    "pre-release",
    "prerelease",
    "release candidate",
    "rc ",
)


def _fail(message: str) -> None:
    print(f"ERROR: {message}", file=sys.stderr)
    raise SystemExit(1)


def _load_manifest_version() -> str:
    import json

    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    return str(manifest.get("version", "")).strip()


def check_release_metadata(version: str, readme: str, changelog: str) -> None:
    """Validate metadata for the standalone and repository checks."""
    if not SEMVER_RE.fullmatch(version):
        _fail(f"manifest version is not semver-like: {version!r}")

    if f"Current version: `{version}`" not in readme:
        _fail("README current version does not match manifest version")

    heading = f"## v{version}"
    section = changelog_section_body(changelog, version)
    if section is None:
        _fail(f"CHANGELOG is missing section for {heading}")

    if "-" not in version:
        lower_section = section.lower()
        for term in STABLE_CHANGELOG_DISALLOWED_TERMS:
            if term in lower_section:
                _fail(
                    "stable CHANGELOG section contains prerelease term "
                    f"{term!r} in {heading}"
                )


def main() -> None:
    check_release_metadata(
        _load_manifest_version(),
        README.read_text(encoding="utf-8"),
        CHANGELOG.read_text(encoding="utf-8"),
    )
    print("release consistency ok")


if __name__ == "__main__":
    main()
