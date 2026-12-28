"""Keep user guides, relative links and YAML examples usable."""

from __future__ import annotations

import ast
import json
import re
import struct
import unittest
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

import yaml
from homeassistant.components.homeassistant.triggers.state import TRIGGER_STATE_SCHEMA
from homeassistant.helpers import config_validation as cv

ROOT = Path(__file__).resolve().parents[1]
DOCS = (ROOT / "README.md", ROOT / "SECURITY.md", ROOT / "PRIVACY.md", ROOT / "CHANGELOG.md", *sorted((ROOT / "docs").glob("*.md")))
YAML_BLOCK = re.compile(r"^```yaml[ \t]*\n(.*?)^```[ \t]*$", re.MULTILINE | re.DOTALL)
MARKDOWN_LINK = re.compile(r"\[[^\]]*\]\(([^\s)]+)\)")


class _ImageSources(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.sources: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag == "img":
            self.sources.extend(value for key, value in attrs if key == "src" and value)


def _yaml_examples():
    for path in DOCS:
        for index, match in enumerate(
            YAML_BLOCK.finditer(path.read_text(encoding="utf-8")), 1
        ):
            yield path, index, yaml.safe_load(match.group(1))


class DocumentationTests(unittest.TestCase):
    def test_asset_inventory_matches_bundled_png_files(self):
        expected = {
            "assets/dhe-connect-card.png": (610, 568),
            "custom_components/stiebel_dhe_connect/brand/icon.png": (256, 256),
            "custom_components/stiebel_dhe_connect/brand/icon@2x.png": (512, 512),
        }
        actual = {
            str(path.relative_to(ROOT))
            for directory in (ROOT / "assets", ROOT / "custom_components/stiebel_dhe_connect/brand")
            for path in directory.glob("*.png")
        }
        self.assertEqual(actual, expected.keys())
        legal = (ROOT / "docs/legal.md").read_text()
        self.assertIn("../LICENSE", MARKDOWN_LINK.findall(legal))
        for name, dimensions in expected.items():
            with self.subTest(asset=name), (ROOT / name).open("rb") as image:
                header = image.read(24)
                self.assertEqual(header[:8], b"\x89PNG\r\n\x1a\n")
                self.assertEqual(struct.unpack(">II", header[16:24]), dimensions)
                self.assertIn(f"`{name}`", legal)

    def test_security_reports_use_private_advisories(self):
        text = (ROOT / "SECURITY.md").read_text()
        self.assertIn("https://github.com/memphi2/ha-dhe-connect/security/advisories/new", text)

    def test_relative_document_and_image_links_exist(self):
        for path in DOCS:
            text = path.read_text(encoding="utf-8")
            images = _ImageSources()
            images.feed(text)
            for target in (*MARKDOWN_LINK.findall(text), *images.sources):
                url = urlsplit(target)
                if url.scheme or url.netloc:
                    continue
                with self.subTest(document=str(path.relative_to(ROOT)), target=target):
                    destination = path.parent / unquote(url.path) if url.path else path
                    self.assertTrue(destination.is_file())
                    if url.fragment and destination.suffix == ".md":
                        headings = re.findall(r"^#+ (.+)$", destination.read_text(), re.MULTILINE)
                        anchors = {re.sub(r"[^\w -]", "", h.lower()).replace(" ", "-") for h in headings}
                        self.assertIn(unquote(url.fragment), anchors)

    def test_user_installation_guides_use_marketplace_and_current_metadata(self):
        manifest = json.loads(
            (ROOT / "custom_components/stiebel_dhe_connect/manifest.json").read_text()
        )
        metadata = json.loads((ROOT / "hacs.json").read_text())
        for relative in ("README.md", "docs/installation.md", "docs/de.md"):
            with self.subTest(document=relative):
                text = (ROOT / relative).read_text(encoding="utf-8")
                self.assertIn("my.home-assistant.io/redirect/marketplace_repository/", text)
                self.assertIn(manifest["name"], text)
                self.assertIn(metadata["homeassistant"], text)
                self.assertNotIn("hacs_repository", text)

    def test_yaml_examples_parse_as_structured_configuration(self):
        examples = list(_yaml_examples())
        self.assertGreater(len(examples), 5)
        for path, index, example in examples:
            with self.subTest(document=str(path.relative_to(ROOT)), block=index):
                self.assertIsInstance(example, (dict, list))

    def test_automation_state_triggers_use_ha_schema(self):
        count = 0
        for path, index, example in _yaml_examples():
            if not isinstance(example, dict) or "triggers" not in example:
                continue
            with self.subTest(document=str(path.relative_to(ROOT)), block=index):
                self.assertNotIn("for", example)
                self.assertIsInstance(example["actions"], list)
                cv.SCRIPT_SCHEMA(example["actions"])
                for trigger in example["triggers"]:
                    if trigger.get("trigger") == "state":
                        TRIGGER_STATE_SCHEMA(cv.TRIGGER_SCHEMA([trigger])[0])
                        count += 1
        self.assertGreater(count, 0)

    def test_offline_example_uses_a_real_error_state_and_trigger_duration(self):
        example = next(
            example
            for _, _, example in _yaml_examples()
            if isinstance(example, dict) and example.get("triggers", [{}])[0].get("entity_id") == "sensor.dhe_connect_error_status"
        )
        trigger = example["triggers"][0]
        self.assertEqual(trigger["entity_id"], "sensor.dhe_connect_error_status")
        self.assertEqual(trigger["for"], {"minutes": 2})
        module = ast.parse(
            (
                ROOT / "custom_components/stiebel_dhe_connect/sensor_diagnostics.py"
            ).read_text()
        )
        options = next(
            ast.literal_eval(node.value)
            for node in module.body
            if isinstance(node, ast.Assign)
            and any(
                isinstance(target, ast.Name) and target.id == "ERROR_STATUS_OPTIONS"
                for target in node.targets
            )
        )
        self.assertIn(trigger["to"], options)

    def test_countdown_example_matches_formatted_duration(self):
        from custom_components.stiebel_dhe_connect.entity_state_helpers import (
            format_minutes_duration,
        )

        example = next(
            example for _, _, example in _yaml_examples()
            if isinstance(example, dict)
            and example.get("triggers", [{}])[0].get("entity_id") == "sensor.dhe_connect_shower_timer_remaining"
        )
        trigger = example["triggers"][0]
        self.assertEqual(trigger["from"], format_minutes_duration(1 / 60))
        self.assertEqual(trigger["to"], format_minutes_duration(0))
        self.assertNotIn("conditions", example)
