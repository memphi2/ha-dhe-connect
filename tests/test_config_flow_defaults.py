"""Tests for config flow device settings defaults."""

from __future__ import annotations

import asyncio
import importlib
import json
import types
import unittest
from ipaddress import ip_network
from pathlib import Path
from unittest.mock import AsyncMock, patch

from tests.ha_test_support import _schema_defaults

ROOT = Path(__file__).resolve().parents[1]
MODULE_NAME = "custom_components.stiebel_dhe_connect.config_flow"


class _FlowTest:
    def setUp(self) -> None:
        super().setUp()
        self.config_flow = importlib.import_module(MODULE_NAME)
        self.enterContext(patch.dict(vars(self.config_flow)))


def _schema_keys(schema: object) -> set[str]:
    """Return config-flow schema field keys."""
    keys: set[str] = set()
    for marker in getattr(schema, "schema", {}):
        keys.add(getattr(marker, "key", getattr(marker, "schema", None)))
    return keys


def _schema_validators(schema: object) -> dict[str, object]:
    """Return config-flow schema validators keyed by field name."""
    validators: dict[str, object] = {}
    for marker, validator in getattr(schema, "schema", {}).items():
        key = getattr(marker, "key", getattr(marker, "schema", None))
        validators[key] = validator
    return validators


def _schema_suggested_values(schema: object) -> dict[str, object]:
    """Return Home Assistant suggested values from a config-flow schema."""
    suggested_values: dict[str, object] = {}
    for marker in getattr(schema, "schema", {}):
        key = getattr(marker, "key", getattr(marker, "schema", None))
        description = getattr(marker, "description", None) or {}
        if "suggested_value" in description:
            suggested_values[key] = description["suggested_value"]
    return suggested_values


class TestDiscoveryDisplayNames(_FlowTest, unittest.TestCase):
    """Validate user-facing names derived from discovery payloads."""

    def test_discovery_name_prefers_device_property(self) -> None:
        info = types.SimpleNamespace(
            name="_ste-dhe._tcp.local.",
            hostname="dhe-ja06.local.",
            host="192.0.2.124",
            ip_address="192.0.2.124",
            properties={b"name": b"Bathroom DHE"},
        )

        self.assertEqual(self.config_flow._discovery_info_name(info), "Bathroom DHE")

    def test_discovery_name_ignores_technical_domain_fallback(self) -> None:
        info = types.SimpleNamespace(
            name="stiebel_dhe_connect",
            hostname=None,
            host="dhe-ja06.local.",
            ip_address="192.0.2.124",
            properties={},
        )

        self.assertEqual(self.config_flow._discovery_info_name(info), "dhe-ja06")

    def test_discovery_name_uses_per_target_ip_fallback(self) -> None:
        info = types.SimpleNamespace(
            name="_ste-dhe._tcp.local.",
            hostname=None,
            host="192.0.2.124",
            ip_address="192.0.2.124",
            properties={},
        )

        self.assertEqual(
            self.config_flow._discovery_info_name(info),
            f"{self.config_flow.DEFAULT_NAME} 192.0.2.124",
        )

    def test_discovery_name_uses_server_after_technical_name(self) -> None:
        info = types.SimpleNamespace(
            name="_ste-dhe._tcp.local.",
            server="Bathroom DHE._STE-DHE._TCP.local.",
            hostname="dhe-ja06.local.",
            host="192.0.2.124",
            ip_address="192.0.2.124",
            properties={},
        )

        self.assertEqual(self.config_flow._discovery_info_name(info), "Bathroom DHE")

    def test_discovery_name_decodes_bytes_host_fallback(self) -> None:
        info = types.SimpleNamespace(
            name="stiebel_dhe_connect",
            hostname=None,
            host=b"dhe-ja06.local.",
            ip_address="192.0.2.124",
            properties={},
        )

        self.assertEqual(self.config_flow._discovery_info_name(info), "dhe-ja06")

    def test_discovery_name_collapses_whitespace(self) -> None:
        info = types.SimpleNamespace(
            name="_ste-dhe._tcp.local.",
            hostname=None,
            host="192.0.2.124",
            ip_address="192.0.2.124",
            properties={b"name": b"Bathroom\n\tDHE"},
        )

        self.assertEqual(self.config_flow._discovery_info_name(info), "Bathroom DHE")

    def test_discovery_name_limits_overlong_labels(self) -> None:
        info = types.SimpleNamespace(
            name="_ste-dhe._tcp.local.",
            hostname=None,
            host="192.0.2.124",
            ip_address="192.0.2.124",
            properties={b"name": b"DHE " + b"x" * 120},
        )

        self.assertEqual(len(self.config_flow._discovery_info_name(info)), 80)


