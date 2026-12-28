"""Tests for shared DHE entity helpers."""

from __future__ import annotations

import unittest
from dataclasses import dataclass

from custom_components.stiebel_dhe_connect import entity_helpers


@dataclass
class FakeClient:
    host: str
    port: int
    device_identifier: str | None = None


class TestEntityHelpers(unittest.TestCase):
    """Validate pure helper behavior with lightweight client fixtures."""

    def setUp(self) -> None:
        self.helpers = entity_helpers

    def test_build_entity_unique_id_uses_entry_prefix(self) -> None:
        self.assertEqual(
            self.helpers.build_entity_unique_id("entry-1", "setpoint"),
            "stiebel_dhe_connect_entry-1_setpoint",
        )

    def test_build_entity_suggested_object_id_uses_device_name_and_key(self) -> None:
        self.assertEqual(
            self.helpers.build_entity_suggested_object_id("Bathroom DHE", "water_flow"),
            "Bathroom DHE_water_flow",
        )

    def test_build_entity_suggested_object_id_falls_back_to_domain(self) -> None:
        self.assertEqual(
            self.helpers.build_entity_suggested_object_id("", "water_flow"),
            "stiebel_dhe_connect_water_flow",
        )

    def test_temperature_memory_enabled_default_keeps_first_two_slots_enabled(
        self,
    ) -> None:
        self.assertTrue(self.helpers.temperature_memory_enabled_default(1))
        self.assertTrue(self.helpers.temperature_memory_enabled_default(2))
        self.assertFalse(self.helpers.temperature_memory_enabled_default(3))

    def test_temperature_memory_icon_uses_numeric_icon_for_visible_digits(self) -> None:
        self.assertEqual(
            self.helpers.temperature_memory_icon(1),
            "mdi:numeric-1-box-outline",
        )
        self.assertEqual(
            self.helpers.temperature_memory_icon(9),
            "mdi:numeric-9-box-outline",
        )

    def test_temperature_memory_icon_uses_counter_icon_for_two_digit_slots(
        self,
    ) -> None:
        self.assertEqual(self.helpers.temperature_memory_icon(10), "mdi:counter")

    def test_temperature_memory_measurement_slots_inverts_slot_mapping(self) -> None:
        self.assertEqual(
            self.helpers.temperature_memory_measurement_slots({1: 66, 2: 70}),
            {66: 1, 70: 2},
        )

    def test_temperature_memory_measurement_slot_items_are_sorted_by_slot(self) -> None:
        self.assertEqual(
            self.helpers.temperature_memory_measurement_slot_items({2: 70, 1: 66}),
            ((66, 1), (70, 2)),
        )

    def test_build_device_info_uses_stable_identifier_when_available(self) -> None:
        self.assertEqual(
            self.helpers.build_device_info(
                "192.0.2.5",
                8443,
                "Bathroom DHE",
                "device:aa:bb:cc:dd:ee:ff",
            ),
            {
                "identifiers": {
                    ("stiebel_dhe_connect", "device:aa:bb:cc:dd:ee:ff")
                },
                "manufacturer": "Stiebel Eltron",
                "model": "DHE Connect",
                "name": "Bathroom DHE",
                "sw_version": None,
            },
        )

    def test_build_device_info_falls_back_to_host_port_identifier(self) -> None:
        self.assertEqual(
            self.helpers.build_device_info("192.0.2.5", 8443, "Bathroom DHE"),
            {
                "identifiers": {("stiebel_dhe_connect", "192.0.2.5:8443")},
                "manufacturer": "Stiebel Eltron",
                "model": "DHE Connect",
                "name": "Bathroom DHE",
                "sw_version": None,
            },
        )

    def test_build_device_info_uses_runtime_model_and_firmware(self) -> None:
        self.assertEqual(
            self.helpers.build_device_info(
                "192.0.2.5",
                8443,
                "Bathroom DHE",
                runtime_device_info={
                    "device_type": "DHE Connect 18/21/24",
                    "protocol_version": "1.9.00",
                    "raw_odb_protocol_version": 1,
                },
            ),
            {
                "identifiers": {("stiebel_dhe_connect", "192.0.2.5:8443")},
                "manufacturer": "Stiebel Eltron",
                "model": "DHE Connect 18/21/24",
                "name": "Bathroom DHE",
                "sw_version": "1.9.00",
            },
        )

    def test_device_info_ignores_raw_odb_protocol_version_as_firmware(self) -> None:
        self.assertIsNone(
            self.helpers.device_registry_sw_version({"raw_odb_protocol_version": 1})
        )

    def test_write_filter_is_per_entity_and_honors_force(self) -> None:
        first = self.helpers.StiebelDHEEntityMixin()
        second = self.helpers.StiebelDHEEntityMixin()
        writes = []
        for entity, value, force in (
            (first, 1, False), (first, 1, False), (second, 1, False),
            (first, 1, True), (first, 2, False),
        ):
            entity._write_if_changed((value,), lambda v=value: writes.append(v), force=force)
        self.assertEqual(writes, [1, 1, 1, 2])

    def test_entity_mixin_initializes_shared_identity(self) -> None:
        class DummyEntity(self.helpers.StiebelDHEEntityMixin):
            pass

        client = FakeClient(
            host="dhe.local",
            port=8443,
            device_identifier="device:aa:bb:cc:dd:ee:ff",
        )
        entity = DummyEntity()

        entity._init_dhe_entity(
            entry_id="entry-1",
            key="radio",
            name="Kitchen DHE",
            client=client,
        )

        self.assertIs(entity._client, client)
        self.assertEqual(entity._attr_unique_id, "stiebel_dhe_connect_entry-1_radio")
        self.assertEqual(entity._attr_suggested_object_id, "Kitchen DHE_radio")
        self.assertEqual(
            entity._attr_device_info,
            {
                "identifiers": {("stiebel_dhe_connect", "device:aa:bb:cc:dd:ee:ff")},
                "manufacturer": "Stiebel Eltron",
                "model": "DHE Connect",
                "name": "Kitchen DHE",
                "sw_version": None,
            },
        )


if __name__ == "__main__":
    unittest.main()
