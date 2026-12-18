"""Tests for the repository deprecation guard."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from scripts import check_deprecations


class TestCheckDeprecations(unittest.TestCase):
    """Validate deprecation guard behavior on synthetic files."""

    def test_accepts_clean_file(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "clean.py"
            path.write_text(
                "from inspect import iscoroutinefunction\n",
                encoding="utf-8",
            )

            self.assertEqual(check_deprecations.find_deprecation_issues([path]), [])

    def test_water_heater_temperature_api_rejects_legacy_not_step(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "water_heater.py"
            path.write_text(
                "_attr_temperature_unit = unit\n"
                "self._attr_target_temperature = 40\n"
                "value = self._attr_current_temperature\n"
                "self._attr_target_temperature_step = 0.5\n"
                "self._attr_native_target_temperature = 40\n",
                encoding="utf-8",
            )
            issues = check_deprecations.find_deprecation_issues([path])
        self.assertEqual(len(issues), 3)

    def test_rejects_deprecated_asyncio_helper(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "bad.py"
            path.write_text(
                "import asyncio\nasyncio.iscoroutinefunction(lambda: None)\n",
                encoding="utf-8",
            )

            issues = check_deprecations.find_deprecation_issues([path])

        self.assertEqual(len(issues), 1)
        self.assertIn("inspect.iscoroutinefunction", issues[0])

    def test_rejects_warning_suppression(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "bad.yml"
            path.write_text(
                "run: python -m pytest --disable-warnings\n",
                encoding="utf-8",
            )

            issues = check_deprecations.find_deprecation_issues([path])

        self.assertEqual(len(issues), 1)
        self.assertIn("Do not hide pytest warnings", issues[0])

    def test_rejects_deprecated_entry_forwarding_api(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "bad.py"
            path.write_text(
                "await hass.config_entries.async_forward_entry_setup(entry, 'sensor')\n",
                encoding="utf-8",
            )

            issues = check_deprecations.find_deprecation_issues([path])

        self.assertEqual(len(issues), 1)
        self.assertIn("async_forward_entry_setups", issues[0])

    def test_rejects_config_flow_reload_helper_with_update_listener(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "bad.py"
            path.write_text(
                "return self.async_update_reload_and_abort(entry)\n",
                encoding="utf-8",
            )

            issues = check_deprecations.find_deprecation_issues([path])

        self.assertEqual(len(issues), 1)
        self.assertIn("async_update_and_abort", issues[0])

    def test_rejects_percentage_unit_constant_for_native_unit(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "bad.py"
            path.write_text(
                "native_unit_of_measurement=PERCENTAGE\n",
                encoding="utf-8",
            )

            issues = check_deprecations.find_deprecation_issues([path])

        self.assertEqual(len(issues), 1)
        self.assertIn("literal '%'", issues[0])


if __name__ == "__main__":
    unittest.main()
