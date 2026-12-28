"""Tests for water_heater recorder write filtering."""

from __future__ import annotations

import asyncio
import types
import unittest
from unittest.mock import Mock

from custom_components.stiebel_dhe_connect import water_heater as water_heater_module


class _FakeWaterHeaterClient:
    host = "127.0.0.1"
    port = 8443
    device_identifier = None
    available = True

    def __init__(self) -> None:
        self.last_measurements = {}
        self.last_setpoint = None
        self.heating_calls: list[bool] = []
        self.temperature_calls: list[float] = []

    async def set_water_heating_enabled(self, enabled: bool) -> bool:
        self.heating_calls.append(enabled)
        self.last_measurements[33] = enabled
        return enabled

    async def set_temperature(self, temperature: float) -> float:
        self.temperature_calls.append(temperature)
        self.last_setpoint = temperature
        return temperature


def _build_entity(water_heater_module, client: _FakeWaterHeaterClient | None = None):
    entry = types.SimpleNamespace(data={}, options={})
    return water_heater_module.StiebelDHEWaterHeater(
        entry=entry,
        entry_id="test-entry",
        name="Test DHE",
        client=client or _FakeWaterHeaterClient(),
    )


class TestWaterHeaterWriteFilters(unittest.TestCase):
    """Validate water_heater recorder filtering for high-churn telemetry."""

    def test_inlet_updates_do_not_write_water_heater_state_without_threshold_change(
        self,
    ) -> None:
        entity = _build_entity(water_heater_module)
        entity._attr_native_target_temperature = 60.0

        calls: list[str] = []
        entity.async_write_ha_state = lambda: calls.append("write")

        entity._handle_measurement_update(water_heater_module.ID_INLET_TEMPERATURE, 10.0)
        entity._handle_measurement_update(water_heater_module.ID_INLET_TEMPERATURE, 10.2)
        entity._handle_measurement_update(water_heater_module.ID_INLET_TEMPERATURE, 10.7)

        self.assertEqual(calls, [])
        self.assertEqual(entity._inlet_temperature, 10.7)
        self.assertNotIn("inlet_temperature", entity._attr_extra_state_attributes)

    def test_outlet_updates_do_not_write_water_heater_state(self) -> None:
        entity = _build_entity(water_heater_module)

        calls: list[str] = []
        entity.async_write_ha_state = lambda: calls.append("write")

        entity._handle_measurement_update(water_heater_module.ID_OUTLET_TEMPERATURE, 35.0)
        entity._handle_measurement_update(water_heater_module.ID_OUTLET_TEMPERATURE, 35.1)
        entity._handle_measurement_update(water_heater_module.ID_OUTLET_TEMPERATURE, 35.8)

        self.assertEqual(calls, [])
        self.assertEqual(entity._outlet_temperature, 35.8)
        self.assertNotIn("outlet_temperature", entity._attr_extra_state_attributes)

    def test_initial_temperature_sync_does_not_expose_high_churn_attributes(
        self,
    ) -> None:
        client = _FakeWaterHeaterClient()
        client.last_measurements = {
            water_heater_module.ID_INLET_TEMPERATURE: 10.0,
            water_heater_module.ID_OUTLET_TEMPERATURE: 35.0,
        }
        entity = _build_entity(water_heater_module, client)

        entity._sync_temperatures_from_measurements()
        entity._update_extra_state_attributes()

        self.assertEqual(entity._inlet_temperature, 10.0)
        self.assertEqual(entity._outlet_temperature, 35.0)
        self.assertNotIn("inlet_temperature", entity._attr_extra_state_attributes)
        self.assertNotIn("outlet_temperature", entity._attr_extra_state_attributes)

    def test_target_below_inlet_entry_writes_despite_telemetry_suppression(
        self,
    ) -> None:
        entity = _build_entity(water_heater_module)
        entity._attr_native_target_temperature = 38.0

        calls: list[str] = []
        entity.async_write_ha_state = lambda: calls.append("write")

        entity._handle_measurement_update(water_heater_module.ID_INLET_TEMPERATURE, 37.9)
        self.assertEqual(calls, [])

        entity._handle_measurement_update(water_heater_module.ID_INLET_TEMPERATURE, 38.1)
        self.assertEqual(calls, ["write"])
        self.assertTrue(
            entity._attr_extra_state_attributes["setpoint_below_inlet_temperature"]
        )

    def test_inlet_updates_write_while_target_remains_below_inlet(self) -> None:
        entity = _build_entity(water_heater_module)
        entity._attr_native_target_temperature = 38.0

        calls: list[str] = []
        entity.async_write_ha_state = lambda: calls.append("write")

        entity._handle_measurement_update(water_heater_module.ID_INLET_TEMPERATURE, 38.1)
        entity._handle_measurement_update(water_heater_module.ID_INLET_TEMPERATURE, 38.4)

        self.assertEqual(calls, ["write", "write"])
        self.assertEqual(
            entity._attr_extra_state_attributes["inlet_minus_setpoint"],
            0.4,
        )

    def test_target_below_inlet_exit_writes_despite_telemetry_suppression(
        self,
    ) -> None:
        entity = _build_entity(water_heater_module)
        entity._attr_native_target_temperature = 38.0

        calls: list[str] = []
        entity.async_write_ha_state = lambda: calls.append("write")

        entity._handle_measurement_update(water_heater_module.ID_INLET_TEMPERATURE, 38.1)
        self.assertEqual(calls, ["write"])

        entity._handle_measurement_update(water_heater_module.ID_INLET_TEMPERATURE, 37.9)
        self.assertEqual(calls, ["write", "write"])
        self.assertFalse(
            entity._attr_extra_state_attributes["setpoint_below_inlet_temperature"]
        )

    def test_repeated_heating_state_measurement_is_not_rewritten(self) -> None:
        entity = _build_entity(water_heater_module)

        calls: list[str] = []
        entity.async_write_ha_state = lambda: calls.append("write")

        entity._handle_measurement_update(
            water_heater_module.ID_WATER_HEATING_ENABLED,
            True,
        )
        entity._handle_measurement_update(
            water_heater_module.ID_WATER_HEATING_ENABLED,
            True,
        )
        entity._handle_measurement_update(
            water_heater_module.ID_WATER_HEATING_ENABLED,
            False,
        )

        self.assertEqual(len(calls), 2)
        self.assertEqual(entity._attr_current_operation, water_heater_module.STATE_OFF)

    def test_repeated_setpoint_update_is_not_rewritten(self) -> None:
        entity = _build_entity(water_heater_module)

        calls: list[str] = []
        entity.async_write_ha_state = lambda: calls.append("write")

        entity._handle_setpoint_update(38.0)
        entity._handle_setpoint_update(38.0)
        entity._handle_setpoint_update(39.0)

        self.assertEqual(len(calls), 2)
        self.assertEqual(entity._attr_native_target_temperature, 39.0)


