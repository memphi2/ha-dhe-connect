"""Release readiness checks for the DHE Connect repository."""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections.abc import Sequence
from pathlib import Path

try:
    from scripts.check_validate import run_validation, validation_commands
    from scripts.ha_baseline import (
        API_URL,
        fetch_json,
        installed_baseline_errors,
        read_baseline,
        resolve_core_commit,
    )
    from scripts.ha_test_redaction import redact_sensitive_text
    from scripts.repository_hygiene import (
        CheckResult,
        CommandResult,
        Runner,
        _command_failed_message,
        run_command,
        scan_git_history_for_sensitive_literals,
        scan_tracked_files_for_secrets,
    )
except ModuleNotFoundError:
    from check_validate import run_validation, validation_commands
    from ha_baseline import (
        API_URL,
        fetch_json,
        installed_baseline_errors,
        read_baseline,
        resolve_core_commit,
    )
    from ha_test_redaction import redact_sensitive_text
    from repository_hygiene import (
        CheckResult,
        CommandResult,
        Runner,
        _command_failed_message,
        run_command,
        scan_git_history_for_sensitive_literals,
        scan_tracked_files_for_secrets,
    )


ROOT = Path(__file__).resolve().parents[1]
INTEGRATION = ROOT / "custom_components" / "stiebel_dhe_connect"
MANIFEST = INTEGRATION / "manifest.json"
README = ROOT / "README.md"
CHANGELOG = ROOT / "CHANGELOG.md"

SEMVER_RE = re.compile(
    r"^\d+\.\d+\.\d+(?:(?:[abrc]\d+)|(?:-[0-9A-Za-z][0-9A-Za-z.-]*))?$"
)
TAG_PREFIX = "v"
CHANGELOG_HEADING_RE = re.compile(r"^##\s+", re.MULTILINE)
def load_manifest_version(root: Path) -> str:
    """Return the manifest version."""
    manifest = json.loads((root / MANIFEST.relative_to(ROOT)).read_text(encoding="utf-8"))
    return str(manifest.get("version", "")).strip()


def check_stable_homeassistant_baseline(root: Path) -> CheckResult:
    """Reject publishing a stable integration validated only against an HA preview."""
    try:
        baseline = read_baseline(root / "requirements-ha.txt")
        if baseline.version.is_prerelease or baseline.version.is_devrelease:
            return CheckResult(False, "stable release requires stable HA pins in requirements-ha.txt")
        errors = installed_baseline_errors(baseline)
        if errors:
            return CheckResult(False, "; ".join(errors))
        if resolve_core_commit(baseline.version) != baseline.commit:
            return CheckResult(False, "HA test-helper commit does not match the stable release tag")
        release = fetch_json(f"{API_URL}/releases/tags/{baseline.version}")
        if (
            not isinstance(release, dict)
            or release.get("tag_name") != str(baseline.version)
            or release.get("draft") is not False
            or release.get("prerelease") is not False
            or not isinstance(release.get("published_at"), str)
            or not release["published_at"].strip()
        ):
            return CheckResult(False, "HA baseline is not a published stable GitHub release")
        return CheckResult(True, f"stable HA validation baseline verified: {baseline.version}")
    except (OSError, ValueError, KeyError, TypeError) as error:
        return CheckResult(False, f"cannot verify HA baseline ({type(error).__name__})")


