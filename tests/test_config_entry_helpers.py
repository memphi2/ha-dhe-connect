"""Tests for config-entry helper functions."""

from __future__ import annotations

import types
import unittest

from custom_components.stiebel_dhe_connect import config_entry_helpers


class TestConfigEntryHelpers(unittest.TestCase):
    """Validate config-entry host/port helpers."""

    def setUp(self) -> None:
        self.helpers = config_entry_helpers

    def test_entry_target_normalizes_host_and_port(self) -> None:
        entry = types.SimpleNamespace(
            data={"host": " DHE-Connect.local.", "port": "8443"},
            options={"port": 9443},
        )
        self.assertEqual(("dhe-connect.local", 9443), self.helpers.entry_target(entry))

    def test_entry_target_is_none_when_host_missing(self) -> None:
        entry = types.SimpleNamespace(data={}, options={})
        self.assertIsNone(self.helpers.entry_target(entry))

    def test_entry_target_is_none_for_invalid_host(self) -> None:
        entry = types.SimpleNamespace(
            data={"host": "dhe-connect.local:8443", "port": 8443},
            options={},
        )
        self.assertIsNone(self.helpers.entry_target(entry))

    def test_entry_target_is_none_for_float_port(self) -> None:
        entry = types.SimpleNamespace(
            data={"host": "dhe-connect.local", "port": 8443.0}, options={}
        )
        self.assertIsNone(self.helpers.entry_target(entry))

    def test_entry_target_is_none_for_bool_port(self) -> None:
        entry = types.SimpleNamespace(
            data={"host": "dhe-connect.local", "port": True}, options={}
        )
        self.assertIsNone(self.helpers.entry_target(entry))

    def test_is_target_used_by_other_entry_uses_normalized_targets(self) -> None:
        entry_one = types.SimpleNamespace(
            entry_id="one",
            data={"host": "DHE-Connect.local", "port": 8443},
            options={},
        )
        entry_two = types.SimpleNamespace(
            entry_id="two",
            data={"host": "other.local", "port": 9443},
            options={},
        )
        config_entries = types.SimpleNamespace(
            async_entries=lambda domain: (
                [entry_one, entry_two] if domain == self.helpers.DOMAIN else []
            ),
        )
        hass = types.SimpleNamespace(config_entries=config_entries)

        self.assertTrue(
            self.helpers.is_target_used_by_other_entry(
                hass,
                "dhe-connect.local",
                8443,
            )
        )
        self.assertFalse(
            self.helpers.is_target_used_by_other_entry(
                hass,
                "dhe-connect.local",
                9443,
                exclude_entry_id="one",
            )
        )


if __name__ == "__main__":
    unittest.main()
