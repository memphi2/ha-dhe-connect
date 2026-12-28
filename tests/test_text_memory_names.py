"""Tests for temperature-memory text entity behavior."""

from __future__ import annotations

import asyncio
import importlib
import types
import unittest


def _load_text_module():
    return importlib.import_module("custom_components.stiebel_dhe_connect.text")


class TestTemperatureMemoryText(unittest.TestCase):
    """Validate temperature-memory text write filtering."""

    def test_repeated_text_measurement_is_not_rewritten(self) -> None:
        text_module = _load_text_module()
        description = text_module._temperature_memory_text_description(1, 700)

        class _FakeClient:
            host = "127.0.0.1"
            port = 8443
            device_identifier = None
            available = True
            last_measurement_attributes = {700: {"name": "Memory 1"}}

        entity = text_module.StiebelDHEText(
            entry_id="test-entry",
            name="Test DHE",
            client=_FakeClient(),
            description=description,
        )
        writes: list[str | None] = []
        entity.async_write_ha_state = lambda: writes.append(entity._attr_native_value)

        entity._handle_measurement_update(description.measurement_id, 38.0)
        entity._handle_measurement_update(description.measurement_id, 38.0)
        entity._handle_availability_update(True)
        entity._client.last_measurement_attributes[700] = {"name": "Eco"}
        entity._handle_measurement_update(description.measurement_id, 39.0)

        self.assertEqual(writes, ["Memory 1", "Eco"])

    def test_restored_text_attributes_match_later_dhe_metadata(self) -> None:
        text_module = _load_text_module()
        description = text_module._temperature_memory_text_description(1, 700)

        class _FakeClient:
            host = "127.0.0.1"
            port = 8443
            device_identifier = None
            available = True
            last_measurement_attributes = {}

        entity = text_module.StiebelDHEText(
            entry_id="test-entry",
            name="Test DHE",
            client=_FakeClient(),
            description=description,
        )
        entity._attr_native_value = "Memory 1"
        entity._update_extra_state_attributes()
        restored_attributes = dict(entity._attr_extra_state_attributes)

        entity._client.last_measurement_attributes[700] = {
            "memory_id": 0,
            "name": "Memory 1",
            "source_command": "set:ste.common.temperature:memory",
        }
        entity._update_extra_state_attributes()

        self.assertEqual(entity._attr_extra_state_attributes, restored_attributes)

    def test_controlunit_name_text_uses_device_info_and_writes_name(self) -> None:
        text_module = _load_text_module()

        class _FakeClient:
            host = "127.0.0.1"
            port = 8443
            device_identifier = None
            available = True
            last_device_info = {"controlunit_name": "DHE-JA06"}
            last_measurement_attributes = {}

            async def set_controlunit_name(self, value: str) -> str:
                self.last_device_info["controlunit_name"] = value.strip()
                return value.strip()

        entity = text_module.StiebelDHEControlUnitNameText(
            entry_id="test-entry",
            name="Test DHE",
            client=_FakeClient(),
        )
        writes: list[str | None] = []
        entity.async_write_ha_state = lambda: writes.append(entity._attr_native_value)

        entity._handle_measurement_update(text_module.ID_DEVICE_INFO, "DHE Connect")
        asyncio.run(entity.async_set_value(" Bathroom DHE "))

        self.assertEqual(entity._attr_native_value, "Bathroom DHE")
        self.assertEqual(
            entity._attr_entity_category,
            text_module.EntityCategory.CONFIG,
        )
        self.assertEqual(entity._attr_native_max, 30)
        self.assertEqual(
            entity._attr_extra_state_attributes["write_command"],
            "assign:ste.common.version:controlunitName",
        )
        self.assertEqual(writes, ["DHE-JA06", "Bathroom DHE"])

    def test_restored_memory_text_value_stays_unavailable_offline(self) -> None:
        text_module = _load_text_module()
        description = text_module._temperature_memory_text_description(1, 700)

        class _OfflineClient:
            host = "127.0.0.1"
            port = 8443
            device_identifier = None
            available = False
            last_measurement_attributes = {}

            def add_measurement_callback(self, _callback):
                return lambda: None

            def add_availability_callback(self, _callback):
                return lambda: None

        entity = text_module.StiebelDHEText(
            entry_id="test-entry",
            name="Test DHE",
            client=_OfflineClient(),
            description=description,
        )
        entity.async_on_remove = lambda _remove: None

        async def _last_state():
            return types.SimpleNamespace(state="Memory 1")

        entity.async_get_last_state = _last_state

        asyncio.run(entity.async_added_to_hass())

        self.assertEqual(entity._attr_native_value, "Memory 1")
        self.assertFalse(entity._attr_available)


if __name__ == "__main__":
    unittest.main()