def check_version_files(
    root: Path,
    version: str,
    *,
    require_empty_unreleased: bool = True,
) -> list[CheckResult]:
    """Check manifest, README and changelog release version consistency."""
    results: list[CheckResult] = []
    manifest_version = load_manifest_version(root)
    if not SEMVER_RE.fullmatch(version):
        results.append(CheckResult(False, f"manifest version is not semver-like: {version!r}"))
        return results
    results.append(
        CheckResult(
            manifest_version == version,
            f"manifest version matches {version}",
        )
    )

    readme = (root / README.relative_to(ROOT)).read_text(encoding="utf-8")
    changelog = (root / CHANGELOG.relative_to(ROOT)).read_text(encoding="utf-8")

    results.append(
        CheckResult(
            f"Current version: `{version}`" in readme,
            f"README current version matches {version}",
        )
    )
    heading = f"## {TAG_PREFIX}{version}"
    heading_re = re.compile(rf"^{re.escape(heading)}(?:\s|$)", re.MULTILINE)
    results.append(
        CheckResult(
            bool(heading_re.search(changelog)),
            f"CHANGELOG contains {heading}",
        )
    )
    if require_empty_unreleased:
        results.append(
            CheckResult(
                _changelog_unreleased_is_empty(changelog),
                "CHANGELOG Unreleased section has no pending release entries",
            )
        )
    quality_scale = root / "custom_components" / "stiebel_dhe_connect" / "quality_scale.yaml"
    results.append(
        CheckResult(
            quality_scale.exists(),
            "integration quality_scale.yaml is present",
        )
    )
    return results


def _changelog_unreleased_is_empty(changelog: str) -> bool:
    """Return whether the Unreleased section is ready for a published release."""
    section = _changelog_section(changelog, "## Unreleased")
    if section is None:
        return False
    lines = [line.strip() for line in section.splitlines() if line.strip()]
    return not lines or lines == ["- No changes yet."]


def _changelog_section(changelog: str, heading: str) -> str | None:
    """Return the body for a top-level changelog section."""
    heading_match = re.search(rf"^{re.escape(heading)}\s*$", changelog, re.MULTILINE)
    if heading_match is None:
        return None
    next_heading = CHANGELOG_HEADING_RE.search(changelog, heading_match.end())
    end = next_heading.start() if next_heading is not None else len(changelog)
    return changelog[heading_match.end() : end]


def check_clean_tree(runner: Runner) -> CheckResult:
    """Check that the git worktree is clean."""
    result = runner(["git", "status", "--porcelain", "-uall"])
    if result.returncode != 0:
        return CheckResult(False, _command_failed_message(result))
    if result.stdout.strip():
        return CheckResult(False, f"git worktree is dirty:\n{result.stdout.rstrip()}")
    return CheckResult(True, "git worktree is clean")


def check_diff_whitespace(runner: Runner) -> CheckResult:
    """Run git whitespace checks against the current commit."""
    result = runner(
        ["git", "diff-tree", "--check", "--no-commit-id", "--root", "-r", "-m", "HEAD"]
    )
    if result.returncode != 0:
        return CheckResult(False, _command_failed_message(result))
    return CheckResult(True, "git diff-tree --check HEAD passed")


def check_tag(version: str, expectation: str, runner: Runner) -> CheckResult:
    """Check whether the release tag exists or is still absent."""
    tag = f"{TAG_PREFIX}{version}"
    if expectation == "skip":
        return CheckResult(True, f"tag check skipped for {tag}")
    result = runner(["git", "rev-parse", "-q", "--verify", f"refs/tags/{tag}"])
    exists = result.returncode == 0
    expected = expectation == "present"
    return CheckResult(
        exists == expected,
        f"git tag {tag} is {'present' if exists else 'absent'}",
    )


def check_head_matches_tag(version: str, runner: Runner) -> CheckResult:
    """Check that the current commit is exactly the release tag commit."""
    tag = f"{TAG_PREFIX}{version}"
    head = runner(["git", "rev-parse", "HEAD"])
    if head.returncode != 0:
        return CheckResult(False, _command_failed_message(head))
    tag_commit = runner(
        ["git", "rev-parse", "-q", "--verify", f"refs/tags/{tag}^{{commit}}"]
    )
    if tag_commit.returncode != 0:
        return CheckResult(False, _command_failed_message(tag_commit))
    head_sha = head.stdout.strip()
    tag_sha = tag_commit.stdout.strip()
    if head_sha == tag_sha:
        return CheckResult(True, f"HEAD matches release tag {tag} ({head_sha[:12]})")
    return CheckResult(
        False,
        f"HEAD {head_sha[:12]} does not match release tag {tag} ({tag_sha[:12]})",
    )


