"""Tests for select helper behavior."""

from __future__ import annotations

import importlib
import types
import unittest
from unittest.mock import AsyncMock


def _load_select_module():
    return importlib.import_module("custom_components.stiebel_dhe_connect.select")


class TestSelectHelpers(unittest.IsolatedAsyncioTestCase):
    """Validate option and label helpers used by weather location select."""

    def test_weather_location_labels_use_location_id_for_exact_duplicates(self) -> None:
        select_module = _load_select_module()
        locations = [
            {"Name": "Berlin", "Country": "Germany", "LocationId": "ID=1"},
            {"Name": "Berlin", "Country": "Germany", "LocationId": "ID=2"},
        ]

        labels = select_module._weather_location_labels(locations)

        self.assertEqual(
            labels,
            [
                "Berlin, Germany (ID=1)",
                "Berlin, Germany (ID=2)",
            ],
        )

    def test_weather_location_labels_fall_back_to_numeric_suffixes(self) -> None:
        select_module = _load_select_module()
        locations = [{}, {}]

        labels = select_module._weather_location_labels(locations)

        self.assertEqual(labels, ["Unknown location", "Unknown location #2"])

    def test_weather_location_option_map_keeps_current_location(self) -> None:
        select_module = _load_select_module()
        favorites = [{"Name": "Hamburg", "Country": "Germany", "LocationId": "ID=2"}]
        current = {"Name": "Berlin", "Country": "Germany", "LocationId": "ID=1"}

        mapping = select_module._weather_location_option_map(
            favorites,
            current_location=current,
        )

        self.assertEqual(next(iter(mapping.values())), current)
        self.assertEqual(len(mapping), 2)

    def test_weather_select_skips_duplicate_state_writes(self) -> None:
        select_module = _load_select_module()
        location = {"Name": "Berlin", "Country": "Germany", "LocationId": "ID=1"}
        state = {"location": location, "favorites": [location]}

        class _FakeClient:
            host = "127.0.0.1"
            port = 8443
            device_identifier = None
            available = True
            last_weather_state = state

        entity = select_module.StiebelDHEWeatherLocationSelect(
            entry_id="test-entry",
            name="Test DHE",
            client=_FakeClient(),
        )
        writes: list[str | None] = []
        entity.async_write_ha_state = lambda: writes.append(entity._attr_current_option)

        entity._handle_weather_update(dict(state))
        entity._handle_weather_update(dict(state))
        entity._handle_availability_update(True)
        entity._handle_availability_update(False)

        self.assertEqual(writes, ["Berlin, Germany", "Berlin, Germany"])
        self.assertFalse(entity._attr_available)

    async def test_unavailable_select_action_raises_without_client_call(self) -> None:
        select_module = _load_select_module()
        from homeassistant.exceptions import HomeAssistantError

        location = {"Name": "Berlin", "Country": "Germany", "LocationId": "ID=1"}
        select_weather_location = AsyncMock(return_value=True)
        client = types.SimpleNamespace(
            host="127.0.0.1",
            port=8443,
            device_identifier=None,
            available=False,
            select_weather_location=select_weather_location,
        )
        entity = select_module.StiebelDHEWeatherLocationSelect(
            entry_id="test-entry",
            name="Test DHE",
            client=client,
        )
        entity._locations_by_option = {"Berlin, Germany": location}

        with self.assertRaisesRegex(
            HomeAssistantError,
            "DHE is unavailable",
        ):
            await entity.async_select_option("Berlin, Germany")

        select_weather_location.assert_not_awaited()


if __name__ == "__main__":
    unittest.main()
