"""Read-only privacy audit of GitHub text and release attachments."""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
import stat
import subprocess
import tempfile
import time
import zipfile
from collections.abc import Callable
from typing import Any

try:
    from scripts import repository_hygiene
    from scripts.check_privacy_markers import PRIVACY_PATTERNS, contains_private_address
except ModuleNotFoundError:
    import repository_hygiene
    from check_privacy_markers import PRIVACY_PATTERNS, contains_private_address

MAX_ASSET_BYTES = 32 * 1024 * 1024
MAX_MEMBER_BYTES = 8 * 1024 * 1024
MAX_ZIP_MEMBERS = 4096
TEXT_FIELDS = {"title", "body", "name", "label"}
Download = Callable[[str, int], bytes]
# These exact public source versions contain intentional RFC1918 scan examples.
# Only the network-marker category is exempt; changed bytes require fresh review.
PUBLIC_NETWORK_EXAMPLE_DIGESTS = {
    "setup_scan.py": {
        "0f47d748fa1b1092d54caffed864e1b2bfd3e880f46d152d15ea4a41b81cdc5d",
        "e9521c78b39ee94036a64d559ba2f058d43cd79770b51795e6a6536e2c97fa92",
        "4c357eaf603d71d638babc28dc7e014cc0c2e7e98ffdb0f4d0271313ce120548",
    },
    "translations/de.json": {
        "530213176ceae522f09d6f8dfd048c8309b65db1f15d356203ef1bc7f45edd15",
        "9e4fc4f3d73e7479729ff3b9c7189bcdf7ae91f8a5374424e3eb607a515454b1",  # v2.0.10
        "fa6d53cf63a5840a9d7dc980999217d4434a162c93c0451b65ddf7895ee23b58",
        "d012135da907bb7ef343ad72911df0affaa7635bffb976dcf5a0ef49ac1e2613",
    },
    "translations/en.json": {
        "63b5092a69fe02ada3a8c6bf0d6862201550b54d8c3441e52b5a00d5eff08020",
        "ea9ab9feb18778b2950db331b54023d4995a1ed1bf01e937af0d67f887ea466c",  # v2.0.10
        "dd6ca28d51ad14e69fa7ca4ef48edf647772d18e60b88f5bbda0ac5ea8b4719e",
        "e0b4f6f1da30c6d9db6d0b480c9afef68e258c9ee15629480dea8907a677bd3e",
    },
}


def scan_bytes(data: bytes) -> set[str]:
    """Return categories only, never the matched private text."""
    findings = {
        label for label, pattern in (*repository_hygiene.SECRET_PATTERNS, *repository_hygiene.PROPRIETARY_VENDOR_CONTENT_PATTERNS)
        if pattern.search(data)
    }
    if contains_private_address(data):
        findings.add("email address")
    text = data.decode("utf-8", errors="replace")
    if any(pattern.regex.search(text) for pattern in PRIVACY_PATTERNS):
        findings.add("runtime credential marker")
    if any(re.search(pattern, text) for pattern in repository_hygiene.HISTORY_SENSITIVE_REGEXES_PYTHON):
        findings.add("private address or username marker")
    return findings


def scan_zip(data: bytes) -> set[str]:
    """Inspect bounded ZIP members without extracting untrusted paths."""
    findings: set[str] = set()
    if len(data) > MAX_ASSET_BYTES:
        return {"asset exceeds audit size limit"}
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            members = archive.infolist()
            if len(members) > MAX_ZIP_MEMBERS or sum(info.file_size for info in members) > MAX_ASSET_BYTES:
                return {"ZIP exceeds audit expansion limit"}
            names: set[str] = set()
            for info in members:
                name = info.filename.replace("\\", "/")
                parts = name.removesuffix("/").split("/")
                if (
                    any(part in {"", ".", ".."} for part in parts)
                    or ":" in name
                    or stat.S_ISLNK(info.external_attr >> 16)
                    or name in names
                ):
                    findings.add("unsafe or duplicate ZIP member")
                    continue
                names.add(name)
                if any(marker in name for marker in repository_hygiene.SECRET_PATH_MARKERS):
                    findings.add("secret-like ZIP path")
                if any(pattern.search(name) for pattern in repository_hygiene.GENERATED_ARTIFACT_PATH_PATTERNS):
                    findings.add("generated ZIP artifact")
                if any(pattern.search(name) for pattern in repository_hygiene.VENDOR_WEB_ASSET_PATH_PATTERNS):
                    findings.add("vendor web asset in ZIP")
                findings.update(scan_bytes(name.encode()))
                if info.file_size > MAX_MEMBER_BYTES:
                    findings.add("ZIP member exceeds audit size limit")
                    continue
                if not info.is_dir():
                    with archive.open(info) as stream:
                        member = stream.read(MAX_MEMBER_BYTES + 1)
                    if len(member) > MAX_MEMBER_BYTES:
                        findings.add("ZIP member exceeds audit size limit")
                    else:
                        categories = scan_bytes(member)
                        if hashlib.sha256(member).hexdigest() in PUBLIC_NETWORK_EXAMPLE_DIGESTS.get(name, ()):
                            categories.discard("private address or username marker")
                        findings.update(categories)
    except (zipfile.BadZipFile, RuntimeError, NotImplementedError, OSError, ValueError):
        findings.add("unreadable ZIP asset")
    return findings