def check_github_release(version: str, expectation: str, runner: Runner) -> CheckResult:
    """Check whether the GitHub release exists or is still absent."""
    tag = f"{TAG_PREFIX}{version}"
    if expectation == "skip":
        return CheckResult(True, f"GitHub release check skipped for {tag}")
    result = runner(["gh", "release", "view", tag, "--json", "tagName,isDraft,isPrerelease"])
    exists = _gh_release_view_reports_existing(result)
    missing = _gh_release_view_reports_missing(result)
    if not exists and not missing:
        return CheckResult(False, _command_failed_message(result))
    expected = expectation == "present"
    if expected and exists:
        payload = json.loads(result.stdout)
        if (
            payload.get("tagName") != tag
            or payload.get("isDraft") is not False
            or payload.get("isPrerelease") is not False
        ):
            return CheckResult(False, f"GitHub release {tag} is not a published stable release")
    return CheckResult(
        exists == expected,
        f"GitHub release {tag} is {'present' if exists else 'absent'}",
    )


def _gh_release_view_reports_existing(result: CommandResult) -> bool:
    """Return true when gh release view returned release JSON."""
    if result.returncode != 0:
        return False
    try:
        payload = json.loads(result.stdout or "{}")
    except json.JSONDecodeError:
        return False
    return isinstance(payload, dict) and isinstance(payload.get("tagName"), str) and bool(payload["tagName"])


def check_github_tag_matches_head(version: str, runner: Runner) -> CheckResult:
    """Resolve the actual GitHub tag, including annotated tags, to its commit."""
    tag = f"{TAG_PREFIX}{version}"
    head = runner(["git", "rev-parse", "HEAD"])
    if head.returncode != 0:
        return CheckResult(False, _command_failed_message(head))
    endpoint = f"repos/{{owner}}/{{repo}}/git/ref/tags/{tag}"
    for _ in range(8):
        result = runner(["gh", "api", endpoint])
        if result.returncode != 0:
            return CheckResult(False, _command_failed_message(result))
        try:
            payload = json.loads(result.stdout)
            target = payload["object"]
            sha = target["sha"]
            kind = target["type"]
            if not isinstance(sha, str) or not re.fullmatch(r"[0-9a-f]{40}", sha):
                raise ValueError("invalid GitHub object SHA")
        except (ValueError, KeyError, TypeError):
            return CheckResult(False, f"cannot resolve GitHub tag {tag}")
        if kind == "commit":
            matches = sha == head.stdout.strip()
            return CheckResult(matches, f"GitHub tag {tag} {'matches' if matches else 'does not match'} HEAD ({sha[:12]})")
        if kind != "tag":
            break
        endpoint = f"repos/{{owner}}/{{repo}}/git/tags/{sha}"
    return CheckResult(False, f"GitHub tag {tag} did not resolve to a commit")


def _gh_release_view_reports_missing(result: CommandResult) -> bool:
    """Return true only for the known gh release-not-found response."""
    output = f"{result.stdout}\n{result.stderr}".lower()
    return result.returncode != 0 and "release not found" in output


def check_command(args: Sequence[str], runner: Runner) -> CheckResult:
    """Run a release validation command."""
    result = runner(args)
    command = " ".join(args)
    if result.returncode != 0:
        return CheckResult(False, _command_failed_message(result))
    return CheckResult(True, f"{command} passed")


def scan_github_metadata_for_sensitive_literals(
    *,
    repo_full_name: str,
    runner: Runner,
) -> CheckResult:
    """Run the shared opt-in public-surface audit, including release attachments."""
    try:
        from scripts.audit_github_public_surfaces import audit_public_surfaces
    except ModuleNotFoundError:
        from audit_github_public_surfaces import audit_public_surfaces

    return audit_public_surfaces(repo_full_name, runner)


