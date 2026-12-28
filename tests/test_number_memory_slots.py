"""Tests for temperature-memory number recreation paths."""

from __future__ import annotations

import importlib
import types
import unittest
from unittest.mock import AsyncMock, Mock


def _load_number_module():
    return importlib.import_module("custom_components.stiebel_dhe_connect.number")


def _memory_number(number_module, *, slot: int = 3, measurement_id: int = 700):
    entity = number_module.StiebelDHENumber.__new__(number_module.StiebelDHENumber)
    entity.entity_description = number_module._temperature_memory_number_description(
        slot,
        measurement_id,
    )
    entity._client = types.SimpleNamespace(
        available=True,
        set_temperature_memory=AsyncMock(return_value=39.5),
    )
    entity._attr_native_value = 38.0
    entity._base_extra_state_attributes = {"temperature_memory_slot": slot}
    entity._timer_duration_seconds = None
    entity._child_safety_temperature_limit_raw = None
    entity._internal_scald_protection = "60"
    entity.async_write_ha_state = Mock()
    return entity


class TestTemperatureMemoryNumbers(unittest.IsolatedAsyncioTestCase):
    """Validate deleted memory slots keep an in-HA creation path."""

    def test_memory_number_descriptions_cover_all_slots(self) -> None:
        number_module = _load_number_module()

        descriptions = [
            number_module._temperature_memory_number_description(slot, measurement_id)
            for measurement_id, slot in number_module.TEMPERATURE_MEMORY_MEASUREMENT_SLOT_ITEMS
        ]

        self.assertEqual(
            [description.temperature_memory_slot for description in descriptions],
            list(range(1, 13)),
        )
        self.assertTrue(descriptions[0].entity_registry_enabled_default)
        self.assertTrue(descriptions[1].entity_registry_enabled_default)
        self.assertFalse(descriptions[2].entity_registry_enabled_default)

    def test_deleted_memory_slot_stays_available_for_recreation(self) -> None:
        number_module = _load_number_module()
        entity = _memory_number(number_module)

        entity._handle_measurement_update(entity.entity_description.odb_id, None)

        self.assertIsNone(entity._attr_native_value)
        self.assertTrue(entity._attr_available)
        self.assertEqual(
            entity._attr_extra_state_attributes,
            {"temperature_memory_slot": 3},
        )
        entity.async_write_ha_state.assert_called_once()

    async def test_deleted_memory_slot_can_be_written_again(self) -> None:
        number_module = _load_number_module()
        entity = _memory_number(number_module)
        entity._attr_native_value = None

        await entity.async_set_native_value(39.5)

        entity._client.set_temperature_memory.assert_awaited_once_with(3, 39.5)
        self.assertEqual(entity._attr_native_value, 39.5)
        self.assertTrue(entity._attr_available)
        entity.async_write_ha_state.assert_called_once()

    def test_repeated_number_measurement_is_not_rewritten(self) -> None:
        number_module = _load_number_module()
        description = next(
            item
            for item in number_module.STATIC_NUMBER_DESCRIPTIONS
            if item.key == "eco_flow_limit"
        )

        class _FakeClient:
            host = "127.0.0.1"
            port = 8443
            device_identifier = None
            available = True
            last_measurement_attributes = {}

        entity = number_module.StiebelDHENumber(
            entry=types.SimpleNamespace(data={}, options={}),
            entry_id="test-entry",
            name="Test DHE",
            client=_FakeClient(),
            description=description,
        )
        writes: list[float | None] = []
        entity.async_write_ha_state = lambda: writes.append(entity._attr_native_value)

        entity._handle_measurement_update(description.odb_id, 8.0)
        entity._handle_measurement_update(description.odb_id, 8.0)
        entity._handle_availability_update(True)
        entity._handle_measurement_update(description.odb_id, 8.5)

        self.assertEqual(writes, [8.0, 8.5])

    def test_eco_flow_limit_number_uses_whole_liters_step(self) -> None:
        number_module = _load_number_module()
        description = next(
            item
            for item in number_module.STATIC_NUMBER_DESCRIPTIONS
            if item.key == "eco_flow_limit"
        )

        self.assertEqual(description.native_step, 1.0)

    async def test_restored_static_number_value_stays_unavailable_offline(self) -> None:
        number_module = _load_number_module()
        description = next(
            item
            for item in number_module.STATIC_NUMBER_DESCRIPTIONS
            if item.key == "shower_timer_duration"
        )

        class _OfflineClient:
            host = "127.0.0.1"
            port = 8443
            device_identifier = None
            available = False
            last_measurements = {}
            last_measurement_attributes = {}

            def add_measurement_callback(self, _callback):
                return lambda: None

            def add_availability_callback(self, _callback):
                return lambda: None

        entity = number_module.StiebelDHENumber(
            entry=types.SimpleNamespace(data={}, options={}),
            entry_id="test-entry",
            name="Test DHE",
            client=_OfflineClient(),
            description=description,
        )
        entity.async_on_remove = lambda _remove: None
        entity.async_get_last_number_data = AsyncMock(
            return_value=types.SimpleNamespace(native_value=300)
        )

        await entity.async_added_to_hass()

        self.assertEqual(entity._attr_native_value, 300)
        self.assertFalse(entity._attr_available)


if __name__ == "__main__":
    unittest.main()