class TestSetupScanConfigFlow(
    _FlowTest,
    unittest.IsolatedAsyncioTestCase,
):
    """Check optional setup scan flow behavior."""

    def setUp(self) -> None:
        super().setUp()
        self.flow = self.config_flow.StiebelDHEConnectConfigFlow()
        self.flow.context = {}

        class _FlowManager:
            def __init__(self) -> None:
                self.progress: list[dict[str, object]] = []
                self.aborted: list[str] = []

            def async_progress_by_handler(self, _domain: str):
                return list(self.progress)

            def async_abort(self, flow_id: str) -> None:
                self.aborted.append(flow_id)

        class _ConfigEntries:
            def __init__(self, flow_manager: _FlowManager) -> None:
                self.flow = flow_manager

            def async_entries(self, _domain: str):
                return []

        self._flow_manager = _FlowManager()
        self._tasks: list[asyncio.Task] = []

        def _create_task(coro):
            task = asyncio.create_task(coro)
            self._tasks.append(task)
            return task

        async def _add_executor_job(func, *args):
            return func(*args)

        self.flow.hass = types.SimpleNamespace(
            async_add_executor_job=_add_executor_job,
            async_create_task=_create_task,
            bus=types.SimpleNamespace(async_listen_once=lambda *_args: None),
            config=types.SimpleNamespace(language="en"),
            config_entries=_ConfigEntries(self._flow_manager),
        )
        self.flow.async_show_progress = types.MethodType(
            lambda _self, **kwargs: {
                "type": "progress",
                "step_id": kwargs.get("step_id"),
                "progress_action": kwargs.get("progress_action"),
            },
            self.flow,
        )
        self.flow.async_show_progress_done = types.MethodType(
            lambda _self, **kwargs: {
                "type": "progress_done",
                "step_id": kwargs.get("next_step_id"),
            },
            self.flow,
        )
        self.flow.async_show_form = types.MethodType(
            lambda _self, **kwargs: {
                "type": "form",
                "step_id": kwargs.get("step_id"),
                "data_schema": kwargs.get("data_schema"),
                "description_placeholders": kwargs.get("description_placeholders", {}),
                "errors": kwargs.get("errors", {}),
            },
            self.flow,
        )

    async def test_user_step_shows_setup_choice_before_scan(self) -> None:
        self.config_flow.async_scan_dhe_hosts = AsyncMock(return_value=[])

        result = await self.flow.async_step_user()

        self.assertEqual(result["type"], "form")
        self.assertEqual(result["step_id"], "user")
        self.config_flow.async_scan_dhe_hosts.assert_not_called()
        defaults = _schema_defaults(result["data_schema"])
        self.assertEqual(
            defaults[self.config_flow.CONF_SETUP_MODE],
            self.config_flow.SETUP_MODE_SCAN,
        )
        self.assertNotIn(self.config_flow.CONF_SCAN_NETWORK_ADDRESS, defaults)
        self.assertNotIn(self.config_flow.CONF_SCAN_NETMASK, defaults)
        self.assertNotIn(self.config_flow.CONF_SCAN_CIDR, defaults)

    async def test_user_step_lists_zeroconf_choices_before_scan_and_manual(self) -> None:
        self._flow_manager.progress = [
            {
                "flow_id": "zeroconf-flow",
                "context": {
                    "source": "zeroconf",
                    self.config_flow.FLOW_CONTEXT_DISCOVERED_HOST: "192.0.2.124",
                    self.config_flow.FLOW_CONTEXT_DISCOVERED_PORT: 8443,
                    self.config_flow.FLOW_CONTEXT_DISCOVERY_NAME: "DHE-JA06",
                },
            }
        ]

        result = await self.flow.async_step_user()

        defaults = _schema_defaults(result["data_schema"])
        validators = _schema_validators(result["data_schema"])
        setup_validator = validators[self.config_flow.CONF_SETUP_MODE]
        if hasattr(setup_validator, "container") and setup_validator.container is not None:
            setup_options_source = setup_validator.container
        else:
            setup_options_source = setup_validator.key
        setup_options = list(
            setup_options_source
        )
        self.assertEqual(
            defaults[self.config_flow.CONF_SETUP_MODE],
            self.config_flow.SETUP_MODE_SCAN,
        )
        self.assertEqual(
            setup_options[:3],
            [
                "zeroconf:192.0.2.124:8443",
                self.config_flow.SETUP_MODE_SCAN,
                self.config_flow.SETUP_MODE_MANUAL,
            ],
        )

    async def test_discovered_setup_sets_title_placeholder(self) -> None:
        self.config_flow._can_connect = AsyncMock(return_value=True)
        self.enterContext(patch.object(self.config_flow, "_async_delete_discovery_conflict_issue"))

        result = await self.flow._async_start_discovered_setup(
            "192.0.2.124",
            8443,
            "DHE-JA06",
        )

        self.assertEqual(result["type"], "form")
        self.assertEqual(result["step_id"], "zeroconf_confirm")
        self.assertEqual(self.flow.context["title_placeholders"], {"name": "DHE-JA06"})

    async def test_user_step_ignores_non_zeroconf_progress_contexts(self) -> None:
        self._flow_manager.progress = [
            {
                "flow_id": "user-flow",
                "context": {
                    "source": "user",
                    self.config_flow.FLOW_CONTEXT_DISCOVERED_HOST: "192.0.2.124",
                    self.config_flow.FLOW_CONTEXT_DISCOVERED_PORT: 8443,
                    self.config_flow.FLOW_CONTEXT_DISCOVERY_NAME: "DHE-JA06",
                },
            }
        ]

        result = await self.flow.async_step_user()

        validators = _schema_validators(result["data_schema"])
        setup_validator = validators[self.config_flow.CONF_SETUP_MODE]
        if hasattr(setup_validator, "container") and setup_validator.container is not None:
            setup_options_source = setup_validator.container
        else:
            setup_options_source = setup_validator.key
        setup_options = list(
            setup_options_source
        )
        self.assertEqual(
            setup_options,
            [
                self.config_flow.SETUP_MODE_SCAN,
                self.config_flow.SETUP_MODE_MANUAL,
            ],
        )

    async def test_subnet_scan_forms_keep_subnet_alternatives_separate(self) -> None:
        self.config_flow.local_ipv4_addresses_from_hass = lambda _hass: [
            "192.168.2.147"
        ]

        result = await self.flow.async_step_user(
            {self.config_flow.CONF_SETUP_MODE: self.config_flow.SETUP_MODE_SCAN}
        )

        self.assertEqual(result["type"], "form")
        self.assertEqual(result["step_id"], "subnet_scan")
        defaults = _schema_defaults(result["data_schema"])
        keys = _schema_keys(result["data_schema"])
        self.assertEqual(
            defaults[self.config_flow.CONF_SCAN_SUBNET_MODE],
            self.config_flow.SCAN_SUBNET_MODE_CURRENT,
        )
        self.assertEqual(
            defaults[self.config_flow.CONF_SCAN_PORT],
            self.config_flow.DEFAULT_PORT,
        )
        self.assertNotIn(self.config_flow.CONF_SCAN_NETWORK_ADDRESS, keys)
        self.assertNotIn(self.config_flow.CONF_SCAN_NETMASK, keys)
        self.assertNotIn(self.config_flow.CONF_SCAN_CIDR, keys)

        result = await self.flow.async_step_subnet_scan(
            {
                self.config_flow.CONF_SCAN_SUBNET_MODE: (
                    self.config_flow.SCAN_SUBNET_MODE_NETWORK_MASK
                )
            }
        )

        self.assertEqual(result["type"], "form")
        self.assertEqual(result["step_id"], "subnet_scan_network_mask")
        suggested_values = _schema_suggested_values(result["data_schema"])
        self.assertEqual(
            suggested_values[self.config_flow.CONF_SCAN_NETWORK_ADDRESS],
            "192.168.2.0",
        )
        self.assertEqual(
            suggested_values[self.config_flow.CONF_SCAN_NETMASK],
            "255.255.255.0",
        )
        self.assertNotIn(
            self.config_flow.CONF_SCAN_CIDR,
            _schema_keys(result["data_schema"]),
        )

        result = await self.flow.async_step_subnet_scan(
            {
                self.config_flow.CONF_SCAN_SUBNET_MODE: (
                    self.config_flow.SCAN_SUBNET_MODE_CIDR
                )
            }
        )

        self.assertEqual(result["type"], "form")
        self.assertEqual(result["step_id"], "subnet_scan_cidr")
        suggested_values = _schema_suggested_values(result["data_schema"])
        self.assertEqual(
            suggested_values[self.config_flow.CONF_SCAN_CIDR],
            "192.168.2.0/24",
        )
        keys = _schema_keys(result["data_schema"])
        self.assertNotIn(self.config_flow.CONF_SCAN_NETWORK_ADDRESS, keys)
        self.assertNotIn(self.config_flow.CONF_SCAN_NETMASK, keys)

    async def test_user_step_manual_choice_shows_manual_form_without_scan(self) -> None:
        self.config_flow.async_scan_dhe_hosts = AsyncMock(return_value=[])

        result = await self.flow.async_step_user(
            {self.config_flow.CONF_SETUP_MODE: self.config_flow.SETUP_MODE_MANUAL}
        )

        self.assertEqual(result["type"], "form")
        self.assertEqual(result["step_id"], "manual")
        self.assertIn(
            "Enter host/IP",
            result["description_placeholders"]["scan_status"],
        )
        self.config_flow.async_scan_dhe_hosts.assert_not_called()

    async def test_user_step_scan_uses_custom_subnet(self) -> None:
        self.config_flow.async_scan_dhe_hosts = AsyncMock(return_value=[])

        result = await self.flow.async_step_user(
            {self.config_flow.CONF_SETUP_MODE: self.config_flow.SETUP_MODE_SCAN}
        )

        self.assertEqual(result["type"], "form")
        self.assertEqual(result["step_id"], "subnet_scan")
        result = await self.flow.async_step_subnet_scan(
            {
                self.config_flow.CONF_SCAN_SUBNET_MODE: (
                    self.config_flow.SCAN_SUBNET_MODE_NETWORK_MASK
                )
            }
        )
        self.assertEqual(result["step_id"], "subnet_scan_network_mask")
        result = await self.flow.async_step_subnet_scan_network_mask(
            {
                self.config_flow.CONF_SCAN_NETWORK_ADDRESS: "192.168.2.0",
                self.config_flow.CONF_SCAN_NETMASK: "255.255.255.0",
            }
        )

        self.assertEqual(result["type"], "progress")
        await self._tasks[0]
        self.config_flow.async_scan_dhe_hosts.assert_awaited_once_with(
            self.flow.hass,
            networks=[ip_network("192.168.2.0/24")],
            port=self.config_flow.DEFAULT_PORT,
        )

    async def test_user_step_scan_uses_custom_scan_port(self) -> None:
        self.config_flow.async_scan_dhe_hosts = AsyncMock(return_value=[])

        result = await self.flow.async_step_user(
            {self.config_flow.CONF_SETUP_MODE: self.config_flow.SETUP_MODE_SCAN}
        )
        self.assertEqual(result["step_id"], "subnet_scan")

        result = await self.flow.async_step_subnet_scan(
            {
                self.config_flow.CONF_SCAN_SUBNET_MODE: (
                    self.config_flow.SCAN_SUBNET_MODE_CURRENT
                ),
                self.config_flow.CONF_SCAN_PORT: 9443,
            }
        )

        self.assertEqual(result["type"], "progress")
        await self._tasks[0]
        self.config_flow.async_scan_dhe_hosts.assert_awaited_once_with(
            self.flow.hass,
            networks=None,
            port=9443,
        )

    async def test_user_step_scan_rejects_invalid_scan_port(self) -> None:
        self.config_flow.async_scan_dhe_hosts = AsyncMock(return_value=[])

        result = await self.flow.async_step_user(
            {self.config_flow.CONF_SETUP_MODE: self.config_flow.SETUP_MODE_SCAN}
        )
        self.assertEqual(result["step_id"], "subnet_scan")

        result = await self.flow.async_step_subnet_scan(
            {
                self.config_flow.CONF_SCAN_SUBNET_MODE: (
                    self.config_flow.SCAN_SUBNET_MODE_CURRENT
                ),
                self.config_flow.CONF_SCAN_PORT: "not-a-port",
            }
        )

        self.assertEqual(result["type"], "form")
        self.assertEqual(result["step_id"], "subnet_scan")
        self.assertEqual(
            result["errors"][self.config_flow.CONF_SCAN_PORT],
            "invalid_port",
        )
        self.config_flow.async_scan_dhe_hosts.assert_not_called()

    async def test_user_step_scan_uses_cidr_subnet(self) -> None:
        self.config_flow.async_scan_dhe_hosts = AsyncMock(return_value=[])

        result = await self.flow.async_step_user(
            {self.config_flow.CONF_SETUP_MODE: self.config_flow.SETUP_MODE_SCAN}
        )

        self.assertEqual(result["step_id"], "subnet_scan")
        result = await self.flow.async_step_subnet_scan(
            {
                self.config_flow.CONF_SCAN_SUBNET_MODE: (
                    self.config_flow.SCAN_SUBNET_MODE_CIDR
                )
            }
        )
        self.assertEqual(result["step_id"], "subnet_scan_cidr")
        result = await self.flow.async_step_subnet_scan_cidr(
            {
                self.config_flow.CONF_SCAN_CIDR: "192.168.2.0/25",
            }
        )

        self.assertEqual(result["type"], "progress")
        await self._tasks[0]
        self.config_flow.async_scan_dhe_hosts.assert_awaited_once_with(
            self.flow.hass,
            networks=[ip_network("192.168.2.0/25")],
            port=self.config_flow.DEFAULT_PORT,
        )

    async def test_user_step_scan_uses_current_local_subnet_mode(self) -> None:
        self.config_flow.async_scan_dhe_hosts = AsyncMock(return_value=[])

        result = await self.flow.async_step_user(
            {self.config_flow.CONF_SETUP_MODE: self.config_flow.SETUP_MODE_SCAN}
        )
        self.assertEqual(result["step_id"], "subnet_scan")
        result = await self.flow.async_step_subnet_scan(
            {
                self.config_flow.CONF_SCAN_SUBNET_MODE: (
                    self.config_flow.SCAN_SUBNET_MODE_CURRENT
                )
            }
        )

        self.assertEqual(result["type"], "progress")
        await self._tasks[0]
        self.config_flow.async_scan_dhe_hosts.assert_awaited_once_with(
            self.flow.hass,
            networks=None,
            port=self.config_flow.DEFAULT_PORT,
        )

    async def test_user_step_scan_rejects_invalid_subnet(self) -> None:
        self.config_flow.async_scan_dhe_hosts = AsyncMock(return_value=[])

        result = await self.flow.async_step_user(
            {self.config_flow.CONF_SETUP_MODE: self.config_flow.SETUP_MODE_SCAN}
        )

        self.assertEqual(result["step_id"], "subnet_scan")
        result = await self.flow.async_step_subnet_scan(
            {
                self.config_flow.CONF_SCAN_SUBNET_MODE: (
                    self.config_flow.SCAN_SUBNET_MODE_NETWORK_MASK
                )
            }
        )
        self.assertEqual(result["step_id"], "subnet_scan_network_mask")
        result = await self.flow.async_step_subnet_scan_network_mask(
            {
                self.config_flow.CONF_SCAN_NETWORK_ADDRESS: "192.168.0.0",
                self.config_flow.CONF_SCAN_NETMASK: "255.255.0.0",
            }
        )

        self.assertEqual(result["type"], "form")
        self.assertEqual(result["step_id"], "subnet_scan_network_mask")
        self.assertEqual(
            result["errors"][self.config_flow.CONF_SCAN_NETMASK],
            "scan_subnet_too_large",
        )
        self.config_flow.async_scan_dhe_hosts.assert_not_called()

    async def test_user_step_scan_rejects_empty_network_mask_on_visible_field(
        self,
    ) -> None:
        self.config_flow.async_scan_dhe_hosts = AsyncMock(return_value=[])

        result = await self.flow.async_step_user(
            {self.config_flow.CONF_SETUP_MODE: self.config_flow.SETUP_MODE_SCAN}
        )

        self.assertEqual(result["step_id"], "subnet_scan")
        result = await self.flow.async_step_subnet_scan(
            {
                self.config_flow.CONF_SCAN_SUBNET_MODE: (
                    self.config_flow.SCAN_SUBNET_MODE_NETWORK_MASK
                )
            }
        )
        self.assertEqual(result["step_id"], "subnet_scan_network_mask")
        result = await self.flow.async_step_subnet_scan_network_mask(
            {
                self.config_flow.CONF_SCAN_NETWORK_ADDRESS: "",
                self.config_flow.CONF_SCAN_NETMASK: "",
            }
        )

        self.assertEqual(result["type"], "form")
        self.assertEqual(result["step_id"], "subnet_scan_network_mask")
        self.assertEqual(
            result["errors"][self.config_flow.CONF_SCAN_NETWORK_ADDRESS],
            "invalid_scan_subnet",
        )
        self.config_flow.async_scan_dhe_hosts.assert_not_called()

    async def test_user_step_scan_rejects_wildcard_netmask(self) -> None:
        self.config_flow.async_scan_dhe_hosts = AsyncMock(return_value=[])

        result = await self.flow.async_step_user(
            {self.config_flow.CONF_SETUP_MODE: self.config_flow.SETUP_MODE_SCAN}
        )

        self.assertEqual(result["step_id"], "subnet_scan")
        result = await self.flow.async_step_subnet_scan(
            {
                self.config_flow.CONF_SCAN_SUBNET_MODE: (
                    self.config_flow.SCAN_SUBNET_MODE_NETWORK_MASK
                )
            }
        )
        self.assertEqual(result["step_id"], "subnet_scan_network_mask")
        result = await self.flow.async_step_subnet_scan_network_mask(
            {
                self.config_flow.CONF_SCAN_NETWORK_ADDRESS: "192.168.2.0",
                self.config_flow.CONF_SCAN_NETMASK: "0.0.0.255",
            }
        )

        self.assertEqual(result["type"], "form")
        self.assertEqual(result["step_id"], "subnet_scan_network_mask")
        self.assertEqual(
            result["errors"][self.config_flow.CONF_SCAN_NETMASK],
            "invalid_scan_subnet",
        )
        self.config_flow.async_scan_dhe_hosts.assert_not_called()

    async def test_user_step_scan_rejects_slash_wildcard_netmask(self) -> None:
        self.config_flow.async_scan_dhe_hosts = AsyncMock(return_value=[])

        result = await self.flow.async_step_user(
            {self.config_flow.CONF_SETUP_MODE: self.config_flow.SETUP_MODE_SCAN}
        )

        self.assertEqual(result["step_id"], "subnet_scan")
        result = await self.flow.async_step_subnet_scan(
            {
                self.config_flow.CONF_SCAN_SUBNET_MODE: (
                    self.config_flow.SCAN_SUBNET_MODE_CIDR
                )
            }
        )
        self.assertEqual(result["step_id"], "subnet_scan_cidr")
        result = await self.flow.async_step_subnet_scan_cidr(
            {
                self.config_flow.CONF_SCAN_CIDR: "192.168.2.0/0.0.0.255",
            }
        )

        self.assertEqual(result["type"], "form")
        self.assertEqual(result["step_id"], "subnet_scan_cidr")
        self.assertEqual(
            result["errors"][self.config_flow.CONF_SCAN_CIDR],
            "invalid_scan_subnet",
        )
        self.config_flow.async_scan_dhe_hosts.assert_not_called()

    async def test_user_step_runs_scan_then_prefills_manual_form(self) -> None:
        self.config_flow.async_scan_dhe_hosts = AsyncMock(
            return_value=[
                types.SimpleNamespace(
                    host="192.0.2.124",
                    port=8443,
                    evidence=("STE DHE App",),
                )
            ]
        )

        result = await self.flow.async_step_user(
            {self.config_flow.CONF_SETUP_MODE: self.config_flow.SETUP_MODE_SCAN}
        )

        self.assertEqual(result["type"], "form")
        self.assertEqual(result["step_id"], "subnet_scan")
        result = await self.flow.async_step_subnet_scan(
            {
                self.config_flow.CONF_SCAN_SUBNET_MODE: (
                    self.config_flow.SCAN_SUBNET_MODE_CURRENT
                )
            }
        )

        self.assertEqual(result["type"], "progress")
        self.assertEqual(result["step_id"], "network_scan")
        self.assertEqual(result["progress_action"], "scan_dhe")
        await self._tasks[0]

        result = await self.flow.async_step_network_scan({})

        self.assertEqual(result["type"], "progress_done")

        result = await self.flow.async_step_manual()

        defaults = _schema_defaults(result["data_schema"])
        self.assertEqual(defaults[self.config_flow.CONF_HOST], "192.0.2.124")
        self.assertEqual(defaults[self.config_flow.CONF_PORT], 8443)
        self.assertIn("Found one DHE", result["description_placeholders"]["scan_status"])

    async def test_user_step_falls_back_to_manual_form_when_scan_finds_nothing(
        self,
    ) -> None:
        self.config_flow.async_scan_dhe_hosts = AsyncMock(return_value=[])

        result = await self.flow.async_step_user(
            {self.config_flow.CONF_SETUP_MODE: self.config_flow.SETUP_MODE_SCAN}
        )

        self.assertEqual(result["type"], "form")
        self.assertEqual(result["step_id"], "subnet_scan")
        result = await self.flow.async_step_subnet_scan(
            {
                self.config_flow.CONF_SCAN_SUBNET_MODE: (
                    self.config_flow.SCAN_SUBNET_MODE_CURRENT
                )
            }
        )

        self.assertEqual(result["type"], "progress")
        await self._tasks[0]
        result = await self.flow.async_step_network_scan()
        self.assertEqual(result["type"], "progress_done")
        result = await self.flow.async_step_manual()

        self.assertEqual(result["type"], "form")
        self.assertEqual(result["step_id"], "manual")
        self.assertIn("No DHE", result["description_placeholders"]["scan_status"])

    async def test_network_scan_treats_empty_progress_poll_as_scan_poll(self) -> None:
        self.config_flow.async_scan_dhe_hosts = AsyncMock(return_value=[])

        result = await self.flow.async_step_network_scan()

        self.assertEqual(result["type"], "progress")
        await self._tasks[0]
        result = await self.flow.async_step_network_scan({})
        self.assertEqual(result["type"], "progress_done")
        result = await self.flow.async_step_manual({})

        self.assertEqual(result["type"], "form")
        self.assertEqual(result["errors"], {})

    async def test_async_remove_cancels_scan_and_resets_setup_state(self) -> None:
        self.config_flow.async_scan_dhe_hosts = AsyncMock(return_value=[])
        result = await self.flow.async_step_network_scan()
        self.assertEqual(result["type"], "progress")
        task = self._tasks[0]
        self.assertFalse(task.done())

        self.flow._pending_setup_data = {
            self.config_flow.CONF_HOST: "192.0.2.124",
            self.config_flow.CONF_PORT: 8443,
            "_token_store": object(),
        }
        self.flow._setup_scan.candidates = [
            types.SimpleNamespace(host="192.0.2.124", port=8443, evidence=("scan",))
        ]
        self.flow._setup_scan.done = True
        self.flow._setup_scan.failed = True
        self.flow._setup_scan.port = 9000

        self.flow.async_remove()
        with self.assertRaises(asyncio.CancelledError):
            await task

        self.assertIsNone(self.flow._pending_setup_data)
        self.assertIsNone(self.flow._setup_scan.task)
        self.assertEqual(self.flow._setup_scan.candidates, [])
        self.assertFalse(self.flow._setup_scan.done)
        self.assertFalse(self.flow._setup_scan.failed)
        self.assertIsNone(self.flow._setup_scan.networks)
        self.assertEqual(self.flow._setup_scan.port, self.config_flow.DEFAULT_PORT)

    async def test_network_scan_recovers_after_cancelled_scan_task(self) -> None:
        started = asyncio.Event()

        async def _never_finishes(*_args, **_kwargs):
            started.set()
            await asyncio.Future()
            return []

        self.config_flow.async_scan_dhe_hosts = AsyncMock(side_effect=_never_finishes)
        first = await self.flow.async_step_network_scan()
        self.assertEqual(first["type"], "progress")
        first_task = self._tasks[0]
        await started.wait()
        first_task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await first_task

        progressed = await self.flow.async_step_network_scan()
        self.assertEqual(progressed["type"], "progress_done")
        self.assertTrue(self.flow._setup_scan.failed)
        self.assertTrue(self.flow._setup_scan.done)

        self.flow._setup_scan.reset()
        self.config_flow.async_scan_dhe_hosts = AsyncMock(return_value=[])
        second = await self.flow.async_step_network_scan()
        self.assertEqual(second["type"], "progress")
        await self._tasks[-1]
        done = await self.flow.async_step_network_scan()
        self.assertEqual(done["type"], "progress_done")