def download_asset(repo: str, asset_id: int) -> bytes:
    """Download by trusted API path with bounded disk use and elapsed time."""
    with tempfile.TemporaryFile() as output:
        with subprocess.Popen(
            ["gh", "api", f"repos/{repo}/releases/assets/{asset_id}",
             "-H", "Accept: application/octet-stream"],
            stdout=output, stderr=subprocess.DEVNULL,
        ) as process:
            deadline = time.monotonic() + 60
            while process.poll() is None:
                if os.fstat(output.fileno()).st_size > MAX_ASSET_BYTES or time.monotonic() >= deadline:
                    process.kill()
                    process.wait()
                    raise ValueError("asset download exceeded audit limits")
                time.sleep(0.05)
            if process.returncode:
                raise ValueError("asset download failed")
        output.seek(0)
        data = output.read(MAX_ASSET_BYTES + 1)
    if len(data) > MAX_ASSET_BYTES:
        raise ValueError("asset download exceeded audit limits")
    return data


def _parse_paginated_gh_json(stdout: str) -> list[Any]:
    """Parse one or more JSON documents returned by `gh api --paginate`."""
    decoder = json.JSONDecoder()
    docs: list[Any] = []
    data = stdout.strip()
    index = 0
    length = len(data)
    while index < length:
        while index < length and data[index].isspace():
            index += 1
        if index >= length:
            break
        parsed, next_index = decoder.raw_decode(data, index)
        docs.append(parsed)
        index = next_index
    return docs


def _items(endpoint: str, runner: repository_hygiene.Runner) -> list[dict]:
    result = runner(["gh", "api", endpoint, "--paginate"])
    if result.returncode:
        raise ValueError(f"GitHub audit request failed: {endpoint}")
    try:
        pages = _parse_paginated_gh_json(result.stdout)
    except json.JSONDecodeError:
        raise ValueError(f"GitHub audit received invalid JSON: {endpoint}") from None
    if not pages or any(not isinstance(page, list) for page in pages):
        raise ValueError(f"GitHub audit received an invalid collection: {endpoint}")
    items = [item for page in pages for item in page]
    if any(not isinstance(item, dict) for item in items):
        raise ValueError(f"GitHub audit received an invalid item: {endpoint}")
    return items


def _identifier(item: dict, key: str = "id") -> int:
    value = item.get(key)
    if type(value) is not int or value < 1:
        raise ValueError("GitHub audit received an invalid numeric identifier")
    return value


def audit_public_surfaces(
    repo: str, runner: repository_hygiene.Runner, download: Download = download_asset,
) -> repository_hygiene.CheckResult:
    """Audit all pages, review bodies and attached files; never modify GitHub."""
    if not re.fullmatch(r"[A-Za-z0-9_-]+/[A-Za-z0-9_.-]+", repo):
        return repository_hygiene.CheckResult(False, "invalid GitHub repository name")
    findings: list[str] = []
    count = 0

    def collection(endpoint: str) -> list[dict]:
        nonlocal count
        items = _items(endpoint, runner)
        count += len(items)
        for index, item in enumerate(items, 1):
            categories: set[str] = set()
            for field in TEXT_FIELDS:
                if isinstance(value := item.get(field), str):
                    categories.update(scan_bytes(value.encode()))
            for category in sorted(categories):
                findings.append(f"{endpoint} item {index}: {category}")
        return items

    try:
        pulls = collection(f"repos/{repo}/pulls?state=all&per_page=100")
        collection(f"repos/{repo}/issues?state=all&per_page=100")
        collection(f"repos/{repo}/issues/comments?per_page=100")
        collection(f"repos/{repo}/pulls/comments?per_page=100")
        for pull in pulls:
            number = _identifier(pull, "number")
            collection(f"repos/{repo}/pulls/{number}/reviews?per_page=100")
        for release in collection(f"repos/{repo}/releases?per_page=100"):
            release_id = _identifier(release)
            for asset in collection(f"repos/{repo}/releases/{release_id}/assets?per_page=100"):
                asset_id = _identifier(asset)
                size = asset.get("size")
                label = f"release {release_id} asset {asset_id}"
                if type(size) is not int or not 0 <= size <= MAX_ASSET_BYTES:
                    findings.append(f"{label}: invalid or excessive asset size")
                    continue
                data = download(repo, asset_id)
                if len(data) != size:
                    findings.append(f"{label}: downloaded size differs from metadata")
                    continue
                name = asset.get("name")
                if not isinstance(name, str):
                    raise TypeError("GitHub audit received an invalid asset name")
                categories = (
                    scan_zip(data) if name.lower().endswith(".zip") or data.startswith(b"PK")
                    else scan_bytes(data)
                )
                findings.extend(f"{label}: {category}" for category in sorted(categories))
    except (OSError, TypeError, ValueError):
        return repository_hygiene.CheckResult(False, "GitHub public-surface audit incomplete: API, download or payload failure")
    if findings:
        return repository_hygiene.CheckResult(False, "GitHub public-surface audit findings:\n" + "\n".join(findings))
    return repository_hygiene.CheckResult(True, f"GitHub public-surface audit passed ({count} items)")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", default="memphi2/ha-dhe-connect")
    args = parser.parse_args(argv)
    result = audit_public_surfaces(args.repo, repository_hygiene.run_command)
    print(result.message)
    return 0 if result.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