def _result_line(result: CheckResult) -> str:
    """Return one sanitized release-check result line."""
    prefix = "PASS" if result.ok else "FAIL"
    return f"{prefix}: {redact_sensitive_text(result.message)}"


def _parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Check release readiness for the current repository state.",
    )
    parser.add_argument("--validation-only", action="store_true", help="Run the shared CI checks only.")
    parser.add_argument("--version", help="Release version; defaults to manifest version.")
    parser.add_argument(
        "--expect-tag",
        choices=("absent", "present", "skip"),
        default="absent",
        help="Expected state of git tag v<version>. Default: absent before publish.",
    )
    parser.add_argument(
        "--expect-github-release",
        choices=("absent", "present", "skip"),
        default="absent",
        help="Expected state of the GitHub release. Default: absent before publish.",
    )
    parser.add_argument(
        "--require-current-tag",
        action="store_true",
        help="Fail unless HEAD resolves to v<version>; use after publishing a release.",
    )
    parser.add_argument(
        "--allow-dirty",
        action="store_true",
        help="Do not fail when the git worktree has uncommitted changes.",
    )
    parser.add_argument(
        "--run-local-checks",
        action="store_true",
        help=(
            "Run pytest with coverage, integration, type and Ruff checks in "
            "addition to static checks."
        ),
    )
    parser.add_argument(
        "--run-history-hygiene",
        action="store_true",
        help=(
            "Scan git history for known non-anonymized local or proprietary vendor "
            "markers. This is opt-in because historical documentation examples may "
            "intentionally include private-network CIDR notation."
        ),
    )
    parser.add_argument(
        "--run-github-hygiene",
        action="store_true",
        help=(
            "Read-only audit of GitHub pull requests, reviews, issues, comments, "
            "releases and attached files for private or proprietary markers."
        ),
    )
    parser.add_argument(
        "--github-repo",
        default="memphi2/ha-dhe-connect",
        help="GitHub repository full name used by --run-github-hygiene.",
    )
    return parser.parse_args(argv)


def collect_results(args: argparse.Namespace, runner: Runner) -> list[CheckResult]:
    """Collect all release check results."""
    manifest_version = load_manifest_version(ROOT)
    version = args.version or manifest_version
    results = check_version_files(
        ROOT,
        version,
        require_empty_unreleased=args.expect_tag != "skip",
    )
    if args.expect_tag != "skip":
        results.append(check_stable_homeassistant_baseline(ROOT))
    if not args.allow_dirty:
        results.append(check_clean_tree(runner))
    results.extend(
        (
            check_diff_whitespace(runner),
            check_tag(version, args.expect_tag, runner),
            check_github_release(version, args.expect_github_release, runner),
            scan_tracked_files_for_secrets(ROOT, runner),
        )
    )
    if args.run_history_hygiene:
        results.append(scan_git_history_for_sensitive_literals(runner))
    if args.require_current_tag:
        results.append(check_head_matches_tag(version, runner))
    if args.expect_github_release == "present":
        results.append(check_github_tag_matches_head(version, runner))

    if args.run_local_checks:
        results.extend(
            (
                check_command([sys.executable, "-m", "pip", "check"], runner),
                check_command([sys.executable, "scripts/ha_baseline.py"], runner),
                *(check_command(command, runner) for command in validation_commands()),
            )
        )

    if args.run_github_hygiene:
        results.append(
            scan_github_metadata_for_sensitive_literals(
                repo_full_name=args.github_repo,
                runner=runner,
            )
        )

    return results


def main(argv: Sequence[str] | None = None) -> int:
    args = _parse_args(argv)
    if args.validation_only:
        return run_validation()
    results = collect_results(args, run_command)
    failed = False
    for result in results:
        print(_result_line(result))
        failed = failed or not result.ok
    if failed:
        return 1
    print("release check ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
