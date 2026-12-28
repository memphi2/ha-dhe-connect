"""Tests for DHE client value conversion helpers."""

from __future__ import annotations

import unittest

from custom_components.stiebel_dhe_connect import client_types, client_value_helpers
from custom_components.stiebel_dhe_connect import protocol as protocol_module


class TestClientValueHelpers(unittest.TestCase):
    """Validate pure DHE value conversion helpers."""

    def setUp(self) -> None:
        self.helpers = client_value_helpers
        self.client_types = client_types
        self.protocol = protocol_module

    def test_temperature_rounding_and_clamping(self) -> None:
        self.assertEqual(self.helpers.round_to_half_c(42.24), 42.0)
        self.assertEqual(self.helpers.round_to_half_c(42.25), 42.0)
        self.assertEqual(self.helpers.round_to_half_c(42.26), 42.5)
        self.assertEqual(self.helpers.clamp(19.0, 20.0, 60.0), 20.0)
        self.assertEqual(self.helpers.clamp(61.0, 20.0, 60.0), 60.0)

    def test_raw_numeric_decoding_accepts_decimal_comma(self) -> None:
        self.assertEqual(self.helpers.c_to_raw_tenths(41.5), 415)
        self.assertEqual(self.helpers.raw_tenths_to_c(415), 41.5)
        self.assertEqual(self.helpers.raw_to_float(" 41,5 "), 41.5)

    def test_boolean_decoding_accepts_protocol_strings(self) -> None:
        self.assertTrue(self.helpers.raw_to_bool("true"))
        self.assertTrue(self.helpers.raw_to_bool("1"))
        self.assertFalse(self.helpers.raw_to_bool("off"))
        self.assertFalse(self.helpers.raw_to_bool(""))

    def test_nonfinite_protocol_values_raise_value_error(self) -> None:
        for value in ("nan", "1e309", "-inf", float("inf"), 10**400):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.helpers.raw_to_float(value)

    def test_water_heating_encoding_uses_protocol_raw_values(self) -> None:
        self.assertTrue(
            self.helpers.raw_to_water_heating_enabled(
                self.helpers.WATER_HEATING_ON_RAW
            )
        )
        self.assertFalse(
            self.helpers.raw_to_water_heating_enabled(
                self.helpers.WATER_HEATING_OFF_RAW
            )
        )
        self.assertEqual(
            self.helpers.water_heating_enabled_to_raw(True),
            self.helpers.WATER_HEATING_ON_RAW,
        )
        self.assertEqual(
            self.helpers.water_heating_enabled_to_raw(False),
            self.helpers.WATER_HEATING_OFF_RAW,
        )

    def test_requested_odb_zero_placeholder_filter_is_limited_to_selected_ids(
        self,
    ) -> None:
        self.assertFalse(
            self.helpers.should_publish_odb_readback(
                self.protocol.ID_ODB_HOT_WATER_VOLUME,
                "0",
                source=self.client_types.ODB_READ_SOURCE_REQUESTED,
            )
        )
        self.assertTrue(
            self.helpers.should_publish_odb_readback(
                self.protocol.ID_ODB_HOT_WATER_VOLUME,
                "1",
                source=self.client_types.ODB_READ_SOURCE_REQUESTED,
            )
        )
        self.assertTrue(
            self.helpers.should_publish_odb_readback(
                self.protocol.ID_ODB_HOT_WATER_VOLUME,
                "0",
                source=self.client_types.ODB_READ_SOURCE_RUNTIME,
            )
        )
        self.assertTrue(
            self.helpers.should_publish_odb_readback(
                self.protocol.ID_WATER_FLOW,
                "0",
                source=self.client_types.ODB_READ_SOURCE_REQUESTED,
            )
        )

    def test_temperature_memory_button_value_packs_address_and_temperature(self) -> None:
        self.assertEqual(self.helpers.build_req66(42.0, 5), (5 << 10) | 420)
        self.assertEqual(
            self.helpers.build_temperature_memory_button_value(42.0),
            self.helpers.build_req66(
                42.0,
                self.helpers.TEMPERATURE_MEMORY_BUTTON_ADDR,
            ),
        )

    def test_values_equal_uses_bool_identity_and_float_tolerance(self) -> None:
        self.assertTrue(self.helpers.values_equal(None, None))
        self.assertFalse(self.helpers.values_equal(None, 0))
        self.assertTrue(self.helpers.values_equal(True, 1))
        self.assertFalse(self.helpers.values_equal(True, 0))
        self.assertTrue(self.helpers.values_equal(42.0, 42.0005))
        self.assertFalse(self.helpers.values_equal(42.0, 42.01))


if __name__ == "__main__":
    unittest.main()
