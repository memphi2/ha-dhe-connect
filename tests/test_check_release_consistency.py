"""Tests for the standalone release metadata check."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts import check_release_consistency as check


@pytest.mark.parametrize(
    ("version", "heading", "body", "error"),
    [
        ("2.0.1", "2.0.1", "Stable release.", None),
        ("2.0.1", "2.0.1", "Beta candidate.", "prerelease term"),
        ("2.0.1-beta", "2.0.1-beta", "Beta candidate.", None),
        ("2.0.1", "2.0.10", "Stable release.", "missing section"),
        ("invalid", "invalid", "Stable release.", "semver"),
    ],
)
def test_release_metadata(tmp_path: Path, monkeypatch, capsys, version, heading, body, error):
    for name, content in (
        ("MANIFEST", json.dumps({"version": version})),
        ("README", f"Current version: `{version}`"),
        ("CHANGELOG", f"## v{heading}\n\n{body}\n"),
    ):
        path = tmp_path / name
        path.write_text(content, encoding="utf-8")
        monkeypatch.setattr(check, name, path)

    if error is None:
        check.main()
    else:
        with pytest.raises(SystemExit):
            check.main()
        assert error in capsys.readouterr().err