class TestSetupPairingValidation(
    _FlowTest,
    unittest.IsolatedAsyncioTestCase,
):
    """Validate setup-pairing error mapping."""

    async def test_validate_setup_pairing_maps_runtime_transport_errors(self) -> None:
        module = self.config_flow
        module._async_clear_setup_token_files = AsyncMock()
        module.map_pairing_error = (
            lambda error, pairing_state: f"{pairing_state}: {error}"
        )

        class _FakeClient:
            diagnostic_state = {"pairing_state": "requesting_token"}

            def __init__(self, **_kwargs: object) -> None:
                pass

            async def validate_setup_authentication(
                self,
                *,
                timeout_seconds: float,
            ) -> None:
                raise RuntimeError("websocket closed")

        module.DHEClient = _FakeClient

        result = await module._validate_setup_pairing(
            object(),
            "192.0.2.124",
            80,
            "token.json",
        )

        self.assertEqual(result.error_key, "requesting_token: websocket closed")
        self.assertIsNone(result.unique_id)

    async def test_validate_setup_pairing_returns_mac_unique_id(self) -> None:
        module = self.config_flow
        module._async_clear_setup_token_files = AsyncMock()

        class _FakeClient:
            diagnostic_state: dict[str, object] = {}
            last_device_info = {"wlan_mac": "AA-BB-CC-DD-EE-FF"}

            def __init__(self, **_kwargs: object) -> None:
                pass

            async def validate_setup_authentication(
                self,
                *,
                timeout_seconds: float,
            ) -> None:
                return None

        module.DHEClient = _FakeClient

        result = await module._validate_setup_pairing(
            object(),
            "192.0.2.124",
            80,
            "token.json",
        )

        self.assertIsNone(result.error_key)
        self.assertEqual(result.unique_id, "aa:bb:cc:dd:ee:ff")

    async def test_validate_setup_pairing_rejects_stale_pending_data(self) -> None:
        module = self.config_flow
        flow = module.StiebelDHEConnectConfigFlow()
        flow.hass = object()
        module._validate_setup_pairing = AsyncMock()
        module._can_connect = AsyncMock(return_value=True)

        result = await flow._async_validate_setup_pairing_data(
            {module.CONF_HOST: "dhe.local"},
            require_connectivity_check=True,
        )

        self.assertEqual(result.error_key, "pairing_failed")
        self.assertIsNone(result.unique_id)
        module._can_connect.assert_not_awaited()
        module._validate_setup_pairing.assert_not_awaited()


class TestManifestZeroconf(_FlowTest, unittest.TestCase):
    """Validate manifest discovery metadata."""

    def test_manifest_declares_zeroconf_config_flow_handler(self) -> None:
        config_flow = self.config_flow
        manifest = json.loads(
            (
                ROOT
                / "custom_components"
                / "stiebel_dhe_connect"
                / "manifest.json"
            ).read_text(encoding="utf-8")
        )

        self.assertTrue(manifest["config_flow"])
        self.assertIn("_ste-dhe._tcp.local.", manifest["zeroconf"])
        self.assertTrue(
            hasattr(config_flow.StiebelDHEConnectConfigFlow, "async_step_zeroconf")
        )