class TestWaterHeaterHvacControls(unittest.IsolatedAsyncioTestCase):
    """Validate Home Assistant water_heater on/off service behavior."""

    async def test_invalid_temperature_never_enables_heating(self) -> None:
        from homeassistant.exceptions import HomeAssistantError

        client = _FakeWaterHeaterClient()
        entity = _build_entity(water_heater_module, client)
        entity._attr_current_operation = water_heater_module.STATE_OFF
        entity._water_heating_enabled = False
        for value in ("nan", "inf", "-inf", float("nan"), float("inf"), None, True, 10**400):
            with self.subTest(value=value), self.assertRaises(HomeAssistantError):
                await entity.async_set_temperature(temperature=value)
        self.assertEqual(client.heating_calls, [])
        self.assertEqual(client.temperature_calls, [])


    async def test_later_off_follows_the_entire_heating_action(self) -> None:
        calls = []
        command_lock = asyncio.Lock()

        async def command(value):
            async with command_lock:
                calls.append(value)
                await asyncio.sleep(0)
                return value

        for restore in (True, False):
            with self.subTest(restore=restore):
                calls.clear()
                client = _FakeWaterHeaterClient()
                client.set_water_heating_enabled = client.set_temperature = command
                entity = _build_entity(water_heater_module, client)
                entity.async_write_ha_state = Mock()
                entity._attr_native_target_temperature = 42.0
                entity._water_heating_enabled = False
                first = entity.async_turn_on() if restore else entity.async_set_temperature(temperature=42)
                await asyncio.gather(first, entity.async_turn_off())
                self.assertEqual(calls, [True, 42.0, False])
                self.assertEqual(entity._attr_current_operation, water_heater_module.STATE_OFF)

    async def test_disconnect_during_restore_stays_unavailable(self) -> None:
        client = _FakeWaterHeaterClient()
        entity = _build_entity(water_heater_module, client)
        entity.async_write_ha_state = Mock()
        entity._attr_native_target_temperature = 42.0

        async def disconnect(_temperature):
            client.available = False
            entity._handle_availability_update(False)
            raise water_heater_module.DHEError("disconnected")

        client.set_temperature = disconnect
        await entity.async_turn_on()
        self.assertFalse(entity.available)
        self.assertEqual(entity._connection_state, "unavailable")

    async def test_turn_off_then_turn_on_restores_previous_target(self) -> None:
        client = _FakeWaterHeaterClient()
        entity = _build_entity(water_heater_module, client)
        entity.async_write_ha_state = Mock()
        entity._attr_native_target_temperature = 42.0
        entity._water_heating_enabled = True

        await entity.async_turn_off()
        await entity.async_turn_on()

        self.assertEqual(client.heating_calls, [False, True])
        self.assertEqual(client.temperature_calls, [42.0])
        self.assertEqual(entity._attr_current_operation, water_heater_module.STATE_ELECTRIC)
        self.assertEqual(entity._attr_native_target_temperature, 42.0)
        self.assertEqual(entity.async_write_ha_state.call_count, 2)

    async def test_set_temperature_enables_heating_when_hvac_is_off(self) -> None:
        client = _FakeWaterHeaterClient()
        entity = _build_entity(water_heater_module, client)
        entity.async_write_ha_state = Mock()
        entity._attr_current_operation = water_heater_module.STATE_OFF
        entity._water_heating_enabled = False

        await entity.async_set_temperature(temperature=39.0)

        self.assertEqual(client.heating_calls, [True])
        self.assertEqual(client.temperature_calls, [39.0])
        self.assertEqual(entity._attr_current_operation, water_heater_module.STATE_ELECTRIC)
        self.assertEqual(entity._attr_native_target_temperature, 39.0)
        entity.async_write_ha_state.assert_called_once()

    async def test_set_temperature_unavailable_raises_without_client_call(self) -> None:
        from homeassistant.exceptions import HomeAssistantError

        client = _FakeWaterHeaterClient()
        client.available = False
        entity = _build_entity(water_heater_module, client)
        entity.async_write_ha_state = Mock()

        with self.assertRaisesRegex(
            HomeAssistantError,
            "DHE is unavailable",
        ):
            await entity.async_set_temperature(temperature=39.0)

        self.assertEqual(client.temperature_calls, [])
        self.assertEqual(client.heating_calls, [])


if __name__ == "__main__":
    unittest.main()
