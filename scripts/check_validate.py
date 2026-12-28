"""Shared validation commands for local runs and independent CI jobs."""

from __future__ import annotations

import argparse
import subprocess
import sys
from collections.abc import Iterator


def validation_commands(mode: str = "all") -> Iterator[list[str]]:
    if mode in {"static", "all"}:
        for name in ("integration", "translation_keys", "deprecations", "privacy_markers", "legal_audit"):
            yield [sys.executable, f"scripts/check_{name}.py"]
        yield [sys.executable, "-m", "ruff", "check", "custom_components/stiebel_dhe_connect", "tests", "scripts"]
    if mode != "static":
        yield [sys.executable, "scripts/check_coverage.py"]
    if mode in {"all", "latest"}:
        yield [sys.executable, "scripts/check_typing.py"]


def run_validation(mode: str = "all") -> int:
    for command in validation_commands(mode):
        print("Running", *command, flush=True)
        if code := subprocess.run(command, check=False).returncode:
            return code
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("static", "minimum", "latest", "all"), default="all", nargs="?")
    raise SystemExit(run_validation(parser.parse_args().mode))
